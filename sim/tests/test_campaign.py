"""Regression checks for per-unit provenance and binding-grid selection."""
import csv
import gzip
import hashlib
import json
import shutil
from subprocess import CompletedProcess
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import Corner, PvtPoint
from harness.report import analyze_results, matrix_conformance
from harness.runner import PointResult
from harness.testbench import freeze
from sg13g2 import campaign
from sg13g2.benches import EXTRACTORS, evaluate
from sg13g2.campaign import lv_rail_override
from sg13g2.corners import mismatch_corner, register_corners
from sg13g2.deck import dut_path, load
from sg13g2.parameter_check import spice_lines
from sg13g2.pdk import find_sg13g2_pdk
from tests.test_deck import PDK


def retained_calibration(unit_dir: Path, code: int, *, compress: bool = False) -> None:
    """A synthetic rpu-cal unit as a bundle retains it: the code sweep selects
    ``code``, then the two setting extremes swept in D+, every row carrying
    the trim switches' gate drives (switch 4 first)."""
    def write(name: str, rows: list[list[float]]) -> None:
        # wrdata repeats the scale (the first value of a row) before every vector.
        text = "".join(" ".join(f"{row[0]:.10e} {value:.10e}" for value in row[1:]) + "\n" for row in rows)
        if compress:
            with gzip.open(unit_dir / f"{name}.gz", "wt") as handle:
                handle.write(text)
        else:
            (unit_dir / name).write_text(text)

    def drives(reached: int) -> list[float]:
        return [-3.3 if reached >> bit & 1 else 0.01 for bit in range(4, -1, -1)]

    unit_dir.mkdir(parents=True)
    write("cal.txt", [[k, k, 3.3, *drives(k), -(2.2e-3 + 23e-6 * (k - code))] for k in range(32)])
    sweep = [round(k * 0.05, 6) for k in range(73)]
    for name, reached, ohms in (("ext0.txt", 0, 1800.0), ("ext31.txt", 31, 1290.0)):
        write(name, [[dp, dp, 3.3, *drives(reached), (dp - 3.3) / ohms] for dp in sweep])


#: Bundles recorded with the full metrics.csv format, including report-only columns.
RETAINED_GRIDS = (
    "rpu-attach/corners/20261224-172951-e8c7630",
    "rx-se/corners/20261226-135218-73ac5cf",
    "rx-se/corners/20261226-135434-73ac5cf",
    "rx-se/corners/20261226-141342-73ac5cf",
    "tx-line-drive/corners/20261228-082116-922a212",
    "tx-line-drive/corners/20261228-082316-922a212",
)
#: Retained bundles whose ``metrics.csv`` carries a verdict column: every
#: completed row regrades, against its bundle's frozen checks, to the verdict
#: it was recorded with.
RETAINED_VERDICTS = (
    *RETAINED_GRIDS,
    "rx-diff/corners/20261224-140820-35c1768",
    "rx-mismatch/corners/20261224-142716-72c51e3",
    "rx-mismatch/corners/20261224-171643-1e53a21",
    "rx-mismatch/corners/20270102-190858-ebbe6b8",
    "rx-mismatch/corners/20270102-192331-ebbe6b8",
    "rx-se/corners/20261226-070932-65b451c",
    "rx-se/corners/20261226-110700-a44f251",
    "tx-line-drive/corners/20261220-073441-55e061f",
    "tx-mismatch/corners/20270102-193812-ebbe6b8",
    "tx-off/corners/20261220-074211-87e9c04",
    "tx-off/corners/20261228-082543-922a212",
)


def point_of(corner_id: str) -> PvtPoint:
    """The point a retained row's ``corner_id`` names."""
    name, temp, vdd = corner_id.rsplit("_", 2)
    point = PvtPoint(Corner(name, (), ""), float(temp[:-1]), float(vdd[:-1]))
    assert point.corner_id == corner_id
    return point


def metrics_of(row: dict) -> dict:
    return {name: float(value) for name, value in row.items()
            if name not in ("corner_id", "status", "verdict", "deck_sha256") and value}


#: A report-only measurement of each shipped bench that is not one of its
#: graded checks: collect must treat its absence as a failed point, not
#: silently drop it. The TX benches and rpu-attach print a terminal-stress
#: value; rpu-cal derives the resistance at code 0 from its waveforms.
REPORT_ONLY = {
    "rx-diff": "st_a_nnd", "rx-mismatch": "st_a_nnd", "rx-se": "hyst_p_o0", "rx-se-stress": "seq_pad_max",
    "rpu-attach": "st_on_sw_vds_abs_max", "rpu-cal": "r_code0_ohms", "rpu-mismatch": "r_eff_ohms",
}


class CampaignTests(unittest.TestCase):
    def test_root_install_marker_passes_campaign_preflight(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"PDK_ROOT": tmp}, clear=True):
            root = Path(tmp)
            variant = root / "ihp-sg13g2"
            library = variant / "libs.tech/ngspice/models/cornerMOSlv.lib"
            library.parent.mkdir(parents=True)
            library.touch()
            (root / ".fetched-version").write_text("0.3.0\n")

            tb = load(campaign.SIM_DIR / "tx-line-drive")
            tb.directory = root / "tx-line-drive" / "testbench"
            args = ["run", "tx-line-drive", "--backend", "local", "--no-write",
                    "--corners", "tt", "--temps", "25", "--supplies", "3.3"]
            with patch.object(campaign, "load", return_value=tb), \
                 patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                 patch.object(campaign, "run_klt", return_value={"units": []}) as submit, \
                 patch.object(campaign, "report_disposable", return_value=0), \
                 redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
                self.assertEqual(campaign.main(args), 0, errors.getvalue())
                submit.assert_called_once()

                # Three MOS corners cannot be recorded without a subset rationale.
                submit.reset_mock()
                self.assertEqual(campaign.main(["run", "tx-line-drive", "--corners", "tt,ss,ff"]), 1)
                self.assertIn("process: missing fs, sf", errors.getvalue())
                submit.assert_not_called()

            (variant / ".fetched-version").write_text("0.2.0\n")
            self.assertEqual(find_sg13g2_pdk().version, "0.2.0")

    def test_local_runner_uses_selected_pdk(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "SG13G2_PDK_PATH": str(Path(tmp) / "ihp-sg13g2"),
            "PDK_ROOT": "/different/root",
        }, clear=True):
            variant = Path(os.environ["SG13G2_PDK_PATH"])
            library = variant / "libs.tech/ngspice/models/cornerMOSlv.lib"
            library.parent.mkdir(parents=True)
            library.touch()
            (variant / ".fetched-version").write_text("0.3.0\n")
            pdk = find_sg13g2_pdk()
            with patch.object(campaign.subprocess, "run", return_value=CompletedProcess(
                    [], 0, stdout='{"units": []}', stderr="")) as run:
                for backend in ("local", "batch"):
                    campaign.run_klt(Path("request.json"), backend, Path("units"),
                                     Path("report.json"), lambda text: None, pdk=pdk)
                    env = run.call_args.kwargs["env"]
                    if backend == "local":
                        self.assertEqual(env["PDK_ROOT"], tmp)
                        self.assertEqual(env["PDK"], variant.name)
                    else:
                        self.assertIsNone(env)
            self.assertEqual(os.environ["PDK_ROOT"], "/different/root")

    def test_duplicate_points_are_refused_before_anything_is_written(self):
        args = ["run", "tx-line-drive", "--corners", "tt", "--temps", "25,25", "--supplies", "3.3",
                "--subset-reason", "test"]
        with patch.object(campaign, "reserve_record_id") as reserve, \
             patch.object(campaign, "write_decks") as decks, \
             patch.object(campaign, "run_klt") as submit, \
             redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            self.assertEqual(campaign.main(args), 1)
        self.assertIn("duplicate PVT artifact id(s) in grid: tt_25c_3.30v", errors.getvalue())
        reserve.assert_not_called()
        decks.assert_not_called()
        submit.assert_not_called()

    def test_duplicate_and_unrequested_results_fail_in_both_modes(self):
        source = campaign.SIM_DIR / "tx-line-drive"
        nominal = source / "corners/20261220-044840-6df87bb"
        cid = "tt_25c_3.30v"
        good = {"id": cid, "status": "pass"}
        cases = (
            ([good], 0, ""),
            ([{"id": cid, "status": "error"}, good], 1, "duplicate result ID " + cid),
            ([good, {"id": "unrequested", "status": "error"}], 1, "unexpected result IDs: unrequested"),
            ([], 1, "missing result ID " + cid),
        )
        for units, expected, diagnostic in cases:
            with self.subTest(units=units), TemporaryDirectory() as tmp:
                root = Path(tmp)
                experiment = root / "tx-line-drive"
                shutil.copytree(nominal / "_batch/frozen", experiment / "testbench")
                variant = root / "ihp-sg13g2"
                library = variant / "libs.tech/ngspice/models/cornerMOSlv.lib"
                library.parent.mkdir(parents=True)
                library.touch()
                (root / ".fetched-version").write_text("0.3.0\n")

                def submit(request, backend, outdir, report_path, transcript, *, pdk):
                    shutil.copytree(nominal / cid, outdir / cid)
                    shutil.copyfile(nominal / (cid + ".log"), outdir / cid / "stdout.bin")
                    return {"units": units}

                with patch.dict(os.environ, {"SG13G2_PDK_PATH": str(variant)}), \
                     patch.object(campaign, "SIM_DIR", root), \
                     patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                     patch.object(campaign, "run_klt", side_effect=submit):
                    for no_write in (True, False):
                        errors = StringIO()
                        with redirect_stdout(StringIO()), redirect_stderr(errors):
                            self.assertEqual(campaign.run(
                                "tx-line-drive", backend="local", no_write=no_write,
                                corner_names=["tt"], temps=[25], supplies=[3.3],
                                subset_reason="single nominal point"), expected, errors.getvalue())
                        self.assertIn(diagnostic, errors.getvalue())
                    record, = (experiment / "records").glob("*.md")
                    self.assertIn("**Status**: " + ("error" if expected else "pass"), record.read_text())
                    self.assertIn(diagnostic, record.read_text())

    def test_record_archives_staged_dut_when_live_design_changes(self):
        source = campaign.SIM_DIR / "tx-line-drive"
        nominal = source / "corners/20261220-044840-6df87bb"
        cid = "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            experiment = root / "tx-line-drive"
            shutil.copytree(nominal / "_batch/frozen", experiment / "testbench")
            dut = root / "usb2_fs_tx.spice"
            # The manifest names the design the bench simulates; here a copy
            # that can be edited while the staged deck runs.
            manifest_path = experiment / "testbench" / "tb.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["dut"] = str(dut)
            manifest_path.write_text(json.dumps(manifest))
            original = (nominal / dut.name).read_bytes()
            modified = original.replace(b"0.77u*rser_scale", b"1.54u*rser_scale")
            self.assertNotEqual(original, modified)
            dut.write_bytes(original)
            variant = root / "ihp-sg13g2"
            library = variant / "libs.tech/ngspice/models/cornerMOSlv.lib"
            library.parent.mkdir(parents=True)
            library.touch()
            (root / ".fetched-version").write_text("0.3.0\n")

            def submit(request, backend, outdir, report_path, transcript, *, pdk):
                self.assertEqual((request.parent / "decks" / dut.name).read_bytes(), original)
                shutil.copytree(nominal / cid, outdir / cid)
                shutil.copyfile(nominal / (cid + ".log"), outdir / cid / "stdout.bin")
                # The live design is edited while the previously staged deck runs.
                dut.write_bytes(modified)
                return {"units": [{"id": cid, "status": "pass"}]}

            with patch.dict(os.environ, {"SG13G2_PDK_PATH": str(variant)}), \
                 patch.object(campaign, "SIM_DIR", root), \
                 patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                 patch.object(campaign, "run_klt", side_effect=submit), \
                 redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(campaign.run(
                    "tx-line-drive", backend="local", corner_names=["tt"], temps=[25],
                    supplies=[3.3], subset_reason="single nominal point"), 0)

            record, = (experiment / "records").glob("*.md")
            bundle = experiment / "corners" / record.stem
            archived = (bundle / dut.name).read_bytes()
            unit = json.loads((bundle / cid / "unit.json").read_text())
            digest = hashlib.sha256(archived).hexdigest()
            self.assertEqual(dut.read_bytes(), modified)
            self.assertEqual(archived, original)
            self.assertEqual(digest, unit["key"]["includes"][dut.name])
            self.assertIn(f"DUT netlist**: design/{dut.name} sha256 {digest}", record.read_text())

    def test_metrics_csv_takes_its_columns_and_limits_from_the_frozen_manifest(self):
        """A report-only measurement declared when the run froze the bench
        survives in ``metrics.csv`` after the live manifest drops it while the
        decks run, and a limit edited meanwhile grades neither the CSV nor the
        record: both keep the limit the run captured. One point exports a CSV
        only as a large population does."""
        source = campaign.SIM_DIR / "tx-line-drive"
        nominal = source / "corners/20261220-044840-6df87bb"
        cid = "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            experiment = root / "tx-line-drive"
            shutil.copytree(nominal / "_batch/frozen", experiment / "testbench")
            manifest_path = experiment / "testbench" / "tb.json"
            manifest = json.loads(manifest_path.read_text())
            self.assertIn("i33_drive_ma", manifest["measure"])
            self.assertEqual(manifest["checks"]["z_hi_p"]["max"], 44.0)
            variant = root / "ihp-sg13g2"
            library = variant / "libs.tech/ngspice/models/cornerMOSlv.lib"
            library.parent.mkdir(parents=True)
            library.touch()
            (root / ".fetched-version").write_text("0.3.0\n")

            tb = load(experiment)
            # These caller edits must not change either the stored inputs or
            # the grade, whether they happen before entry or during submission.
            tb.checks["z_hi_m"]["max"] = 30.0
            del tb.measure["i33_drive_ma"]

            def submit(request, backend, outdir, report_path, transcript, *, pdk):
                shutil.copytree(nominal / cid, outdir / cid)
                shutil.copyfile(nominal / (cid + ".log"), outdir / cid / "stdout.bin")
                tb.checks["z_hi_p"]["max"] = 30.0
                del manifest["measure"]["i33_drive_ma"]
                manifest["checks"]["z_hi_p"]["max"] = 30.0
                manifest_path.write_text(json.dumps(manifest))
                return {"units": [{"id": cid, "status": "pass"}]}

            def edit_view(view, results):
                self.assertEqual(view.checks["z_hi_p"]["max"], 44.0)
                view.checks["z_hi_p"]["max"] = 30.0
                return []

            with patch.dict(os.environ, {"SG13G2_PDK_PATH": str(variant)}), \
                 patch.object(campaign, "SIM_DIR", root), \
                 patch.object(campaign, "MAX_INLINE_POINTS", 0), \
                 patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                 patch.object(campaign, "run_klt", side_effect=submit), \
                 redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
                self.assertEqual(campaign.execute(
                    tb, backend="local", corner_names=["tt"], temps=[25],
                    supplies=[3.3], subset_reason="single nominal point",
                    annotate=edit_view, result_notes=edit_view)[0], 0, errors.getvalue())

            self.assertNotIn("i33_drive_ma", json.loads(manifest_path.read_text())["measure"])
            record, = (experiment / "records").glob("*.md")
            bundle = experiment / "corners" / record.stem
            frozen = json.loads((bundle / "_batch/frozen/tb.json").read_text())
            self.assertIn("i33_drive_ma", frozen["measure"])
            self.assertEqual(frozen["checks"]["z_hi_p"]["max"], 44.0)
            with (bundle / "metrics.csv").open(newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, [
                    "corner_id", "status", "verdict",
                    *(name for name in campaign.LINE_DRIVE_GRADED_COLUMNS if name in frozen["checks"]),
                    *(name for name in frozen["measure"] if name not in frozen["checks"])])
                row, = reader
            self.assertEqual((row["corner_id"], row["status"], row["verdict"]), (cid, "ok", "pass"))
            self.assertEqual(float(row["i33_drive_ma"]), 28.28317599)
            self.assertGreater(float(row["z_hi_m"]), 30.0)
            self.assertGreater(float(row["z_hi_p"]), 30.0, "the edited limit would have failed the point")
            self.assertIn("**Status**: pass", record.read_text())
            self.assertIn("**PASS** — all spec checks satisfied.", record.read_text())
            self.assertNotIn("z_hi_p max=", record.read_text(), "the record grades the captured 44 ohm bound")

    def test_record_states_the_resistor_model_of_the_installed_pdk(self):
        source = campaign.SIM_DIR / "tx-line-drive"
        nominal = source / "corners/20261220-044840-6df87bb"
        cid = "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            experiment = root / "tx-line-drive"
            shutil.copytree(nominal / "_batch/frozen", experiment / "testbench")
            variant = root / "ihp-sg13g2"
            models = variant / campaign.sg_corners.MODELS_DIR
            models.mkdir(parents=True)
            (models / "cornerMOSlv.lib").touch()
            library = models / "cornerRES.lib"
            library.write_text(
                ".LIB res_bcs\n  .param rsh_rhigh = 1020\n  .param rsh_rppd  = 234.0\n.ENDL res_bcs\n"
                ".LIB res_typ\n  .param rsh_rhigh = 1360\n  .param rsh_rppd  = 260.0\n.ENDL res_typ\n"
                ".LIB res_wcs\n  .param rsh_rhigh = 1700\n  .param rsh_rppd  = 286.0\n.ENDL res_wcs\n")
            (root / ".fetched-version").write_text("0.3.0\n")

            def submit(request, backend, outdir, report_path, transcript, *, pdk):
                shutil.copytree(nominal / cid, outdir / cid)
                shutil.copyfile(nominal / (cid + ".log"), outdir / cid / "stdout.bin")
                return {"units": [{"id": cid, "status": "pass"}]}

            with patch.dict(os.environ, {"SG13G2_PDK_PATH": str(variant)}), \
                 patch.object(campaign, "SIM_DIR", root), \
                 patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                 patch.object(campaign, "run_klt", side_effect=submit), \
                 redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(campaign.run(
                    "tx-line-drive", backend="local", corner_names=["tt"], temps=[25],
                    supplies=[3.3], subset_reason="single nominal point"), 0)

            record, = (experiment / "records").glob("*.md")
            digest = hashlib.sha256(library.read_bytes()).hexdigest()
            self.assertIn(f"**Resistor model**: `rppd` 234 / 260 / 286, `rhigh` 1020 / 1360 / 1700 ohm/sq "
                          f"at res_bcs / res_typ / res_wcs, read from cornerRES.lib of ihp-sg13g2 0.3.0 "
                          f"(sha256 {digest})", record.read_text())

    def test_matrix_requires_all_five_named_mos_corners(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        full = campaign.build_points(tb, None, None, None)
        self.assertTrue(matrix_conformance(tb, full)["full"])
        self.assertFalse(matrix_conformance(tb, full[:-1])["full"])

        subset = campaign.build_points(tb, ["tt", "ss", "ff"], None, None)
        coverage = matrix_conformance(tb, subset)
        self.assertFalse(coverage["full"])
        self.assertIn("process: missing fs, sf", coverage["missing"])
        self.assertEqual(coverage["coverage"]["absent"], 18)

        substitutes = campaign.build_points(tb, ["tt", "ss", "ff", "tt_res_bcs", "tt_res_wcs"], None, None)
        self.assertFalse(matrix_conformance(tb, substitutes)["full"])
        stress_rails = campaign.build_points(tb, None, None, [2.97, 3.3, 3.63])
        self.assertFalse(matrix_conformance(tb, stress_rails)["full"])

    def test_shipped_manifests_carry_executable_limits_for_every_bench(self):
        for experiment in EXTRACTORS:
            with self.subTest(experiment=experiment):
                tb = load(campaign.SIM_DIR / experiment)
                graded = [name for name, spec in tb.checks.items() if "min" in spec or "max" in spec]
                self.assertTrue(graded)
                self.assertLessEqual(tb.checks.keys(), tb.measure.keys())
                order = campaign.GRADED_COLUMN_ORDER.get(experiment, ())
                expected = [name for name in order if name in graded] + [name for name in graded if name not in order]
                self.assertEqual(campaign.graded_columns(experiment, tb.checks), expected)

    def test_retained_grids_reproduce_their_csv_from_the_manifest_checks(self):
        """Re-export each bundle against the fixture it archived, including TX column order."""
        for relative in RETAINED_GRIDS:
            with self.subTest(bundle=relative), TemporaryDirectory() as tmp:
                bundle = campaign.SIM_DIR / relative
                # The experiment slug selects its CSV column order. Give the
                # self-contained frozen fixture its original experiment directory.
                bench = Path(tmp) / bundle.parents[1].name / "testbench"
                shutil.copytree(bundle / "_batch/frozen", bench)
                tb = load(bench)
                with (bundle / "metrics.csv").open(newline="") as handle:
                    rows = list(csv.DictReader(handle))
                results = [PointResult(point_of(row["corner_id"]), row["status"], metrics_of(row)) for row in rows]
                path = campaign.export_metrics(Path(tmp), tb, results)
                self.assertEqual(path.read_bytes(), (bundle / "metrics.csv").read_bytes())

    def test_tx_csv_orders_only_declared_and_graded_columns_first(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        tb.checks = {"i33_drive_ma": {"max": 100.0}, "z_hi_p": {"min": 28.0}, "vol_m": {"description": "report only"},
                     "voh_p": {"min": 2.8}}
        del tb.measure["z_hi_m"]
        graded = ["voh_p", "z_hi_p", "i33_drive_ma"]
        expected = ["corner_id", "status", "verdict", *graded,
                    *(name for name in tb.measure if name not in graded)]
        with TemporaryDirectory() as tmp:
            with campaign.export_metrics(Path(tmp), tb, []).open(newline="") as handle:
                self.assertEqual(next(csv.reader(handle)), expected)

    def test_retained_rows_regrade_to_their_recorded_verdicts(self):
        """Every completed row of a retained ``metrics.csv`` grades, against
        the checks of its bundle's own frozen manifest, to the verdict it was
        recorded with."""
        for relative in RETAINED_VERDICTS:
            bundle = campaign.SIM_DIR / relative
            checks = json.loads((bundle / "_batch/frozen/tb.json").read_text())["checks"]
            with (bundle / "metrics.csv").open(newline="") as handle:
                rows = [row for row in csv.DictReader(handle) if row["status"] == "ok"]
            with self.subTest(bundle=relative):
                self.assertTrue(rows)
                self.assertEqual([bool(evaluate(checks, metrics_of(row))) for row in rows],
                                 [row["verdict"] == "fail" for row in rows])

    def test_collection_requires_all_declared_measurements_in_both_modes(self):
        for experiment in EXTRACTORS:
            tb = load(campaign.SIM_DIR / experiment)
            points = campaign.build_points(tb, ["tt"], [25], [3.3])
            cid = points[0].corner_id
            # All electrically graded metrics are present. Only report-only
            # measurements have been lost from stdout or the waveforms.
            with self.subTest(experiment=experiment), TemporaryDirectory() as tmp:
                root = Path(tmp)
                outdir = root / "units"
                (outdir / cid).mkdir(parents=True)
                (root / "decks").mkdir()
                (root / "decks" / (cid + ".spice")).touch()
                bundle = root / "record"
                bundle.mkdir()
                graded = dict.fromkeys(campaign.graded_names(tb.checks), 1.0)
                self.assertLess(graded.keys(), tb.measure.keys())
                with patch.dict(campaign.EXTRACTORS, {experiment: lambda unit: graded}):
                    for destination in (None, bundle):
                        result, = campaign.collect(tb, points, [{"id": cid, "status": "pass"}], outdir, destination)
                        self.assertTrue(tb.measure.keys() - graded.keys() <= set(result.missing))
                        self.assertIn(REPORT_ONLY.get(experiment, "st_p_nd_vds_max"), result.missing)
                        self.assertEqual(result.status, "failed")
                        self.assertEqual(analyze_results(tb, points, [result])["n_ok"], 0)

    def test_no_write_fails_on_limits_and_execution_errors(self):
        tb = load(campaign.SIM_DIR / "tx-off")
        points = campaign.build_points(tb, ["tt"], [25], [3.0])
        result = PointResult(points[0], "ok", {"rin_p": 1e6, "rin_m": 1e6})
        errors = StringIO()
        with redirect_stderr(errors), redirect_stdout(StringIO()):
            self.assertEqual(campaign.report_disposable(tb, points, [result]), 0)
            result.measurements["rin_m"] = 103.36
            self.assertEqual(campaign.report_disposable(tb, points, [result]), 1)
            self.assertIn("rin_m min", errors.getvalue())
            result.status = "failed"
            self.assertEqual(campaign.report_disposable(tb, points, [result]), 1)
            self.assertEqual(campaign.report_disposable(tb, points, []), 1)

    def test_bindings_and_failed_trial_export_use_original_ids(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        points = campaign.build_points(tb, None, None, None)
        metrics = {}
        for name, limits in tb.checks.items():
            if "min" in limits and "max" in limits:
                metrics[name] = (limits["min"] + limits["max"]) / 2
            elif "min" in limits:
                metrics[name] = 1.0
            elif "max" in limits:
                metrics[name] = limits["max"] - 0.1
        results = [PointResult(p, "ok", dict(metrics)) for p in points]
        # Put each constraint at a different corner to detect a shared
        # hardcoded binding or a row joined by its position in the CSV.
        results[0].measurements["voh_m_note"] = 2.65
        results[1].measurements["iv_lo_p_excess"] = 0.12
        results[2].measurements["rf_ratio_p_max"] = 1.27
        results[3].measurements["rf_ratio_m_min"] = 0.85
        groups = ["TX-DC", "TX-Z", "TX-EDGE upper", "TX-EDGE lower"]
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            freeze(tb, bundle / "_batch/frozen")
            (bundle / dut_path(tb).name).write_bytes(dut_path(tb).read_bytes())
            campaign.export_metrics(bundle, tb, reversed(results))
            populations = [{"binding": group} for group in groups]
            campaign.resolve_bindings(populations, bundle)
            for population, point in zip(populations, points):
                self.assertEqual((population["corner"], population["temp_c"], population["vdd33"]),
                                 (point.corner.name, point.temp_c, point.vdd))
                self.assertIn(point.corner_id, population["source"])

            # A simulator can emit measurements before it exits with an error.
            results[0].status = "failed"
            path = campaign.export_metrics(bundle, tb, results)
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r["corner_id"] for r in rows], [p.corner_id for p in points])
            self.assertEqual((rows[0]["status"], rows[0]["verdict"], rows[0]["voh_m_note"]),
                             ("failed", "error", ""))
            self.assertEqual(rows[1]["verdict"], "fail")
            with self.assertRaises(campaign.CampaignError):
                campaign.resolve_bindings(populations, bundle)

    def test_live_binding_rejects_a_manifest_edit_since_the_grid_ran(self):
        bundle = campaign.SIM_DIR / "tx-line-drive/corners/20261228-082116-922a212"
        with TemporaryDirectory() as tmp:
            bench = Path(tmp) / "tx-line-drive/testbench"
            shutil.copytree(bundle / "_batch/frozen", bench)
            with (bench / "tb.json").open("a") as manifest:
                manifest.write("\n")
            with patch.object(campaign, "SIM_DIR", Path(tmp)), self.assertRaisesRegex(
                    campaign.CampaignError, "tb.json differs from the current tx-line-drive fixture"):
                campaign.resolve_bindings([{"binding": "TX-Z"}], bundle)

    def test_satisfied_zero_ceilings_do_not_mask_limiting_corner(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        points = campaign.build_points(tb, None, None, None)
        metrics = {}
        for name, limits in tb.checks.items():
            if "min" in limits and "max" in limits:
                metrics[name] = (limits["min"] + limits["max"]) / 2
            elif "min" in limits:
                metrics[name] = 1.0 if name.startswith("rf_ratio_") else limits["min"] + 0.1
            elif "max" in limits:
                metrics[name] = 1.0 if name.startswith("rf_ratio_") else limits["max"]
        results = [PointResult(point, "ok", dict(metrics)) for point in points]
        results[-1].measurements["rf_ratio_p_max"] = 1.10418
        results[4].measurements["z_hi_p"] = 43.9
        groups = ["TX-EDGE upper", "TX-Z"]
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            freeze(tb, bundle / "_batch/frozen")
            (bundle / dut_path(tb).name).write_bytes(dut_path(tb).read_bytes())
            path = campaign.export_metrics(bundle, tb, results)
            with path.open() as handle:
                self.assertTrue(all(row["verdict"] == "pass" for row in csv.DictReader(handle)))
            populations = [{"binding": group} for group in groups]
            campaign.resolve_bindings(populations, bundle)
            for pop, point, metric in zip(populations, (points[-1], points[4]),
                                          ("rf_ratio_p_max", "z_hi_p")):
                self.assertIn(f"{point.corner_id}, {metric} max", pop["source"])

            # A positive reversal or envelope excess still has a negative margin
            # and must bind ahead of an electrically passing corner.
            results[2].measurements["reversal_frac_max"] = 0.001
            results[3].measurements["iv_hi_p_excess"] = 0.001
            path = campaign.export_metrics(bundle, tb, results)
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[2]["verdict"], "fail")
            self.assertEqual(rows[3]["verdict"], "fail")
            campaign.resolve_bindings(populations, bundle)
            for pop, point, metric in zip(populations, (points[2], points[3]),
                                          ("reversal_frac_max", "iv_hi_p_excess")):
                self.assertIn(f"{point.corner_id}, {metric} max", pop["source"])


class ReceiverCampaignTests(unittest.TestCase):
    """Per-experiment DUT selection, the VDD override and the RX binding."""

    def test_each_experiment_stages_its_own_dut_and_parameters(self):
        self.assertEqual(dut_path(load(campaign.SIM_DIR / "tx-off")).name, "usb2_fs_tx.spice")
        self.assertEqual(dut_path(load(campaign.SIM_DIR / "rx-mismatch")).name, "usb2_fs_rx.spice")
        self.assertEqual(dut_path(load(campaign.SIM_DIR / "rpu-attach")).name, "usb2_fs_rpu.spice")
        pdk = PDK
        expectations = {"tx-off": ("rser_scale=1", "ramp_scale=1"), "rx-diff": ("vos_mv=0",),
                        "rpu-cal": ("mm_en=1",)}
        for experiment, parameters in expectations.items():
            tb = load(campaign.SIM_DIR / experiment)
            point, = campaign.build_points(tb, ["tt"], [25], [3.3])
            with TemporaryDirectory() as tmp, self.subTest(experiment=experiment):
                decks = Path(tmp) / "decks"
                campaign.write_decks(tb, pdk, [point], decks, style="klt")
                deck = (decks / f"{point.corner_id}.spice").read_text()
                self.assertIn(f'.include "{dut_path(load(campaign.SIM_DIR / experiment)).name}"', deck)
                self.assertTrue((decks / dut_path(load(campaign.SIM_DIR / experiment)).name).is_file())
                for parameter in parameters:
                    self.assertIn(f".param {parameter}\n", deck)
                for other in {"rser_scale", "ramp_scale", "vos_mv"} - {p.split("=")[0] for p in parameters}:
                    self.assertNotIn(f".param {other}=", deck)

    def test_lv_rail_override_reaches_every_deck_without_touching_the_grid(self):
        tb = load(campaign.SIM_DIR / "rx-diff")
        points = campaign.build_points(tb, ["tt"], [25], [3.0])
        params = campaign.lv_rail_override(tb, points, 1.32)
        self.assertEqual(params, {points[0].corner_id: {"vdd_lv": "1.32"}})
        self.assertEqual(campaign.lv_rail_override(tb, points, None), {})
        with TemporaryDirectory() as tmp:
            deck_dir = Path(tmp) / "decks"
            campaign.write_decks(tb, PDK, points, deck_dir, style="klt", point_params=params)
            deck = (deck_dir / f"{points[0].corner_id}.spice").read_text()
            # The override replaces the manifest's VDD-from-VDD33 expression.
            self.assertIn(".param vdd_lv=1.32\n", deck)
            self.assertNotIn("1.1*(vdd_val/vdd_nom-1)", deck)
            self.assertIn(".param vdd_val=3.0\n", deck)

    def test_lv_rail_override_reaches_the_transmitter_decks_through_vdd_lv_ovr(self):
        # The TX fragments derive VDD from VDD33 themselves; an opposing rail
        # reaches them only through the vdd_lv_ovr parameter they declare.
        for experiment in ("tx-line-drive", "tx-off", "tx-param-check"):
            tb = load(campaign.SIM_DIR / experiment)
            self.assertEqual(tb.params["vdd_lv_ovr"], campaign.LV_RAIL_DEFAULT)
            points = campaign.build_points(tb, ["tt"], [25, 25], [3.0, 3.6])
            params = campaign.lv_rail_override(tb, points, None, {3.0: 1.32, 3.6: 1.08})
            self.assertEqual({cid: p for cid, p in params.items()}, {
                points[0].corner_id: {"vdd_lv_ovr": "1.32"}, points[1].corner_id: {"vdd_lv_ovr": "1.08"}})
            with TemporaryDirectory() as tmp:
                deck_dir = Path(tmp) / "decks"
                campaign.write_decks(tb, PDK, points, deck_dir, style="klt", point_params=params)
                for point, rail in zip(points, ("1.32", "1.08")):
                    text = (deck_dir / f"{point.corner_id}.spice").read_text()
                    self.assertIn(f".param vdd_lv_ovr={rail}\n", text)
                    # The paired expression stays in the fragment; the parameter selects it.
                    self.assertIn("vdd_lv_ovr >= 0 ? vdd_lv_ovr :", tb.include_path.read_text())
                    self.assertIn('.include "tb_', text)

    def test_lv_rail_override_is_refused_by_a_bench_without_the_parameter(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        tb.params.pop("vdd_lv_ovr")
        self.assertEqual(lv_rail_override(tb, campaign.build_points(tb, ["tt"], [25], [3.0]), None), {})
        points = campaign.build_points(tb, ["tt"], [25], [3.0])
        for flags in ({"lv_rail": 1.32}, {"lv_rails": {3.0: 1.32}}):
            with self.subTest(flags=flags), self.assertRaisesRegex(campaign.CampaignError, "would not reach the deck"):
                lv_rail_override(tb, points, **flags)

    def test_superseding_a_population_needs_one_label_and_a_reason(self):
        config = campaign.SIM_DIR / "rx-se" / "campaign.json"
        for kwargs in ({"supersede_reason": "why"}, {"label": "nominal"}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(campaign.CampaignError, "replaces one record"):
                campaign.mismatch("rx-se", config, backend="local", no_write=True, supersedes="old", **kwargs)

    def test_negative_control_is_per_experiment(self):
        self.assertEqual(campaign.negative_control("tx-mismatch", scale=1.6), {"rser_scale": "1.6"})
        self.assertEqual(campaign.negative_control("rx-mismatch", offset_mv=220.0), {"vos_mv": "220.0"})
        self.assertEqual(campaign.negative_control("rx-mismatch"), {"vos_mv": "0.0"})

    def test_mismatch_resolves_the_control_once_per_population(self):
        config = {"populations": [
            {"label": "a", "corner": "tt", "temp_c": 25, "vdd33": 3.3, "count": 3, "first_seed": 11},
            {"label": "b", "corner": "tt", "temp_c": 25, "vdd33": 3.3, "count": 2, "first_seed": 21, "mm_en": 0}]}
        for experiment, options, control in (("tx-mismatch", {"scale": 1.6}, {"rser_scale": "1.6"}),
                                             ("rx-mismatch", {"offset_mv": 220.0}, {"vos_mv": "220.0"})):
            with self.subTest(experiment=experiment), TemporaryDirectory() as tmp:
                path = Path(tmp) / "campaign.json"
                path.write_text(json.dumps(config))
                with patch.object(campaign, "run", return_value=0) as run, \
                        patch.object(campaign, "negative_control", wraps=campaign.negative_control) as lookup:
                    self.assertEqual(campaign.mismatch(experiment, path, backend="local", no_write=True, **options), 0)
                self.assertEqual(lookup.call_count, 2)
                for call, seeds, mm_en in zip(run.call_args_list, ([11, 12, 13], [21, 22]), (1, 0), strict=True):
                    params = call.kwargs["point_params"]
                    self.assertEqual([params[p.corner_id] for p in call.kwargs["points"]],
                                     [{"mc_seed": seed, "mm_en": mm_en, **control} for seed in seeds])
                    self.assertEqual({k: call.kwargs["extra"][k] for k in control}, control)

    def test_rx_binding_allows_an_unanswered_report_only_delay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bench = root / "rx-diff" / "testbench"
            shutil.copytree(campaign.SIM_DIR / "rx-diff/testbench", bench)
            path = bench / "tb.json"
            manifest = json.loads(path.read_text())
            for label, spec in (("report_only", {"description": "delay when answered"}), ("graded", {"max": 50.0})):
                bundle = root / label
                with self.subTest(spec=spec), patch.object(campaign, "SIM_DIR", root):
                    manifest["checks"]["tpd_rise_ns"] = spec
                    path.write_text(json.dumps(manifest))
                    tb = load(bench)
                    freeze(tb, bundle / "_batch/frozen")
                    shutil.copyfile(dut_path(tb), bundle / dut_path(tb).name)
                    points = campaign.build_points(tb, None, None, None)
                    metrics = {name: 0.0 for name in tb.checks if name != "tpd_rise_ns"}
                    results = [PointResult(p, "ok", dict(metrics, tpd_unanswered=1.0)) for p in points]
                    results[7].measurements["trip_hi_mv_max"] = 210.0
                    campaign.export_metrics(bundle, tb, results)
                    population = [{"binding": "RX-DIFF"}]
                    if "max" in spec:
                        with self.assertRaisesRegex(campaign.CampaignError, "tpd_rise_ns"):
                            campaign.resolve_bindings(population, bundle, "rx-diff")
                    else:
                        campaign.resolve_bindings(population, bundle, "rx-diff")
                        self.assertIn(points[7].corner_id, population[0]["source"])

    def test_rx_binding_selects_the_worst_trip_point(self):
        tb = load(campaign.SIM_DIR / "rx-diff")
        points = campaign.build_points(tb, None, None, None)
        metrics = {name: (limits["min"] if "min" in limits else limits["max"] - 10.0)
                   for name, limits in tb.checks.items() if "min" in limits or "max" in limits}
        metrics.update(trip_hi_mv_max=-5.0, trip_lo_mv_max=5.0, v_hi_frac_min=1.0, v_lo_frac_max=0.0)
        results = [PointResult(point, "ok", dict(metrics)) for point in points]
        results[7].measurements["trip_lo_mv_max"] = 12.0
        results[19].measurements["trip_hi_mv_max"] = 30.0
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "bundle"
            bundle.mkdir()
            freeze(tb, bundle / "_batch/frozen")
            (bundle / dut_path(load(campaign.SIM_DIR / "rx-diff")).name).write_bytes(dut_path(load(campaign.SIM_DIR / "rx-diff")).read_bytes())
            campaign.export_metrics(bundle, tb, reversed(results))
            population = [{"binding": "RX-DIFF"}]
            campaign.resolve_bindings(population, bundle, "rx-diff")
            self.assertEqual((population[0]["corner"], population[0]["temp_c"], population[0]["vdd33"]),
                             (points[19].corner.name, points[19].temp_c, points[19].vdd))
            self.assertIn(f"{points[19].corner_id}, trip_hi_mv_max max", population[0]["source"])
            # A TX group cannot be resolved against an RX grid.
            with self.assertRaisesRegex(campaign.CampaignError, "names no metric"):
                campaign.resolve_bindings([{"binding": "TX-DC"}], bundle, "rx-diff")
            # A mismatch bench selects its binding from a PVT record bundle:
            # the PVT experiment comes from the bundle's path, not from the
            # caller's differently named bench.
            shutil.copytree(bundle, root / "rx-diff" / campaign.EVIDENCE_DIR / "grid-record")
            population = [{"binding": "RX-DIFF"}]
            campaign.resolve_bindings(population, root / "rx-diff" / campaign.EVIDENCE_DIR / "grid-record", "rx-mismatch")
            self.assertEqual(population[0]["corner"], points[19].corner.name)


class PullUpCampaignTests(unittest.TestCase):
    """The ATTACH campaign: one held code per die, the opposing rails, and
    the per-die gate."""

    @staticmethod
    def code_of(corner_name: str) -> int:
        """The code a die's resistor section implies; the MOS corner does not
        move it, as in the recorded calibration."""
        if corner_name.endswith("_res_bcs"):
            return 7
        return 25 if corner_name.endswith("_res_wcs") else 16

    def fake_execute(self, calls, margins=None):
        """A stand-in for ``execute``: it records each run and grades every
        point inside the envelope, with the code the die's name implies.
        ``margins`` maps a corner id to the envelope margin to report."""
        def rows(experiment, points):
            if experiment == "rpu-cal":
                return [PointResult(p, "ok", {"cal_code": float(self.code_of(p.corner.name)), "cal_min_step_a": 2e-5})
                        for p in points]
            return [PointResult(p, "ok", {"env_margin_min": (margins or {}).get(p.corner_id, 0.02), "t_attach_us": 0.1})
                    for p in points]

        def execute(experiment, *, points, point_params=None, lv_rail=None, result_notes=None, annotate=None, **kwargs):
            tb = load(campaign.SIM_DIR / experiment) if isinstance(experiment, str) else experiment
            experiment = tb.experiment
            results = rows(experiment, points)
            if annotate:
                annotate(tb, results)
            calls.append({"experiment": experiment, "points": list(points), "params": point_params, "lv_rail": lv_rail,
                          "verdict": result_notes(tb, results) if result_notes else [], **kwargs})
            failed = any(campaign.evaluate(tb.checks, row.measurements) for row in results)
            record = None if kwargs.get("no_write") else {"record_id": f"{experiment}-record", "status": "fail" if failed else "pass"}
            return int(failed), record, results
        return execute

    def test_attach_calibrates_once_then_holds_the_code_through_every_point(self):
        calls = []
        with patch.object(campaign, "execute", self.fake_execute(calls)), redirect_stdout(StringIO()) as out:
            self.assertEqual(campaign.attach(backend="batch", no_write=False), 0)
        self.assertEqual([call["experiment"] for call in calls],
                         ["rpu-cal", "rpu-attach", "rpu-attach", "rpu-attach"])
        self.assertEqual([len(call["points"]) for call in calls], [15, 135, 45, 45],
                         "a calibration per die, the 45-point grid at each of three resistor sections, then each opposing rail")
        calibration, grid, low, high = calls
        self.assertEqual({(p.temp_c, p.vdd) for p in calibration["points"]}, {(25.0, 3.3)}, "the declared condition")
        self.assertIn("calibration record rpu-cal-record", grid["notes"][0])
        for call in (grid, low, high):
            codes = {p.corner_id: call["params"][p.corner_id]["rpu_code"] for p in call["points"]}
            self.assertEqual(set(codes.values()), {7, 16, 25}, "the resistor corner picks the code")
            self.assertEqual({cid: self.code_of(cid.rsplit("_", 2)[0]) for cid in codes}, codes,
                             "and it is the same code on every point of a die")
            self.assertEqual(set().union(*map(set, call["params"].values())) - {"rpu_code"}, set(),
                             "no other parameter moves with the code")
        self.assertEqual({p.vdd for p in grid["points"]}, {3.0, 3.3, 3.6})
        self.assertEqual({p.temp_c for p in grid["points"]}, {-40.0, 25.0, 125.0})
        self.assertEqual(grid["lv_rail"], None, "the paired rails derive VDD from VDD33")
        self.assertEqual((low["lv_rail"], {p.vdd for p in low["points"]}), (1.32, {3.0}))
        self.assertEqual((high["lv_rail"], {p.vdd for p in high["points"]}), (1.08, {3.6}))
        for call in (low, high):
            self.assertIn("Opposing rail extreme", call["subset_reason"])
            self.assertEqual(call["notes"], grid["notes"], "the provenance and the held codes travel with every record")
            self.assertEqual(len(call["verdict"]), 16, "a verdict line per die under the summary")
        self.assertIn("15 of 15 dies pass", grid["verdict"][0])
        self.assertEqual(next(line for line in grid["verdict"] if line.startswith("tt:")),
                         "tt: pass, 9 points, worst envelope margin 2.000 % of the nominal current at tt_-40c_3.00v")
        self.assertIn("ATTACH: 15 of 15 dies pass every one of their points", out.getvalue())

    def test_attach_summaries_follow_each_grids_frozen_checks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for experiment in ("rpu-cal", "rpu-attach"):
                shutil.copytree(campaign.SIM_DIR / experiment / "testbench", root / experiment / "testbench")
            path = root / "rpu-attach/testbench/tb.json"
            manifest = json.loads(path.read_text())

            grid_benches = []

            def load_grid(directory):
                tb = load(directory)
                if tb.experiment == "rpu-attach":
                    grid_benches.append(tb)
                return tb

            def collect(tb, points, *_):
                # Tighten the next grid during calibration, then relax the live
                # manifest during the paired run. Its opposing run sees the edit.
                if tb.experiment == "rpu-cal":
                    manifest["checks"]["t_attach_us"]["max"] = 0.01
                    metrics = {"cal_code": 16.0, "cal_min_step_a": 2e-5}
                else:
                    grid_benches[-1].checks["t_attach_us"]["max"] = 2.5
                    manifest["checks"]["t_attach_us"]["max"] = 2.5
                    metrics = {"env_margin_min": 0.02, "t_attach_us": 0.1}
                path.write_text(json.dumps(manifest))
                return [PointResult(p, "ok", dict(metrics)) for p in points]

            with patch.object(campaign, "load", load_grid), patch.object(campaign, "SIM_DIR", root), \
                    patch.object(campaign, "find_sg13g2_pdk", return_value=PDK), \
                    patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                    patch.object(campaign, "run_klt", return_value={}), patch.object(campaign, "collect", collect), \
                    redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as errors:
                rc = campaign.attach(backend="local", corner_names=["tt"], temps=[25], supplies=[3.0],
                                     no_write=True, allow_toolchain_drift=True)
            self.assertEqual(rc, 1)
            self.assertIn("t_attach_us max limit=0.01", errors.getvalue())
            self.assertIn("FAIL die tt (paired rails)", out.getvalue())
            self.assertIn("pass die tt (VDD33 3 V, VDD 1.32 V)", out.getvalue())
            self.assertIn("ATTACH: 0 of 1 dies pass", out.getvalue())

    def test_a_disposable_calibration_leaves_no_record_to_cite(self):
        # --no-write is the documented way to probe one die on a host: the
        # calibration then writes no record, and the campaign must still run.
        for no_write in (True, False):
            calls = []
            with self.subTest(no_write=no_write), \
                    patch.object(campaign, "execute", self.fake_execute(calls)), redirect_stdout(StringIO()):
                self.assertEqual(campaign.attach(backend="local", no_write=no_write, opposing=False, corner_names=["tt"]), 0)
            self.assertEqual([call["experiment"] for call in calls], ["rpu-cal", "rpu-attach"])
            self.assertEqual("calibration record rpu-cal-record" in calls[1]["notes"][0], not no_write)

    def test_attach_fails_when_a_die_fails_at_one_point(self):
        # ss / res_wcs at 125 C and 3.0 V: the binding point of the record.
        calls = []
        margins = {"ss_res_wcs_125c_3.00v": -0.002}
        with patch.object(campaign, "execute", self.fake_execute(calls, margins)), redirect_stdout(StringIO()) as out:
            self.assertEqual(campaign.attach(backend="batch", no_write=True, supersedes="old-grid"), 1)
        grid = calls[1]
        self.assertEqual(grid["supersedes"], "old-grid")
        self.assertIn("14 of 15 dies pass", grid["verdict"][0])
        failing = next(line for line in grid["verdict"] if line.startswith("ss_res_wcs:"))
        self.assertEqual(failing, "ss_res_wcs: FAIL, 9 points, worst envelope margin -0.200 % of the nominal current "
                                 "at ss_res_wcs_125c_3.00v")
        self.assertIn("ATTACH: 14 of 15 dies pass every one of their points", out.getvalue())

    def test_negative_control_forces_one_code_and_skips_the_opposing_rails(self):
        calls = []
        with patch.object(campaign, "execute", self.fake_execute(calls)), redirect_stdout(StringIO()) as out:
            campaign.attach(backend="batch", no_write=True, fixed_code=16, temps=[25], supplies=[3.3])
        self.assertEqual([call["experiment"] for call in calls], ["rpu-attach"], "no calibration is run")
        control, = calls
        self.assertEqual(len(control["points"]), 15)
        self.assertEqual({p["rpu_code"] for p in control["params"].values()}, {16})
        self.assertIn("must fail at the resistor corners", control["subset_reason"])
        self.assertIn("negative control, code 16", out.getvalue())
        with self.assertRaisesRegex(campaign.CampaignError, "0..31"):
            campaign.attach(backend="batch", no_write=True, fixed_code=32)

    def test_codes_come_from_a_recorded_calibration_or_every_die_fails_to_start(self):
        calls = []
        recorded = {"tt": 16, "tt_res_bcs": 7}
        with patch.object(campaign, "codes_from_record", return_value=recorded) as read, \
                patch.object(campaign, "execute", self.fake_execute(calls)), redirect_stdout(StringIO()):
            campaign.attach(backend="batch", no_write=True, codes_from="cal-record", opposing=False,
                            corner_names=["tt", "tt_res_bcs"])
        read.assert_called_once_with("cal-record")
        self.assertEqual([call["experiment"] for call in calls], ["rpu-attach"], "the calibration is not re-run")
        with patch.object(campaign, "codes_from_record", return_value={"tt": 16}):
            with self.assertRaisesRegex(campaign.CampaignError, "no code for: tt_res_bcs"):
                campaign.attach(backend="batch", no_write=True, codes_from="cal-record", corner_names=["tt", "tt_res_bcs"])
        with self.assertRaisesRegex(campaign.CampaignError, "no retained calibration sweeps"):
            campaign.codes_from_record("19700101-000000-0000000")

    def test_codes_read_back_from_a_retained_calibration(self):
        dies = campaign.resolve_corners(["tt", "tt_res_bcs", "ss_res_wcs"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "rpu-cal" / campaign.EVIDENCE_DIR / "cal-record"
            for index, die in enumerate(dies):
                retained_calibration(root / f"{die.name}_25c_3.30v", self.code_of(die.name), compress=index == 1)
            with patch.object(campaign, "SIM_DIR", Path(tmp)):
                self.assertEqual(campaign.codes_from_record("cal-record"),
                                 {die.name: self.code_of(die.name) for die in dies})
            with patch.object(campaign, "SIM_DIR", root.parent.parent):
                with self.assertRaisesRegex(campaign.CampaignError, "no retained calibration sweeps"):
                    campaign.codes_from_record("19700101-000000-0000000")
            # A die with no retained sweep is absent from the codes, and the
            # campaign refuses to grade a die it has no code for.
            (root / "tt_res_bcs_25c_3.30v" / "cal.txt.gz").unlink()
            with patch.object(campaign, "SIM_DIR", Path(tmp)), \
                    self.assertRaisesRegex(campaign.CampaignError, "no code for: tt_res_bcs"):
                campaign.attach_codes(dies, backend="batch", no_write=True, fixed_code=None, codes_from="cal-record",
                                      allow_toolchain_drift=False)

    def test_a_calibration_that_does_not_pass_stops_the_campaign(self):
        calls = []
        real_codes = self.code_of

        def non_monotonic(experiment, *, points, no_write, **kwargs):
            calls.append(experiment)
            rows = [PointResult(p, "ok", {"cal_code": float(real_codes(p.corner.name)), "cal_min_step_a": -1e-6})
                    for p in points]
            return 1, None if no_write else {"record_id": "cal", "status": "fail"}, rows

        with patch.object(campaign, "execute", non_monotonic):
            for no_write, message in ((True, "failed its calibration checks"), (False, "calibration record cal is fail")):
                with self.subTest(no_write=no_write), self.assertRaisesRegex(campaign.CampaignError, message):
                    campaign.attach(backend="batch", no_write=no_write)
        self.assertEqual(calls, ["rpu-cal", "rpu-cal"], "nothing is graded on a failed calibration")

    def test_lv_rail_override_reaches_the_pull_up_decks_beside_the_code(self):
        tb = load(campaign.SIM_DIR / "rpu-attach")
        points, params = campaign.attach_points(campaign.resolve_corners(["tt", "ss"]), [25], [3.0], {"tt": 16, "ss": 25})
        self.assertEqual([p.corner_id for p in points], ["tt_25c_3.00v", "ss_25c_3.00v"])
        self.assertEqual(params, {"tt_25c_3.00v": {"rpu_code": 16}, "ss_25c_3.00v": {"rpu_code": 25}})
        for point in points:
            params[point.corner_id].update(campaign.lv_rail_override(tb, [point], 1.32)[point.corner_id])
        with TemporaryDirectory() as tmp:
            deck_dir = Path(tmp) / "decks"
            campaign.write_decks(tb, PDK, points, deck_dir, style="klt", point_params=params)
            deck = (deck_dir / "tt_25c_3.00v.spice").read_text()
            self.assertIn(".param vdd_lv=1.32\n", deck)
            self.assertIn(".param rpu_code=16\n", deck)
            self.assertNotIn("1.1*(vdd_val/vdd_nom-1)", deck)
            self.assertIn(".param vdd_val=3.0\n", deck)


class SharedFixtureTests(unittest.TestCase):
    FRAGMENT = "tb_line_drive.spice"

    def test_parameter_check_adds_only_the_reference_divider_to_line_drive(self):
        drive = load(campaign.SIM_DIR / "tx-line-drive")
        check = load(campaign.SIM_DIR / "tx-param-check")
        self.assertEqual(check.params, drive.params)
        self.assertEqual(check.analyses, drive.analyses)
        self.assertEqual(check.checks, drive.checks)
        self.assertEqual(check.measure.keys() - drive.measure.keys(), {"ref_rppd_ohm"})
        self.assertEqual({key: check.measure[key] for key in drive.measure}, drive.measure)
        circuit = spice_lines(check.include_path.read_text())
        self.assertEqual([line for line in circuit if line.split()[0] not in ("XREF", "RREF")],
                         spice_lines(drive.include_path.read_text()))

    def test_mismatch_fragment_links_to_the_line_drive_fixture(self):
        link = campaign.SIM_DIR / "tx-mismatch" / "testbench" / self.FRAGMENT
        self.assertTrue(link.is_symlink(), "the mismatch bench must share, not copy, the line-drive fixture")
        self.assertEqual(os.readlink(link), f"../../tx-line-drive/testbench/{self.FRAGMENT}")
        self.assertEqual(load(campaign.SIM_DIR / "tx-mismatch").netlist_sha256,
                         load(campaign.SIM_DIR / "tx-line-drive").netlist_sha256)

    def test_mismatch_manifests_extend_their_source_benches(self):
        # A twin states only what differs from its source: the fragment by
        # the symlink above, and the stimulus, measures, parameters and
        # limits by ``extends``, so they are edited once, in the source.
        for twin, source in (("rx-mismatch", "rx-diff"), ("tx-mismatch", "tx-line-drive")):
            with self.subTest(twin=twin):
                declared = json.loads((campaign.SIM_DIR / twin / "testbench" / "tb.json").read_text())
                self.assertEqual((campaign.SIM_DIR / twin / "testbench" / declared["extends"]).resolve(),
                                 (campaign.SIM_DIR / source / "testbench" / "tb.json").resolve())
                self.assertLessEqual(set(declared), {"extends", "name", "description", "claim", "evidence"})
                derived, base = load(campaign.SIM_DIR / twin), load(campaign.SIM_DIR / source)
                self.assertEqual(derived.name, twin)
                for key in ("analyses", "measure", "params", "checks", "corners",
                            "netlist_provenance", "netlist_sha256"):
                    self.assertEqual(getattr(derived, key), getattr(base, key), key)

    def test_mismatch_decks_are_the_source_decks_under_another_name(self):
        for twin, source, resistor_count in (("rx-mismatch", "rx-diff", 2),
                                             ("tx-mismatch", "tx-line-drive", 10)):
            with self.subTest(twin=twin), TemporaryDirectory() as tmp:
                decks = []
                for bench in (twin, source):
                    tb = load(campaign.SIM_DIR / bench)
                    pvt, = campaign.build_points(tb, ["tt"], [25], [3.3])
                    point = PvtPoint(mismatch_corner(pvt.corner), pvt.temp_c, pvt.vdd)
                    directory = Path(tmp) / bench
                    campaign.write_decks(tb, PDK, [point], directory, style="klt",
                                         seeds={point.corner_id: 10001})
                    decks.append((directory / f"{point.corner_id}.spice").read_text())
                header = f"* {twin} @ {point.corner_id} -- GENERATED"
                self.assertTrue(decks[0].startswith(header), decks[0].splitlines()[0])
                self.assertEqual(decks[0].replace(header, f"* {source} @ {point.corner_id} -- GENERATED", 1), decks[1])
                self.assertEqual(decks[0].count("\nalter n."), 3 * resistor_count)

    def test_shared_fragment_freezes_and_stages_as_a_regular_file(self):
        tb = load(campaign.SIM_DIR / "tx-mismatch")
        self.assertEqual(tb.netlist.name, self.FRAGMENT)
        point, = campaign.build_points(tb, ["tt"], [25], [3.3])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            frozen = freeze(tb, root / "frozen")
            campaign.write_decks(tb, PDK, [point], root / "decks", style="klt",
                                 seeds={point.corner_id: 10001})
            for path in (frozen / self.FRAGMENT, root / "decks" / self.FRAGMENT):
                self.assertTrue(path.is_file() and not path.is_symlink(), path)
                self.assertEqual(path.read_bytes(), tb.captured_netlist())
            # The frozen manifest is the merged one, so it needs no source.
            frozen_manifest = json.loads((frozen / "tb.json").read_bytes())
            self.assertNotIn("extends", frozen_manifest)
            self.assertEqual(frozen_manifest["checks"], tb.checks)
            reloaded = load(frozen)
            self.assertEqual((reloaded.manifest_sha256, reloaded.netlist_sha256),
                             (tb.manifest_sha256, tb.netlist_sha256))
            self.assertEqual(reloaded.checks, load(campaign.SIM_DIR / "tx-line-drive").checks)
            deck = (root / "decks" / f"{point.corner_id}.spice").read_text()
            self.assertIn(f'.include "{self.FRAGMENT}"', deck)
            self.assertIn("setseed 10001", deck)

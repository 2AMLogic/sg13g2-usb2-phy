"""Regression checks for per-unit provenance and binding-grid selection."""
import csv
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

from harness.pdk import Pdk
from harness.report import analyze_results, matrix_conformance
from harness.runner import PointResult
from harness.testbench import freeze
from sg13g2 import campaign
from sg13g2.benches import LINE_DRIVE_LIMITS, LIMITS
from sg13g2.deck import load
from sg13g2.pdk import find_sg13g2_pdk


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
                shutil.copytree(source / "testbench", experiment / "testbench")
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
            shutil.copytree(source / "testbench", experiment / "testbench")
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

    def test_manifest_and_csv_gates_match(self):
        for experiment, limits in LIMITS.items():
            checks = load(campaign.SIM_DIR / experiment).checks
            self.assertEqual(limits, {
                name: {k: v for k, v in spec.items() if k in ("min", "max")}
                for name, spec in checks.items()
            })

    def test_collection_requires_all_declared_measurements_in_both_modes(self):
        for experiment in LIMITS:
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
                graded = dict.fromkeys(tb.checks, 1.0)
                self.assertLess(graded.keys(), tb.measure.keys())
                with patch.dict(campaign.EXTRACTORS, {experiment: lambda unit: graded}):
                    for destination in (None, bundle):
                        result, = campaign.collect(tb, points, [{"id": cid, "status": "pass"}], outdir, destination)
                        self.assertTrue(tb.measure.keys() - graded.keys() <= set(result.missing))
                        self.assertTrue(tb.measure.keys() - graded.keys(), "each bench reports metrics it does not grade")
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
        for name, limits in LINE_DRIVE_LIMITS.items():
            if "min" in limits and "max" in limits:
                metrics[name] = (limits["min"] + limits["max"]) / 2
            elif "min" in limits:
                metrics[name] = 1.0
            else:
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
            (bundle / campaign.dut_path(tb).name).write_bytes(campaign.dut_path(tb).read_bytes())
            campaign.export_metrics(bundle, tb.experiment, reversed(results))
            populations = [{"binding": group} for group in groups]
            campaign.resolve_bindings(populations, bundle)
            for population, point in zip(populations, points):
                self.assertEqual((population["corner"], population["temp_c"], population["vdd33"]),
                                 (point.corner.name, point.temp_c, point.vdd))
                self.assertIn(point.corner_id, population["source"])

            # A simulator can emit measurements before it exits with an error.
            results[0].status = "failed"
            path = campaign.export_metrics(bundle, tb.experiment, results)
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r["corner_id"] for r in rows], [p.corner_id for p in points])
            self.assertEqual((rows[0]["status"], rows[0]["verdict"], rows[0]["voh_m_note"]),
                             ("failed", "error", ""))
            self.assertEqual(rows[1]["verdict"], "fail")
            with self.assertRaises(campaign.CampaignError):
                campaign.resolve_bindings(populations, bundle)

    def test_satisfied_zero_ceilings_do_not_mask_limiting_corner(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        points = campaign.build_points(tb, None, None, None)
        metrics = {}
        for name, limits in LINE_DRIVE_LIMITS.items():
            if "min" in limits and "max" in limits:
                metrics[name] = (limits["min"] + limits["max"]) / 2
            elif "min" in limits:
                metrics[name] = 1.0 if name.startswith("rf_ratio_") else limits["min"] + 0.1
            else:
                metrics[name] = 1.0 if name.startswith("rf_ratio_") else limits["max"]
        results = [PointResult(point, "ok", dict(metrics)) for point in points]
        results[-1].measurements["rf_ratio_p_max"] = 1.10418
        results[4].measurements["z_hi_p"] = 43.9
        groups = ["TX-EDGE upper", "TX-Z"]
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            freeze(tb, bundle / "_batch/frozen")
            (bundle / campaign.dut_path(tb).name).write_bytes(campaign.dut_path(tb).read_bytes())
            path = campaign.export_metrics(bundle, tb.experiment, results)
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
            path = campaign.export_metrics(bundle, tb.experiment, results)
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[2]["verdict"], "fail")
            self.assertEqual(rows[3]["verdict"], "fail")
            campaign.resolve_bindings(populations, bundle)
            for pop, point, metric in zip(populations, (points[2], points[3]),
                                          ("reversal_frac_max", "iv_hi_p_excess")):
                self.assertIn(f"{point.corner_id}, {metric} max", pop["source"])


class SharedFixtureTests(unittest.TestCase):
    PDK = Pdk(name="sg13g2", path=Path("/nonexistent-pdk"), variant="ihp-sg13g2", source="test",
              model_lib_rel="libs.tech/ngspice/models/cornerMOSlv.lib")
    FRAGMENT = "tb_line_drive.spice"

    def test_mismatch_fragment_links_to_the_line_drive_fixture(self):
        link = campaign.SIM_DIR / "tx-mismatch" / "testbench" / self.FRAGMENT
        self.assertTrue(link.is_symlink(), "the mismatch bench must share, not copy, the line-drive fixture")
        self.assertEqual(os.readlink(link), f"../../tx-line-drive/testbench/{self.FRAGMENT}")
        self.assertEqual(load(campaign.SIM_DIR / "tx-mismatch").netlist_sha256,
                         load(campaign.SIM_DIR / "tx-line-drive").netlist_sha256)

    def test_shared_fragment_freezes_and_stages_as_a_regular_file(self):
        tb = load(campaign.SIM_DIR / "tx-mismatch")
        self.assertEqual(tb.netlist.name, self.FRAGMENT)
        point, = campaign.build_points(tb, ["tt"], [25], [3.3])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            frozen = freeze(tb, root / "frozen")
            campaign.write_decks(tb, self.PDK, [point], root / "decks", style="klt",
                                 seeds={point.corner_id: 10001})
            for path in (frozen / self.FRAGMENT, root / "decks" / self.FRAGMENT):
                self.assertTrue(path.is_file() and not path.is_symlink(), path)
                self.assertEqual(path.read_bytes(), tb.captured_netlist())
            reloaded = load(frozen)
            self.assertEqual((reloaded.manifest_sha256, reloaded.netlist_sha256),
                             (tb.manifest_sha256, tb.netlist_sha256))
            deck = (root / "decks" / f"{point.corner_id}.spice").read_text()
            self.assertIn(f'.include "{self.FRAGMENT}"', deck)
            self.assertIn("setseed 10001", deck)

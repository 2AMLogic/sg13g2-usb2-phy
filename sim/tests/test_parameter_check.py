"""The mismatch parameter check's comparison rules, on hand-built metrics."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import gzip
import hashlib
import json
from io import StringIO
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.testbench import freeze
from sg13g2.corners import mismatch_corner
from sg13g2.deck import DUT_NETLIST, compose_deck, dut_path, load, resistor_centring_lines
from sg13g2.parameter_check import RX_CHECK_METRICS, compare, main, perturbation, sample, rx_metrics
from sg13g2.rx import RX_DIFF_OUTPUTS
from tests.test_deck import PDK, POINT
from tests.test_rx import unit

#: The graded metrics of the TX benches, as their manifest names them.
NAMES = list(load(Path(__file__).resolve().parents[1] / "tx-line-drive").checks)
PVT = {name: 1.0 for name in NAMES}
PVT.update({"vol_p": 0.09, "voh_p": 3.0, "z_hi_p": 34.0, "t_p_jk": 7.5, "xc_jk": 1.65, "rf_ratio_p_min": 1.0})


class CompareTests(unittest.TestCase):
    def compare(self, check):
        return compare(PVT, check, NAMES)

    def test_identical_metrics_agree(self):
        self.assertEqual(self.compare(dict(PVT)), [])

    def test_small_offsets_are_within_tolerance(self):
        check = dict(PVT, vol_p=0.0905, z_hi_p=34.3, t_p_jk=7.6, xc_jk=1.60)
        self.assertEqual(self.compare(check), [])

    def test_row_sized_offsets_disagree(self):
        check = dict(PVT, z_hi_p=36.0, t_p_jk=8.5, xc_jk=1.9)
        self.assertEqual(sorted(name for name, *_ in self.compare(check)), ["t_p_jk", "xc_jk", "z_hi_p"])

    def test_levels_have_an_absolute_five_mv_tolerance(self):
        for name, ref, crossing in (("voh_p", 2.84, 2.77), ("vol_m_note", 0.29, 0.31)):
            with self.subTest(name=name):
                def disagreements(value):
                    return compare({name: ref}, {name: value}, [name])
                for sign in (-1, 1):
                    self.assertFalse(disagreements(ref + sign * 0.005))
                    self.assertTrue(disagreements(ref + sign * 0.00501))
                self.assertTrue(disagreements(crossing))

    def test_missing_metric_disagrees(self):
        check = dict(PVT)
        del check["xc_kj"]
        self.assertEqual([name for name, *_ in self.compare(check)], ["xc_kj"])

    def test_only_the_named_metrics_are_compared(self):
        check = dict(PVT, z_hi_p=36.0)
        self.assertEqual([name for name, *_ in compare(PVT, check, ["xc_jk"])], [])
        self.assertEqual([name for name, *_ in compare(PVT, check, ["z_hi_p", "xc_kj"])], ["z_hi_p"])


class RecordedReplayTests(unittest.TestCase):
    sim = Path(__file__).resolve().parents[1]
    pvt = sim / "tx-line-drive/corners/20261220-040132-1c2a9a2/ss_125c_3.00v"
    param = sim / "tx-param-check/corners"
    baseline = param / "20261220-034926-1c2a9a2/ss_mm_s1_125c_3.00v"
    first = param / "20261220-034932-1c2a9a2/ss_mm_s20001_125c_3.00v"
    second = param / "20261220-034939-1c2a9a2/ss_mm_s20002_125c_3.00v"
    negative = sim / "tx-mismatch/corners/20261220-035148-1c2a9a2/tt_mm_s30001_25c_3.30v"

    def argv(self, pvt, second, *options):
        return [str(pvt), str(self.baseline), str(self.baseline) + ".log", "--temp-c", "125",
                "--draws", str(self.first), str(second), "--uncentred", *options]

    def replay(self, pvt, second, *options):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(self.argv(pvt, second, *options))

    def refusal(self, pvt, second, message: str) -> None:
        """``second`` must be refused with exit code 2 and ``message`` on stderr."""
        stderr = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
            main(self.argv(pvt, second))
        self.assertEqual(error.exception.code, 2)
        self.assertIn(message, stderr.getvalue())

    def draw_copy(self, tmp: str) -> Path:
        """A copy of ``second``'s bundle under ``tmp``: returns the copied unit."""
        root = Path(tmp) / "draw"
        shutil.copytree(self.second.parent, root)
        return root / self.second.name

    @staticmethod
    def edit_deck(unit: Path, old: str, new: str, count: int = -1) -> None:
        """Replace ``old`` by ``new`` in ``unit``'s deck and record the new digest."""
        deck = unit.parent / (unit.name + ".spice")
        text = deck.read_text()
        if old not in text:
            raise AssertionError(f"{deck}: missing test input {old!r}")
        deck.write_text(text.replace(old, new, count))
        meta = json.loads((unit / "unit.json").read_text())
        meta["key"]["deck_sha256"] = meta["result"]["deck_sha256"] = hashlib.sha256(deck.read_bytes()).hexdigest()
        (unit / "unit.json").write_text(json.dumps(meta))

    def test_documented_draws_pass(self):
        self.assertEqual(self.replay(self.pvt, self.second), 0)

    def test_tx_rail_override_fixture_matches_recorded_pvt(self):
        pvt = self.sim / "tx-line-drive/corners/20261228-093439-21851b1/ss_125c_3.00v"
        disabled = self.param / "20261228-093433-21851b1/ss_mm_s1_125c_3.00v"
        with redirect_stdout(StringIO()):
            self.assertEqual(main([str(pvt), str(disabled), str(disabled) + ".log",
                                   "--temp-c", "125", "--uncentred"]), 0)

    def test_grounded_reference_and_current_outputs_pass(self):
        pvt = self.sim / "tx-line-drive/corners/20261220-055100-d56fd7d/ss_125c_3.00v"
        baseline = self.param / "20261220-055104-d56fd7d/ss_mm_s1_125c_3.00v"
        first = self.param / "20261220-055109-d56fd7d/ss_mm_s20001_125c_3.00v"
        second = self.param / "20261220-055115-d56fd7d/ss_mm_s20002_125c_3.00v"

        def check(unit):
            args = [str(pvt), str(unit), str(unit) + ".log", "--temp-c", "125",
                    "--draws", str(first), str(second), "--uncentred"]
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                return main(args)

        self.assertEqual(check(baseline), 0)
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "baseline"
            shutil.copytree(baseline.parent, root, ignore=shutil.ignore_patterns("units", "decks"))
            unit = root / baseline.name
            shutil.copyfile(unit / "dc_k.txt.gz", unit / "dc_j.txt.gz")
            with self.assertRaises(SystemExit) as error:
                check(unit)
            self.assertEqual(error.exception.code, 2)

    def test_same_corner_draw_with_a_different_termination_is_rejected(self):
        with TemporaryDirectory() as tmp:
            unit = self.draw_copy(tmp)
            self.edit_deck(unit, "rser_scale=1.0", "rser_scale=1.6")
            with self.assertRaises(SystemExit) as error:
                self.replay(self.pvt, unit)
            self.assertEqual(error.exception.code, 2)

    def test_changed_frozen_input_is_rejected(self):
        for name in ("_batch/frozen/tb_param_check.spice", DUT_NETLIST):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                unit = self.draw_copy(tmp)
                frozen = unit.parent / name
                frozen.write_bytes(frozen.read_bytes() + b"* edited\n")
                self.refusal(self.pvt, unit, "frozen DUT or stimulus differs")

    def test_substituted_dut_name_is_rejected_even_with_matching_metadata(self):
        with TemporaryDirectory() as tmp:
            unit = self.draw_copy(tmp)
            shutil.copyfile(unit.parent / DUT_NETLIST, unit.parent / "usb2_fs_rx.spice")
            self.edit_deck(unit, f'.include "{DUT_NETLIST}"', '.include "usb2_fs_rx.spice"')
            meta = json.loads((unit / "unit.json").read_text())
            meta["key"]["includes"]["usb2_fs_rx.spice"] = meta["key"]["includes"].pop(DUT_NETLIST)
            (unit / "unit.json").write_text(json.dumps(meta))
            self.refusal(self.pvt, unit, "generated deck and frozen inputs disagree")

    def test_fixture_before_the_dut_is_rejected(self):
        with TemporaryDirectory() as tmp:
            unit = self.draw_copy(tmp)
            dut, fixture = (f'.include "{name}"' for name in (DUT_NETLIST, "tb_param_check.spice"))
            self.edit_deck(unit, f"{dut}\n{fixture}", f"{fixture}\n{dut}")
            self.refusal(self.pvt, unit, "generated deck and frozen inputs disagree")

    def test_fixture_path_is_rejected_even_when_the_file_is_there(self):
        with TemporaryDirectory() as tmp:
            unit = self.draw_copy(tmp)
            frozen = unit.parent / "_batch/frozen"
            (frozen / "tb_param_check.spice").rename(frozen.parent / "tb_param_check.spice")
            self.edit_deck(unit, '.include "tb_param_check.spice"', '.include "../tb_param_check.spice"')
            manifest = json.loads((frozen / "tb.json").read_text())
            manifest["netlist"] = "../tb_param_check.spice"
            (frozen / "tb.json").write_text(json.dumps(manifest))
            self.refusal(self.pvt, unit, "generated deck and frozen inputs disagree")

    def test_substituted_waveform_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "draw"
            shutil.copytree(self.second.parent, root)
            unit = root / self.second.name
            shutil.copyfile(self.negative / "wave_main.txt.gz", unit / "wave_main.txt.gz")
            with self.assertRaises(SystemExit) as error:
                self.replay(self.pvt, unit)
            self.assertEqual(error.exception.code, 2)

    def test_plain_output_and_missing_digest_or_replaced_sweep(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "pvt"
            shutil.copytree(self.pvt.parent, root)
            unit = root / self.pvt.name
            compressed = unit / "z_hi_p.txt.gz"
            plain = unit / "z_hi_p.txt"
            plain.write_bytes(gzip.decompress(compressed.read_bytes()))
            self.assertEqual(self.replay(unit, self.second), 0)
            plain.write_bytes(plain.read_bytes() + b"\n")
            with self.assertRaises(SystemExit):
                self.replay(unit, self.second)
            plain.unlink()
            metadata = unit / "unit.json"
            record = json.loads(metadata.read_text())
            del record["output_sha256"]["z_hi_p.txt"]
            metadata.write_text(json.dumps(record))
            with self.assertRaises(SystemExit):
                self.replay(unit, self.second)

    def test_wrong_role_or_conditions_are_rejected(self):
        for pvt, second, opts in ((self.baseline, self.second, ()), (self.pvt, self.negative, ()),
                                  (self.pvt.parent / "tt_125c_3.00v", self.second, ()),
                                  (self.pvt.parent / "ss_125c_3.60v", self.second, ()),
                                  (self.pvt, self.first, ()), (self.pvt, self.second, ("--temp-c", "25")),
                                  (self.pvt, self.second, ("--resistor-section", "res_wcs"))):
            with self.subTest(pvt=pvt, second=second, opts=opts):
                with self.assertRaises(SystemExit) as error:
                    self.replay(pvt, second, *opts)
                self.assertEqual(error.exception.code, 2)


class CentredReplayTests(unittest.TestCase):
    """The re-centring block of a DR-0006 record is checked, not just removed."""

    sim = Path(__file__).resolve().parents[1]
    pvt = sim / "tx-line-drive/corners/20261225-142753-1ec245c/ss_125c_3.00v"
    disabled = sim / "tx-param-check/corners/20261225-142722-1ec245c/ss_mm_s1_125c_3.00v"

    def replay(self, unit, *options, pvt=None):
        stderr = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(stderr):
            try:
                code = main([str(pvt or self.pvt), str(unit), str(unit) + ".log", "--temp-c", "125", *options])
            except SystemExit as exit_:
                code = exit_.code
        return code, stderr.getvalue()

    def test_recorded_block_passes_and_is_not_an_as_shipped_record(self):
        self.assertEqual(self.replay(self.disabled)[0], 0)
        code, message = self.replay(self.disabled, "--uncentred")
        self.assertEqual(code, 2)
        self.assertIn("expected no re-centring commands", message)

    def test_reference_comes_from_verified_stdout_even_if_the_adjacent_log_changes(self):
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "disabled"
            shutil.copytree(self.disabled.parent, bundle)
            unit = bundle / self.disabled.name
            log = bundle / (unit.name + ".log")
            log.write_text("m_ref_rppd_ohm = 1\n")
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(main([str(self.pvt), str(unit), str(log), "--temp-c", "125"]), 0)
            self.assertIn("rppd reference: 271.3697506 ohm", stdout.getvalue())
            self.assertIn("stdout verified against the unit SHA-256", stdout.getvalue())

    def test_bad_or_missing_stdout_provenance_refuses_a_centred_reference(self):
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "disabled"
            shutil.copytree(self.disabled.parent, bundle)
            unit = bundle / self.disabled.name
            stdout = unit / "stdout.bin"
            stdout.write_bytes(stdout.read_bytes() + b"\n")
            code, message = self.replay(unit)
            self.assertEqual(code, 2)
            self.assertIn("recorded stdout is missing or has a different SHA-256", message)

            metadata = unit / "unit.json"
            record = json.loads(metadata.read_text())
            del record["result"]["stdout_sha256"]
            metadata.write_text(json.dumps(record))
            stdout.unlink()
            code, message = self.replay(unit)
            self.assertEqual(code, 2)
            self.assertIn("missing recorded stdout SHA-256", message)

    def test_altered_blocks_are_refused(self):
        deck = (self.disabled.parent / (self.disabled.name + ".spice")).read_text()
        block = [line for line in deck.splitlines(keepends=True) if line.startswith("alter n.")]
        whole = "".join(block)
        self.assertEqual(len(block), 15)
        edits = {
            "one removed": (whole, "".join(block[1:])),
            "all removed": (whole, ""),
            "one duplicated": (whole, block[0] + whole),
            "repeated later": (".endc", block[0] + ".endc"),
            "ahead of reset": ("reset\n" + whole, whole + "reset\n"),
            "reset again": (whole, whole + "reset\n"),
        }
        for name, (old, new) in edits.items():
            with self.subTest(name), TemporaryDirectory() as tmp:
                root = Path(tmp) / "disabled"
                shutil.copytree(self.disabled.parent, root)
                unit = root / self.disabled.name
                self.assertIn(old, deck)
                RecordedReplayTests.edit_deck(unit, old, new)
                self.assertEqual(self.replay(unit)[0], 2)

    def test_complete_draw_setup_after_the_measurements_is_refused(self):
        pvt = self.sim / "tx-line-drive/corners/20261228-093439-21851b1/ss_125c_3.00v"
        shipped = self.sim / "tx-param-check/corners/20261228-093433-21851b1/ss_mm_s1_125c_3.00v"
        fixture = shipped.parent / "_batch/frozen/tb_param_check.spice"
        corrections = resistor_centring_lines((shipped.parent / DUT_NETLIST).read_text(), fixture.read_text())
        self.assertEqual(len(corrections), 33)
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "shipped"
            shutil.copytree(shipped.parent, bundle)
            copy = bundle / shipped.name
            RecordedReplayTests.edit_deck(copy, "setseed 1\nreset\n", "")
            RecordedReplayTests.edit_deck(copy, ".endc", "\n".join(["setseed 1", "reset", *corrections, ".endc"]))
            code, message = self.replay(copy, pvt=pvt)
            self.assertEqual(code, 2)
            self.assertIn("before the first bench command", message)

    def test_shared_reset_cannot_make_an_invalid_comparison_pass(self):
        with TemporaryDirectory() as tmp:
            copies = []
            for index, original in enumerate((self.pvt, self.disabled)):
                bundle = Path(tmp) / str(index)
                shutil.copytree(original.parent, bundle)
                copy = bundle / original.name
                RecordedReplayTests.edit_deck(copy, "  dc ", "  reset\n  dc ", count=1)
                copies.append(copy)
            pvt, disabled = copies
            code, message = self.replay(disabled, pvt=pvt)
            self.assertEqual(code, 2)
            self.assertIn("unexpected setseed or reset", message)


class PerturbationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.a = Path(self.tmp.name) / "a"
        self.b = Path(self.tmp.name) / "b"
        self.a.mkdir()
        self.b.mkdir()
        base = [f"{0.1 * i:.3f} {1.0 + 0.1 * i:.6f} {0.1 * i:.3f} {0.0:.6f}\n" for i in range(20)]
        (self.a / "wave_main.txt").write_text("".join(base))
        (self.b / "wave_main.txt").write_text("".join(base))

    def tearDown(self):
        self.tmp.cleanup()

    def test_identical_draws_do_not_perturb(self):
        self.assertEqual(perturbation(self.a, self.b), 0.0)

    def test_shifted_draw_perturbs(self):
        lines = (self.b / "wave_main.txt").read_text().splitlines(keepends=True)
        lines[10] = lines[10].replace("2.000000", "2.010000")
        (self.b / "wave_main.txt").unlink()
        with gzip.open(self.b / "wave_main.txt.gz", "wt") as handle:
            handle.writelines(lines)
        self.assertAlmostEqual(perturbation(self.a, self.b), 0.01, places=6)

class RxParameterCheckCliTests(unittest.TestCase):
    """The ``--rx`` gate: its verdict sets the exit code and what may be
    appended to the evidence tree; nothing unreadable can pass."""

    sim = Path(__file__).resolve().parents[1]
    grid = sim / "rx-diff/corners/20261224-140820-35c1768/ss_-40c_3.60v"
    centred = sim / "rx-mismatch/corners/20261225-161742-9ef6e94/ss_mm_s1_-40c_3.60v"
    shipped = sim / "rx-mismatch/corners/20261224-142715-72c51e3/ss_mm_s1_-40c_3.60v"

    def recorded_unit(self, path: Path, *, seed=None, enabled=False, offset_mv=5.0) -> Path:
        """Pair a synthetic waveform fixture with its generated deck and archive metadata."""
        saved = unit(path / path.name, offset_mv=offset_mv)
        tb = load(self.sim / ("rx-diff" if seed is None else "rx-mismatch"))
        design = dut_path(tb)
        shutil.copyfile(design, path / design.name)
        frozen = path / "_batch/frozen"
        freeze(tb, frozen)
        point, params = POINT, {}
        if seed is not None:
            point = replace(POINT, corner=mismatch_corner(POINT.corner))
            params = {"mc_seed": seed, "mm_en": int(enabled)}
        deck = compose_deck(tb, PDK, point, seed=seed, point_params=params).encode()
        deck_file = path / (saved.name + ".spice")
        deck_file.write_bytes(deck)
        record = {
            "key": {"engine": "ngspice", "engine_version": "47", "deck": deck_file.name,
                    "deck_sha256": hashlib.sha256(deck).hexdigest(),
                    "includes": {design.name: hashlib.sha256(design.read_bytes()).hexdigest(),
                                 tb.netlist.name: tb.netlist_sha256},
                    "outputs": RX_DIFF_OUTPUTS},
            "result": {"id": saved.name, "status": "pass"},
            "output_sha256": {name: hashlib.sha256((saved / name).read_bytes()).hexdigest()
                              for name in RX_DIFF_OUTPUTS},
        }
        (saved / "unit.json").write_text(json.dumps(record))
        return saved

    def run_check(self, root: Path, pvt, check, draws=(), out=True, options=()):
        target = root / "records" / "check.parameter-check.txt"
        argv = ["--rx", str(pvt), str(check), "-", *options]
        if draws:
            argv += ["--draws", *(str(unit_dir) for unit_dir in draws)]
        if out:
            argv += ["--out", str(target)]
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = main(argv)
        return code, stdout.getvalue(), target

    def test_clean_pass_exits_zero_and_writes_the_pass_verdict(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt, check = self.recorded_unit(root / "pvt"), self.recorded_unit(root / "check", seed=1)
            first = self.recorded_unit(root / "first", seed=2, enabled=True)
            second = self.recorded_unit(root / "second", seed=3, enabled=True, offset_mv=8.0)
            code, report, target = self.run_check(root, pvt, check, (first, second))
            self.assertEqual(code, 0, report)
            self.assertTrue(report.endswith("PARAMETER CHECK: PASS\n"), report)
            self.assertIn("Enabled draws: largest trip-point gap", report)
            self.assertEqual(target.read_text(), report)
            for name in RX_CHECK_METRICS:
                self.assertIn(f"{name:18s}", report)

    def assert_fails_without_writing(self, root, pvt, check, draws=()):
        code, report, target = self.run_check(root, pvt, check, draws)
        self.assertEqual(code, 1, report)
        self.assertTrue(report.endswith("PARAMETER CHECK: FAIL\n"), report)
        self.assertTrue(any(line.startswith("FAIL") for line in report.splitlines()), report)
        self.assertFalse(target.exists(), "a failing check must not enter the evidence tree")
        return report

    def test_disagreement_fails_and_keeps_the_table(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt = self.recorded_unit(root / "pvt")
            check = self.recorded_unit(root / "check", seed=1, offset_mv=220.0)
            report = self.assert_fails_without_writing(root, pvt, check)
            self.assertIn("trip_hi_mv_max: PVT 5.5 vs", report)
            self.assertIn("metric", report.splitlines()[0])

    def test_missing_or_truncated_unit_fails_with_its_diagnostic(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt = self.recorded_unit(root / "pvt")
            for broken in (root / "absent", pvt):
                with self.subTest(unit=broken.name):
                    if broken == pvt:
                        (pvt / "rx_up.txt").unlink()
                    report = self.assert_fails_without_writing(root, pvt, broken, ())
                    self.assertIn("cannot judge the units", report)
                    self.assertTrue(report.endswith("PARAMETER CHECK: FAIL\n"))

    def test_unit_without_every_metric_fails(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt, check = self.recorded_unit(root / "pvt"), self.recorded_unit(root / "check", seed=1)
            lines = [line for line in (check / "stdout.bin").read_text().splitlines()
                     if not line.startswith("m_i33_act ")]
            (check / "stdout.bin").write_text("\n".join(lines) + "\n")
            report = self.assert_fails_without_writing(root, pvt, check)
            self.assertIn("FAIL: i33_act:", report)

    def test_population_spread_can_show_the_perturbation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt, check = self.recorded_unit(root / "pvt"), self.recorded_unit(root / "check", seed=1)
            spread = root / "population"
            spread.mkdir()
            (spread / "metrics.csv").write_text(
                "corner_id,status,verdict,trip_hi_mv_max,trip_lo_mv_max\n"
                "ss_s1_27c,ok,pass,-5.0,5.0\nss_s2_27c,ok,pass,3.0,9.0\nss_s3_27c,failed,error,,\n")
            code, report, target = self.run_check(root, pvt, check)
            self.assertEqual(code, 0, report)
            self.assertNotIn("spread", report)
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(["--rx", str(pvt), str(check), "-", "--population", str(spread)]), 0)
            self.assertIn("trip-point spread: trip_hi_mv_max 8 mV, trip_lo_mv_max 4 mV", stdout.getvalue())
            (spread / "metrics.csv").write_text("corner_id,status,verdict,trip_hi_mv_max,trip_lo_mv_max\n"
                                                "ss_s1_27c,ok,pass,5.0,5.0\nss_s2_27c,ok,pass,5.0,5.0\n")
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(["--rx", str(pvt), str(check), "-", "--population", str(spread)]), 1)
            self.assertIn("FAIL: population_spread", stdout.getvalue())

    def test_population_across_pvt_points_cannot_show_the_perturbation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt, check = self.recorded_unit(root / "pvt"), self.recorded_unit(root / "check", seed=1)
            mixed = root / "population"
            mixed.mkdir()
            for second, reason in (("ss_s2_125c", "several PVT points"), ("ss_27c", "not a seeded unit")):
                with self.subTest(second=second):
                    (mixed / "metrics.csv").write_text(
                        "corner_id,status,verdict,trip_hi_mv_max,trip_lo_mv_max\n"
                        f"ss_s1_27c,ok,pass,-5.0,5.0\n{second},ok,pass,3.0,9.0\n")
                    stdout = StringIO()
                    with redirect_stdout(stdout):
                        self.assertEqual(main(["--rx", str(pvt), str(check), "-", "--population", str(mixed)]), 1)
                    self.assertIn(reason, stdout.getvalue())

    def test_committed_layout_compares_every_metric(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt, check = self.recorded_unit(root / "pvt"), self.recorded_unit(root / "check", seed=1)
            expected = rx_metrics(check)
            for unit_dir in (pvt, check):
                (unit_dir / "stdout.bin").rename(unit_dir.parent / (unit_dir.name + ".log"))
            self.assertEqual(sorted(expected), sorted(RX_CHECK_METRICS))
            self.assertEqual(rx_metrics(check), expected)
            code, report, _ = self.run_check(root, pvt, check)
            self.assertEqual(code, 0, report)
            (check.parent / "check.log").unlink()
            report = self.assert_fails_without_writing(root / "gone", pvt, check)
            self.assertIn("no stdout.bin or check.log", report)

    def test_identical_draws_fail_the_perturbation_check(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt, check = self.recorded_unit(root / "pvt"), self.recorded_unit(root / "check", seed=1)
            same_a = self.recorded_unit(root / "a", seed=2, enabled=True)
            same_b = self.recorded_unit(root / "b", seed=3, enabled=True)
            report = self.assert_fails_without_writing(root, pvt, check, (same_a, same_b))
            self.assertIn("FAIL: seed_perturbation", report)

    def test_real_archives_require_matching_roles_and_resistor_setup(self):
        cases = (
            (self.centred, (), 0, "re-centred (DR-0006)"),
            (self.shipped, ("--uncentred",), 0, "as shipped (recorded before DR-0006)"),
            (self.shipped, (), 1, "expected the 6 re-centring commands"),
            (self.centred, ("--uncentred",), 1, "expected no re-centring commands"),
            (self.grid, (), 1, "baseline requires rx-mismatch"),
        )
        with TemporaryDirectory() as tmp:
            for check, options, expected, diagnostic in cases:
                with self.subTest(check=check, options=options):
                    code, report, _ = self.run_check(Path(tmp), self.grid, check, out=False, options=options)
                    self.assertEqual(code, expected, report)
                    self.assertIn(diagnostic, report)

    def test_rx_checks_the_archived_dut_fixture_sections_seed_and_switch(self):
        edits = (
            ('.include "usb2_fs_rx.spice"', '.include "usb2_fs_tx.spice"', "generated deck and frozen inputs"),
            ('.include "tb_rx_diff.spice"', '.include "other.spice"', "generated deck and frozen inputs"),
            ("mos_tt_mismatch", "mos_ss_mismatch", "model sections differ"),
            ("setseed 1", "setseed 2", "invalid seed or mm_en"),
            ("mm_en=0", "mm_en=1", "invalid seed or mm_en"),
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pvt = self.recorded_unit(root / "pvt")
            for index, (old, new, diagnostic) in enumerate(edits):
                with self.subTest(old=old):
                    check = self.recorded_unit(root / f"check-{index}", seed=1)
                    RecordedReplayTests.edit_deck(check, old, new)
                    report = self.assert_fails_without_writing(root, pvt, check)
                    self.assertIn(diagnostic, report)


if __name__ == "__main__":
    unittest.main()

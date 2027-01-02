"""Hermetic tests of the RX-DIFF sensitivity extractor and its gate."""
from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import PvtPoint
from harness.runner import parse_measurements
from harness.corners import CORNERS
from harness.report import analyze_results
from sg13g2 import campaign
from sg13g2.benches import evaluate, extract_rx_diff
from sg13g2.extract import MeasurementError
from sg13g2.rx import (
    COMMON_MODES_V, INTERNAL_DEVICES, PAD_DEVICES, RX_DELAY_METRICS, STRESS_STATES, SUSPEND_CASES, sensitivity,
)
from sg13g2.corners import register_corners

VDD = 1.2
DV = [(-250 + k) / 1000.0 for k in range(501)]
#: The captured checks of the RX-DIFF bench.
CHECKS = campaign.load(campaign.SIM_DIR / "rx-diff").checks


def wrdata(path: Path, x, *columns) -> None:
    lines = []
    for row in range(len(x)):
        parts = []
        for column in columns:
            parts += [f"{x[row]:.6e}", f"{column[row]:.6e}"]
        lines.append(" ".join(parts))
    path.write_text("\n".join(lines) + "\n")


def receiver(dv: float, offset_mv: float, stuck: bool = False) -> float:
    """Ideal 1.2 V comparator with ``offset_mv`` input-referred offset."""
    if stuck:
        return VDD
    return VDD if dv * 1000.0 > offset_mv else 0.0


def unit(unit_dir: Path, offset_mv: float = 5.0, *, stuck: bool = False, stdout: str | None = None) -> Path:
    """One synthetic rx-diff unit: every file the extractor reads."""
    unit_dir.mkdir(parents=True)
    for name, sweep in (("rx_up.txt", DV), ("rx_dn.txt", DV[::-1])):
        x, rx, cm, vdd = [], [], [], []
        for common in COMMON_MODES_V:
            for dv in sweep:
                x.append(dv)
                rx.append(receiver(dv, offset_mv, stuck))
                cm.append(common)
                vdd.append(VDD)
        wrdata(unit_dir / name, x, rx, cm, vdd)
    volts = [k / 10.0 for k in range(37)]
    zero = [0.0] * 37
    for name in ("pads_act.txt", "pads_sus.txt"):
        wrdata(unit_dir / name, volts, volts, zero, zero, [-1e-4] * 37, zero)
    time = [k * 1e-9 for k in range(1001)]
    wrdata(unit_dir / "seq.txt", time, [0.0] * 1001, [0.0] * 1001, [0.0] * 1001, [0.0] * 1001,
           [-1e-4] * 1001, [0.0] * 1001)
    # Four +-200 mV steps 200 ns apart, each a 1 ns ramp through zero at
    # t_s; the output takes the level the receiver gives the stepped input
    # 2 ns (four samples) after the crossing.
    t_ns, rx, dp, dm, vdd = [], [], [], [], []
    for step in range(4):
        before, after = 0.2 * (1 if step % 2 == 0 else -1), 0.2 * (1 if step % 2 == 1 else -1)
        if step == 0:
            before = 0.0
        for k in range(-4, 396):
            level = before if k < 0 else (0.5 * (before + after) if k == 0 else after)
            t_ns.append(1000.0 + step * 200.0 + k * 0.5)
            rx.append(receiver(after if k >= 4 else before, offset_mv, stuck))
            dp.append(1.65 + level / 2)
            dm.append(1.65 - level / 2)
            vdd.append(VDD)
    wrdata(unit_dir / "rx_tran.txt", [t / 1e9 for t in t_ns], rx, dp, dm, vdd)
    lines = []
    for name in ("ep_08_dp_hi", "ep_25_dp_hi"):
        lines.append(f"m_{name} = 1.0")
    for name in ("ep_08_dm_hi", "ep_25_dm_hi"):
        lines.append(f"m_{name} = 0.0")
    for case in SUSPEND_CASES:
        lines += [f"m_i33_susp_{case} = 1e-12", f"m_ivdd_susp_{case} = 1e-13", f"m_rx_susp_{case} = 0.0"]
    lines += ["m_i33_act = 1e-4", "m_ivdd_act = 1e-5", "m_i33_act_lo = 1e-4", "m_ivdd_act_lo = 1e-5",
              "m_itn_act = 2.6e-5", "m_itp_act = 1.4e-5", "m_ixs_act = 7e-6",
              "m_itn_susp = 1e-13", "m_itp_susp = 1e-19", "m_ixs_susp = 1e-13"]
    for state in STRESS_STATES:
        for device in PAD_DEVICES:
            lines.append(f"m_st_{state}_{device} = 3.3")
        for device in INTERNAL_DEVICES:
            lines.append(f"m_st_{state}_{device} = 3.3")
    for device in PAD_DEVICES + INTERNAL_DEVICES:
        lines.append(f"m_st_q_{device} = 3.6")
    for state in STRESS_STATES:
        for device in ("nnd", "nndp", "npd", "npdp"):
            lines += [f"m_td_{state}_{device}_vds = 1.0", f"m_td_{state}_{device}_vgs = 1.0",
                      f"m_td_{state}_{device}_vgd = 1.0"]
    lines += ["m_seq_ip_max = 0", "m_seq_im_max = 0"]
    (unit_dir / "stdout.bin").write_text(stdout if stdout is not None else "\n".join(lines) + "\n")
    return unit_dir


class SensitivityTests(unittest.TestCase):
    def metrics(self, **kwargs) -> dict:
        # The campaign merges the values ngspice prints with the files the
        # extractor reads; the hermetic unit does the same from its stdout.
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit", **kwargs)
            metrics = extract_rx_diff(unit_dir)
            metrics.update(parse_measurements((unit_dir / "stdout.bin").read_text()))
            return metrics

    def test_good_trace_passes_every_limit(self):
        metrics = self.metrics(offset_mv=5.0)
        # The ideal trace steps between the 5 and 6 mV samples; the
        # interpolated crossing is reported at the middle of that 1 mV step.
        # A +5 mV offset costs 5.5 mV of effort for the high decision and
        # none for the low one, which is already made at dv = 0.
        self.assertAlmostEqual(metrics["trip_hi_mv_max"], 5.5, places=6)
        self.assertAlmostEqual(metrics["trip_hi_mv_min"], 5.5, places=6)
        self.assertAlmostEqual(metrics["trip_lo_mv_max"], -5.5, places=6)
        self.assertAlmostEqual(metrics["trip_lo_mv_maxabs"], 5.5, places=6)
        self.assertLessEqual(metrics["trip_hi_mv_max"] - 5.0, 1.0)
        self.assertLess(metrics["hyst_mv_max"], 1.0)
        self.assertEqual((metrics["v_hi_frac_min"], metrics["v_lo_frac_max"]), (1.0, 0.0))
        self.assertEqual(evaluate(CHECKS, metrics), [])

    def test_interpolated_trip_points_and_hysteresis_in_millivolts(self):
        # Both sweeps cross 0.6 V between the 0 and 1 mV samples. The
        # crossings are 0.5 µV apart, even though they share a sweep step.
        n = len(COMMON_MODES_V)
        dv = [-0.2, 0.0, 0.001, 0.2] * n
        up = [0.0, 0.1, 0.9, VDD] * n
        down = [VDD, 0.9004, 0.1004, 0.0] * n
        vcm = [common for common in COMMON_MODES_V for _ in range(4)]
        metrics = sensitivity(dv, up, vcm, [VDD] * len(dv), dv[::-1], down)
        self.assertAlmostEqual(metrics["trip_hi_mv_max"], 0.625)
        self.assertAlmostEqual(metrics["trip_lo_mv_max"], -0.6245)
        self.assertAlmostEqual(metrics["hyst_mv_max"], 0.0005)

    def test_out_of_limit_offset_fails_trip_point_and_valid_high(self):
        metrics = self.metrics(offset_mv=220.0)
        failures = {f["measurement"]: f for f in evaluate(CHECKS, metrics)}
        self.assertIn("trip_hi_mv_max", failures)
        self.assertGreater(failures["trip_hi_mv_max"]["value"], CHECKS["trip_hi_mv_max"]["max"])
        # The low decision costs nothing here: the offset shows on one side only.
        self.assertNotIn("trip_lo_mv_max", failures)
        self.assertIn("v_hi_frac_min", failures)
        self.assertLess(failures["v_hi_frac_min"]["value"], 0.7)
        # The same offset holds rx_diff low through the +-200 mV delay steps
        # (the fleet's negative control, 20261224-174235-1e53a21): no delay
        # exists to derive, and the level the steps leave is what is graded.
        self.assertNotIn("tpd_rise_ns", metrics)
        self.assertNotIn("tpd_fall_ns", metrics)
        self.assertEqual(metrics["tpd_unanswered"], 2.0)  # both rising steps

    def collect(self, tmp: Path, *, mutate=None, checks=None, **kwargs) -> tuple:
        """``campaign.collect`` on one synthetic unit, with its analysis.

        ``mutate`` edits the unit's files before collection.
        """
        register_corners()
        tb = campaign.load(campaign.SIM_DIR / "rx-diff")
        tb.checks.update(checks or {})
        point = PvtPoint(CORNERS["tt"], 25.0, 3.3)
        outdir = tmp / "units"
        outdir.mkdir()
        (tmp / "decks").mkdir()
        (tmp / "decks" / (point.corner_id + ".spice")).touch()
        unit_dir = unit(outdir / point.corner_id, **kwargs)
        if mutate:
            mutate(unit_dir)
        result, = campaign.collect(tb, [point], [{"id": point.corner_id, "status": "pass"}], outdir, None)
        return tb, result, analyze_results(tb, [point], [result])

    def test_an_unanswered_delay_is_required_only_when_graded(self):
        for spec, status in (({"description": "when answered"}, "ok"), ({"max": 50.0}, "failed")):
            with self.subTest(spec=spec), TemporaryDirectory() as tmp:
                _, result, _ = self.collect(Path(tmp), offset_mv=220.0, checks={"tpd_rise_ns": spec})
                self.assertEqual(result.status, status, result.message)
                self.assertEqual("tpd_rise_ns" in result.missing, status == "failed")

    def test_unanswered_delay_steps_are_graded_not_left_incomplete(self):
        # The fleet's negative control (20261224-174235-1e53a21): the offset
        # is graded on the limits it violates, not reported as incomplete.
        with TemporaryDirectory() as tmp, TemporaryDirectory() as out:
            tb, result, analysis = self.collect(Path(tmp), offset_mv=220.0)
            self.assertEqual(result.status, "ok", result.message)
            self.assertEqual(result.message, "no delay derived for tpd_fall_ns, tpd_rise_ns")
            self.assertNotIn("tpd_rise_ns", result.measurements)
            failed = {f["measurement"] for f in analysis["failures"]}
            self.assertTrue({"trip_hi_mv_max", "v_hi_frac_min"} <= failed, failed)
            self.assertEqual(analysis["n_ok"], 1)
            # The point grader, on the captured checks alone, agrees: the
            # absent delays are no check of the bench, so the point is graded
            # on the limits it violates, not left incomplete.
            point_failures = evaluate(tb.checks, result.measurements)
            self.assertTrue({"trip_hi_mv_max", "v_hi_frac_min"} <= {f["measurement"] for f in point_failures})
            self.assertFalse({f["measurement"] for f in point_failures} & set(RX_DELAY_METRICS), point_failures)
            with campaign.export_metrics(Path(out), tb, [result]).open(newline="") as handle:
                row, = csv.DictReader(handle)
            self.assertEqual((row["status"], row["verdict"]), ("ok", "fail"))
            self.assertEqual((row["tpd_rise_ns"], row["tpd_fall_ns"]), ("", ""))

    def test_absent_delay_trace_is_still_incomplete(self):
        def drop(unit_dir: Path):
            (unit_dir / "rx_tran.txt").unlink()

        with TemporaryDirectory() as tmp:
            _, result, _ = self.collect(Path(tmp), mutate=drop)
            self.assertEqual(result.status, "failed")
            self.assertIn("extraction:", result.message)

    def test_output_stuck_through_the_delay_steps_fails_the_valid_level(self):
        # The sweep alone passes: the steps are what find a receiver that
        # never brings rx_diff to the level the row requires, either way.
        for level, limit in (("0.000000e+00", "v_hi_frac_min"), (f"{VDD:.6e}", "v_lo_frac_max")):
            def hold(unit_dir: Path, level=level):
                rows = (unit_dir / "rx_tran.txt").read_text().splitlines()
                (unit_dir / "rx_tran.txt").write_text("\n".join(
                    f"{row.split()[0]} {level} " + " ".join(row.split()[2:]) for row in rows) + "\n")

            with self.subTest(rx_diff=level), TemporaryDirectory() as tmp:
                _, result, analysis = self.collect(Path(tmp), mutate=hold)
                self.assertEqual(result.status, "ok", result.message)
                self.assertIn(limit, {f["measurement"] for f in analysis["failures"]})

    def test_missing_transition_fails_the_point(self):
        with self.assertRaisesRegex(MeasurementError, "missing transition"):
            self.metrics(stuck=True)
        register_corners()
        tb = campaign.load(campaign.SIM_DIR / "rx-diff")
        point = PvtPoint(CORNERS["tt"], 25.0, 3.3)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            outdir = root / "units"
            outdir.mkdir()
            unit(outdir / point.corner_id, stuck=True)
            (root / "decks").mkdir()
            (root / "decks" / (point.corner_id + ".spice")).touch()
            result, = campaign.collect(tb, [point], [{"id": point.corner_id, "status": "pass"}], outdir, None)
            self.assertEqual(result.status, "failed")
            self.assertIn("missing transition", result.message)

    def test_multiple_transitions_are_an_error(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            lines = (unit_dir / "rx_up.txt").read_text().splitlines()
            for index, line in enumerate(lines):
                if line.startswith("1.000000e-01 "):
                    lines[index] = line.replace("1.200000e+00", "0.000000e+00", 1)
            (unit_dir / "rx_up.txt").write_text("\n".join(lines) + "\n")
            with self.assertRaisesRegex(MeasurementError, "transitions in one common-mode block"):
                extract_rx_diff(unit_dir)

    def test_incomplete_common_mode_coverage_is_an_error(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            lines = (unit_dir / "rx_up.txt").read_text().splitlines()
            for name in ("rx_up.txt", "rx_dn.txt"):
                rows = [line for line in (unit_dir / name).read_text().splitlines()
                        if float(line.split()[3]) != COMMON_MODES_V[0]]
                (unit_dir / name).write_text("\n".join(rows) + "\n")
            with self.assertRaisesRegex(MeasurementError, "expected 0.8 to 2.5 V"):
                extract_rx_diff(unit_dir)


class SummaryTests(unittest.TestCase):
    def test_suspend_bias_and_stress_summaries(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit", stdout=(
                "m_i33_susp_j = 2e-6\nm_ivdd_susp_j = 1e-6\nm_rx_susp_j = 0.1\n"
                "m_i33_susp_k = 1e-6\nm_ivdd_susp_k = 1e-9\nm_rx_susp_k = 0.0\n"
                "m_itn_act = 2e-5\nm_itp_act = 1e-5\nm_ixs_act = 5e-6\n"
                "m_itn_susp = 1e-13\nm_itp_susp = 1e-19\nm_ixs_susp = 1e-13\n"
                + "".join(f"m_st_{state}_{device} = {value}\n" for state in STRESS_STATES
                          for value, devices in ((3.0, PAD_DEVICES), (3.6, INTERNAL_DEVICES))
                          for device in devices)
            ))
            metrics = extract_rx_diff(unit_dir)
            self.assertEqual(metrics["i_susp_sum"], 3e-6)
            self.assertEqual(metrics["i_susp_share"], 3e-6 / 50e-6)
            self.assertEqual(metrics["rx_susp_max_frac"], 0.1)
            self.assertAlmostEqual(metrics["bias_cut_ratio"], 2e-13 / 3.5e-5)
            self.assertEqual(metrics["st_pad_max_v"], 3.0)
            self.assertEqual(metrics["st_int_max_v"], 3.6)
            self.assertNotIn("st_seq_max_v", metrics)

    def test_incomplete_stress_coverage_leaves_the_summary_missing(self):
        # One pad-coupled device absent: the graded stress is missing, not the
        # maximum of the devices that happened to print.
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            lines = [line for line in (unit_dir / "stdout.bin").read_text().splitlines()
                     if line != "m_st_u_npd = 3.3"]
            (unit_dir / "stdout.bin").write_text("\n".join(lines) + "\n")
            metrics = extract_rx_diff(unit_dir)
            self.assertNotIn("st_pad_max_v", metrics)
            self.assertIn("st_pad_max_v", {f["measurement"] for f in evaluate(CHECKS, metrics)})


class DelayTests(unittest.TestCase):
    def test_step_without_a_midpoint_sample_is_an_error(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            rows = [line for line in (unit_dir / "rx_tran.txt").read_text().splitlines()
                    if abs(float(line.split()[3]) - 1.65) > 1e-9]  # drop the D+ = 1.65 V midpoint samples
            (unit_dir / "rx_tran.txt").write_text("\n".join(rows) + "\n")
            with self.assertRaisesRegex(MeasurementError, "no sample past its midpoint"):
                extract_rx_diff(unit_dir)

    def test_delay_is_measured_from_the_input_zero_crossing(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            metrics = extract_rx_diff(unit_dir)
            # A step output is interpolated to the middle of the 0.5 ns
            # sample interval in which it switches: 1.5 ns + 0.25 ns.
            self.assertAlmostEqual(metrics["tpd_rise_ns"], 1.75, places=6)
            self.assertAlmostEqual(metrics["tpd_fall_ns"], 1.75, places=6)
            self.assertEqual(metrics["tpd_unanswered"], 0.0)


if __name__ == "__main__":
    unittest.main()

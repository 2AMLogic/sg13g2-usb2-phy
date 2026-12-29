"""Hermetic tests for the TX waveform extractor and the bench gates.

Synthetic traces only -- no simulator, no PDK, no files: the extractor must
accept a valid trace, reject a crossover outside the 1.3-2.0 V window on
either side, reject a non-monotonic edge and report a missing edge as a
missing metric rather than a value.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sg13g2 import benches
from sg13g2.deck import load
from sg13g2.tx_stress import devices_in, incomplete_dc_devices, peak
from sg13g2.extract import (
    MeasurementError,
    crossover,
    edge,
    incremental_impedance_ohms,
    iv_envelope_excess,
    value_at,
    worst_pad_impedance,
    level,
    slope_ohms,
)

T_STEP = 0.25
T = [i * T_STEP for i in range(int(1200 / T_STEP) + 1)]
VDD = 3.3
EDGE_NS = 8.0
DELAY_NS = 5.0
SIM_DIR = Path(__file__).resolve().parents[1]
#: The captured checks of the shipped benches these gates exercise.
LINE_DRIVE = load(SIM_DIR / "tx-line-drive").checks
TX_OFF = load(SIM_DIR / "tx-off").checks


def cubic_edge(t, start, v0, v1, width=EDGE_NS, delay=DELAY_NS):
    """A cubic S-curve from ``v0`` to ``v1`` beginning at ``start + delay``."""
    x = (t - start - delay) / width
    x = min(max(x, 0.0), 1.0)
    return v0 + (v1 - v0) * (3 * x * x - 2 * x ** 3)


def line(states, start_voltage, rise_scale=1.0, fall_scale=1.0):
    """Voltage versus time for a list of (time ns, target voltage) states."""
    values = []
    current = start_voltage
    spans = []
    for index, (start, target) in enumerate(states):
        end = states[index + 1][0] if index + 1 < len(states) else 1200.0
        spans.append((start, current, target, end))
        current = target
    for t in T:
        value = start_voltage
        for start, v0, v1, end in spans:
            if t >= start:
                width = EDGE_NS * (rise_scale if v1 > v0 else fall_scale)
                value = cubic_edge(t, start, v0, v1, width)
        values.append(value)
    return values


STATES_P = [(150.0, 0.0), (300.0, VDD), (450.0, 0.0), (560.0, VDD), (670.0, 0.0), (1000.0, VDD)]
STATES_M = [(150.0, VDD), (300.0, 0.0), (670.0, VDD), (783.0, 0.0), (900.0, VDD), (1000.0, 0.0)]


class EdgeTests(unittest.TestCase):
    def test_valid_trace_measures_every_edge(self):
        vp = line(STATES_P, VDD)
        vm = line(STATES_M, 0.0)
        for name, trace, t_edge in (
            ("t_p_jk", vp, 150.0), ("t_p_kj", vp, 300.0), ("t_m_jk", vm, 150.0), ("t_m_kse0", vm, 783.0),
        ):
            item = edge(T, trace, t_edge)
            self.assertTrue(4.0 <= item.duration_ns <= 20.0, (name, item.duration_ns))
            self.assertEqual(item.max_reversal, 0.0)

    def test_non_monotonic_edge_reports_reversal(self):
        trace = line(STATES_P, VDD)
        glitch_at = int((150.0 + DELAY_NS + 4.0) / T_STEP)
        for offset in range(6):
            trace[glitch_at + offset] += 0.6 * (1 - offset / 6.0)
        item = edge(T, trace, 150.0)
        swing = abs(item.v_after - item.v_before)
        self.assertGreater(item.max_reversal / swing, 0.02)

    def test_gradual_reversal_is_independent_of_sampling_and_polarity(self):
        times = [0, 50, 55, 60, 68, 120]
        volts = [0, 0, 2.0, 1.6, 3.3, 3.3]
        for step in (0.1, 0.25, 0.5):
            t = [i * step for i in range(round(120 / step) + 1)]
            v = [value_at(times, volts, time) for time in t]
            for trace in (v, [3.3 - sample for sample in v]):
                item = edge(t, trace, 50)
                self.assertAlmostEqual(item.max_reversal, 0.4)
                self.assertGreater(item.max_reversal / 3.3, 0.02)

    def test_missing_edge_is_an_error(self):
        flat = [VDD] * len(T)
        with self.assertRaises(MeasurementError):
            edge(T, flat, 150.0)


class CrossoverTests(unittest.TestCase):
    def test_valid_trace_crossover_is_mid_scale(self):
        vp = line(STATES_P, VDD)
        vm = line(STATES_M, 0.0)
        value = crossover(T, vp, vm, 150.0)
        self.assertAlmostEqual(value, VDD / 2, delta=0.1)

    def test_crossover_below_window_fails_the_gate(self):
        slow_p = line(STATES_M, 0.0, rise_scale=1.8)
        vp = line(STATES_P, VDD)
        value = crossover(T, vp, slow_p, 150.0)
        self.assertLess(value, 1.3)
        self.assertTrue(limit_failures({"xc_jk": value}))
        self.assertEqual(limit_failures({"xc_jk": 1.3}), [])

    def test_crossover_above_window_fails_the_gate(self):
        slow_n = line(STATES_P, VDD, fall_scale=1.8)
        vm = line(STATES_M, 0.0)
        value = crossover(T, slow_n, vm, 150.0)
        self.assertGreater(value, 2.0)
        failures = limit_failures({"xc_jk": value})
        self.assertEqual([f["kind"] for f in failures], ["max"])
        self.assertEqual(limit_failures({"xc_jk": 2.0}), [])

    def test_lines_that_never_cross_are_an_error(self):
        with self.assertRaises(MeasurementError):
            crossover(T, line(STATES_P, VDD), [0.0] * len(T), 150.0)


def limit_failures(metrics):
    """Limit failures only, ignoring the metrics a partial dict omits."""
    return [f for f in benches.evaluate(LINE_DRIVE, metrics) if f["kind"] != "missing"]


class GateTests(unittest.TestCase):
    def test_missing_metric_fails(self):
        failures = benches.evaluate(LINE_DRIVE, {})
        self.assertIn({"measurement": "xc_jk", "kind": "missing", "limit": {"min": 1.3, "max": 2.0}, "value": None},
                      failures)
        graded = {name for name, spec in LINE_DRIVE.items() if "min" in spec or "max" in spec}
        self.assertEqual({failure["measurement"] for failure in failures}, graded)

    def test_only_captured_limits_grade(self):
        self.assertEqual(benches.evaluate({"voh_p": {"min": 2.8, "max": 3.6, "description": "TX-DC"}}, {"voh_p": 2.7}),
                         [{"measurement": "voh_p", "kind": "min", "limit": 2.8, "value": 2.7}])
        self.assertEqual(benches.evaluate({"voh_p": {"description": "recorded only"}}, {}), [], "prose is no limit")
        self.assertEqual(benches.evaluate({}, {"voh_p": 2.7}), [])
        self.assertGreater(TX_OFF["rin_p"]["min"], 300_000.0, "TX-OFF is strictly above 300 kOhm")

    def test_complete_valid_metrics_pass(self):
        vp = line(STATES_P, VDD)
        vm = line(STATES_M, 0.0)
        metrics = benches.edge_metrics(T, vp, vm)
        for name in ("voh_p", "voh_m", "voh_p_note", "voh_m_note"):
            metrics[name] = level(T, vp, 130.0) if name.endswith("_p") or name.endswith("_p_note") else level(T, vm, 280.0)
        for name in ("vol_p", "vol_m", "vol_p_note", "vol_m_note"):
            metrics[name] = level(T, vp, 280.0) if "_p" in name else level(T, vm, 130.0)
        for name in ("z_hi_p", "z_hi_m", "z_lo_p", "z_lo_m"):
            metrics[name] = 34.0
            metrics[name.replace("z_", "iv_") + "_excess"] = -0.1
        self.assertEqual(benches.evaluate(LINE_DRIVE, metrics), [])

    def test_other_pad_high_during_either_se0_fails(self):
        for start, stop, stuck_pad in ((450, 560, "m"), (783, 900, "p")):
            with self.subTest(start=start):
                vp, vm = line(STATES_P, VDD), line(STATES_M, 0.0)
                stuck = vm if stuck_pad == "m" else vp
                for i, t in enumerate(T):
                    if start <= t < stop:
                        stuck[i] = VDD
                metrics = benches.edge_metrics(T, vp, vm)
                self.assertIn("state_low_max", [f["measurement"] for f in limit_failures(metrics)])

    def test_high_plateau_and_direction_are_checked(self):
        vp, vm = line(STATES_P, VDD), line(STATES_M, 0.0)
        weak_high = [min(v, 2.5) for v in vp]
        metrics = benches.edge_metrics(T, weak_high, vm)
        self.assertIn("state_high_min", [f["measurement"] for f in limit_failures(metrics)])
        with self.assertRaisesRegex(MeasurementError, "t_p_jk"):
            benches.edge_metrics(T, vm, vp)

    def test_slow_second_j_to_k_fails_duration_and_matching_on_both_pads(self):
        vp = line(STATES_P, VDD)
        vm = line(STATES_M, 0.0)
        for index, time in enumerate(T):
            if 670.0 <= time < 783.0:
                vm[index] = VDD * min((time - 670.0) / 40.0, 1.0)
                vp[index] = VDD - vm[index]
        metrics = benches.edge_metrics(T, vp, vm)
        self.assertAlmostEqual(metrics["xc_jk2"], VDD / 2)
        failures = limit_failures(metrics)
        self.assertEqual({f["measurement"] for f in failures},
                         {"t_p_jk2", "t_m_jk2", "rf_ratio_p_min", "rf_ratio_m_max"})

    def test_50_mv_backward_step_fails_monotonicity(self):
        vp = line(STATES_P, VDD)
        vm = line(STATES_M, 0.0)
        glitch_at = round(569.0 / T_STEP)
        vp[glitch_at] = vp[glitch_at - 1] - 0.05
        metrics = benches.edge_metrics(T, vp, vm)
        self.assertAlmostEqual(metrics["reversal_frac_max"] * VDD, 0.05)
        self.assertEqual([f["measurement"] for f in limit_failures(metrics)], ["reversal_frac_max"])

    def test_series_termination_offset_fails_tx_z(self):
        self.assertEqual(
            limit_failures({"z_hi_p": 34.0 * 1.4}),
            [{"measurement": "z_hi_p", "kind": "max", "limit": 44.0, "value": 34.0 * 1.4}],
        )

    def test_rise_fall_mismatch_fails(self):
        failures = limit_failures({"rf_ratio_p_min": 0.85, "rf_ratio_p_max": 0.86})
        self.assertEqual([f["measurement"] for f in failures], ["rf_ratio_p_min"])


class PadSweepTests(unittest.TestCase):
    def test_sequencing_peak_current_is_signed_into_each_pad(self):
        with TemporaryDirectory() as tmp:
            unit = Path(tmp)
            sweep = "\n".join(f"{i / 10} {-i * 1e-9} {i / 10} 0 {i / 10} 0" for i in range(37))
            for pad in ("p", "m"):
                (unit / f"off_{pad}.txt").write_text(sweep)
            def wrdata(name, rows):
                (unit / name).write_text("".join(
                    "".join(f"{x:g} {y:g} " for x, y in zip([t] * len(ys), ys)) + "\n" for t, ys in rows))

            # The trace runs past 1 us into the recovery phase; the sequencing
            # extrema must still come from the first 1.0 us alone.
            wrdata("seq.txt", [
                (0.0, [0, 0, -0.06, -0.04, 1e-6, 0]),
                (1e-7, [0, 0, 0.08, -0.05, 0, 0]),
                (9e-7, [3, 1.08, -0.001, -0.002, -2e-4, 0]),
                (1e-6, [3, 1.08, -0.0005, -0.003, 5e-7, 0]),
                (1.5e-6, [3, 1.08, 5.0, -9.0, 9.0, 4.0]),
            ])
            wrdata("rec.txt", [
                (t, [3.0, 3.0, 3.0, -i, -i, -1.5e-4, 3.2, 3.2, 3.2, 3.0, 3.2, 3.2, 3.2,
                     3.2 if t < 2e-6 else 3.1])
                for t, i in ((1.058e-6, 40e-9), (1.06e-6, 40e-9), (1.062e-6, 40e-9), (1.1e-6, 30e-9),
                             (2.988e-6, 1e-9), (2.99e-6, 1e-9), (2.992e-6, 1e-9), (3e-6, 1e-9))
            ])
            metrics = benches.extract_tx_off(unit)
            self.assertEqual(metrics["seq_leak_p_max"], 0.06)
            self.assertEqual(metrics["seq_leak_m_max"], 0.05)
            self.assertEqual(metrics["seq_leak_p_min"], -0.08)
            self.assertEqual(metrics["seq_leak_m_min"], 0.002)
            self.assertEqual(metrics["seq_backpower_33_max"], 1e-6)
            self.assertEqual(metrics["seq_backpower_33_min"], -2e-4)
            self.assertEqual(metrics["seq_backpower_vdd_max"], 0.0)
            self.assertEqual(metrics["seq_leak_p_end"], 0.0005)
            self.assertEqual(metrics["rec_leak_p_start"], 40e-9)
            self.assertEqual(metrics["rec_leak_m_end"], 1e-9)
            self.assertAlmostEqual(metrics["rec_mx_excess_p_start"], 0.2)
            self.assertAlmostEqual(metrics["rec_enp_err_p_start"], 0.0)
            self.assertAlmostEqual(metrics["rec_enp_err_p_end"], 0.0)
            self.assertAlmostEqual(metrics["rec_enp_err_m_start"], 0.2)
            self.assertAlmostEqual(metrics["rec_enp_err_m_end"], 0.1)
            self.assertEqual(metrics["rec_i33_end"], -1.5e-4)
            # A pad that never comes back to VDD33 is not a recovery reading.
            wrdata("rec.txt", [
                (t, [3.0, 3.0, 3.6, -i, -i, -1.5e-4, 3.2, 3.2, 3.2, 3.0, 3.2, 3.2, 3.2, 3.2])
                for t, i in ((1.058e-6, 40e-9), (1.06e-6, 40e-9), (1.062e-6, 40e-9),
                             (2.988e-6, 1e-9), (2.99e-6, 1e-9), (2.992e-6, 1e-9))
            ])
            with self.assertRaises(MeasurementError):
                benches.extract_tx_off(unit)
            # A trace that stops before the recovery window has no end reading.
            wrdata("rec.txt", [(1e-9, [3.0, 3.0, 3.0, 0, 0, 0, 3, 3, 3, 3, 3, 3, 3, 3])] * 3)
            with self.assertRaises(MeasurementError):
                benches.extract_tx_off(unit)

    def test_stress_summary_includes_negative_extrema_and_both_pad_stages(self):
        row = {"st_p_pd_vds_min": -3.59, "st_p_pd_vds_max": 0.60,
               "st_m_pd_vds_min": -3.60, "st_m_pd_vds_max": 0.60}
        self.assertEqual(peak([row], "", "pd", "vds"), 3.60)
        del row["st_m_pd_vds_min"]
        with self.assertRaises(KeyError):
            peak([row], "", "pd", "vds")

    def test_stress_summary_handles_shared_and_legacy_detector_probes(self):
        old = {"seq_st_p_dep_vgd_min": -1.6, "seq_st_p_dep_vgd_max": 0.1,
               "seq_st_m_dep_vgd_min": -1.6, "seq_st_m_dep_vgd_max": 0.1}
        shared = {"seq_st_det_dep_vgd_min": -2.0, "seq_st_det_dep_vgd_max": 0.2}
        self.assertEqual(peak([old, shared], "seq_", "dep", "vgd"), 2.0)

    def test_stress_summary_flags_incomplete_dc_coverage_in_a_frozen_manifest(self):
        measures = {"st_p_pd_vds_min": "vecmin(dc1.v(pad)-dc1.v(vdd33))",
                    "st_m_cbp_vds_min": "vecmin(dc2.v(enc)-v(vdd33))",
                    "st_m_cbn_vgs_min": "vecmin(dc1.v(nen)-0)",
                    "st_det_dep_vgd_min": "vecmin(0-dc1.v(voff))",
                    "seq_st_p_pd_vds_min": "vecmin(v(pad)-v(vdd33))"}
        self.assertEqual(incomplete_dc_devices(measures), {"cbp", "cbn", "dep"})

    def test_stress_devices_follow_the_frozen_dut(self):
        before = "XNC pad en nmid vss m\n* XNPD is only mentioned in a comment\n"
        self.assertEqual(devices_in(before), ["nc"])
        self.assertEqual(devices_in(before + "XNPD nmid nen vss vss m\n"), ["npd", "nc"])

    def test_worst_released_impedance_catches_a_local_clamp(self):
        v = [i / 10 for i in range(37)]
        current = [x / 1e6 + max(x - 3.4, 0) / 140 for x in v]
        self.assertLess(worst_pad_impedance(v, current), 140)
        self.assertGreater(incremental_impedance_ohms(v, current, 0.5, 2.5), 300000)
        with self.assertRaises(MeasurementError):
            worst_pad_impedance(v[:-1], current[:-1])
        self.assertTrue(benches.evaluate(TX_OFF, {"rin_p": 300000, "rin_m": 300000}))

    def test_iv_envelope_checks_interior_points_and_coverage(self):
        i = [k * 0.00025 for k in range(161)]
        for high in (False, True):
            sign = 1 if high else -1
            current = [sign * amps for amps in i]
            volts = [(3.3 if high else 0) - 34 * amps for amps in current]
            self.assertLess(iv_envelope_excess(current, volts, 3.3, high=high), 0)
            with self.assertRaises(MeasurementError):
                iv_envelope_excess(current[:30], volts[:30], 3.3, high=high)
            volts[22] += sign * 0.06
            self.assertGreater(iv_envelope_excess(current, volts, 3.3, high=high), 0)

    def test_iv_envelope_allows_a_current_limited_driver_beyond_the_knee(self):
        i = [k * 0.00025 for k in range(161)]
        # Driving high, the 44-ohm lower-current boundary flattens at
        # 6.1 mA/V. A curve can saturate there and still meet Fig. 7-4.
        v = [3.3 - 38 * amps - max(amps - 0.0202, 0) * 1500 for amps in i]
        self.assertLessEqual(iv_envelope_excess(i, v, 3.3, high=True), 0)

    def test_slope_and_incremental_impedance(self):
        current = [-8e-3 + 0.5e-3 * i for i in range(17)]
        volts = [3.3 + 34.0 * i for i in current]
        self.assertAlmostEqual(slope_ohms(current, volts), 34.0)
        forced = [0.1 * i for i in range(37)]
        leak = [v / 1e6 for v in forced]
        self.assertAlmostEqual(incremental_impedance_ohms(forced, leak, 0.5, 2.5), 1e6)
        self.assertTrue(benches.evaluate(TX_OFF, {"rin_p": 1e6, "rin_m": 2e5}))


if __name__ == "__main__":
    unittest.main()

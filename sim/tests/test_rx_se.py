"""Hermetic tests for the single-ended receiver benches: synthetic units only.

The extractors read nothing but the ``wrdata`` files a deck declares, so a
unit directory is written here from a trip-voltage model of the receiver.
The gates must pass a receiver inside the RX-SE window, fail a threshold
outside it on either side, fail a missing crossing, fail the joint low
output at SE0, and fail the wake, idle-current and power-up checks.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import Corner, PvtPoint
from harness.pdk import Pdk
from harness.report import analyze_results
from harness.runner import PointResult
from sg13g2 import campaign
from sg13g2.benches import (
    LINE_STATE_LEVELS,
    RX_SE_OUTPUTS,
    SEQ_FINAL_NS,
    SEQ_PARTIAL_NS,
    SEQ_WINDOWS_BY_STOP_NS,
    TERMINALS,
    WAKE_STATES,
    evaluate,
    extract_rx_se,
    extract_rx_stress,
    terminal_stress,
)
from sg13g2.deck import LV_RAIL_DEFAULT, LV_RAIL_PARAM, compose_deck, dut_path, load, scale_param
from sg13g2 import rx_parameter_check
from sg13g2.extract import MeasurementError, read_wrdata, trip_voltage

PDK = Pdk(name="sg13g2", path=Path("/nonexistent-pdk"), variant="ihp-sg13g2", source="test",
          model_lib_rel="libs.tech/ngspice/models/cornerMOSlv.lib")
POINT = PvtPoint(Corner("tt", ("mos_tt", "mos_tt", "res_typ")), 25.0, 3.3)
RAMP_STEP = 0.02
PADS = [round(index * RAMP_STEP, 6) for index in range(int(3.6 / RAMP_STEP) + 1)]
#: The captured checks of the RX-SE bench.
RX_SE = load(campaign.SIM_DIR / "rx-se").checks


def wrdata(path: Path, columns) -> None:
    with path.open("w") as handle:
        for row in zip(*columns):
            handle.write(" ".join(f"{value:.10e}" for y in row[1:] for value in (row[0], y)) + "\n")


def schmitt(pad, rising: float, falling: float, low: float, high: float, ramp: str):
    """Output of an ideal Schmitt trigger along one monotone ramp."""
    out = []
    level = low if ramp == "up" else high
    for voltage in pad:
        if ramp == "up" and voltage >= rising:
            level = high
        if ramp == "dn" and voltage <= falling:
            level = low
        out.append(level)
    return out


def write_rx_se_unit(
    unit: Path, *, rise=1.55, fall=1.37, vdd=1.2, vdd33=3.3, se0=(0.0, 0.0), wake=None,
    idle_current=1e-10, partial=None, final=(None, None), missing=None,
    stop_ns=SEQ_FINAL_NS[1], partial_rail33=0.0,
):
    unit.mkdir(parents=True, exist_ok=True)
    low, high = 0.0, vdd
    for pad in ("p", "m"):
        for other in ("o0", "o1"):
            other_level = 0.0 if other == "o0" else vdd33
            for ramp in ("up", "dn"):
                pad_v = PADS if ramp == "up" else PADS[::-1]
                held = high if other == "o1" else low
                out_p = schmitt(pad_v, rise, fall, low, high, ramp) if pad == "p" else [held] * len(pad_v)
                out_m = schmitt(pad_v, rise, fall, low, high, ramp) if pad == "m" else [held] * len(pad_v)
                if ramp == "up" and pad == "p" and other == "o0":
                    out_p[0], out_m[0] = se0
                if missing == f"{pad}_{ramp}_{other}":
                    out_p = [low] * len(pad_v) if pad == "p" else out_p
                    out_m = [low] * len(pad_v) if pad == "m" else out_m
                pad_p = pad_v if pad == "p" else [other_level] * len(pad_v)
                pad_m = pad_v if pad == "m" else [other_level] * len(pad_v)
                drain = [vdd33 * (1 - voltage / 3.6) for voltage in pad_v]
                wrdata(unit / f"{pad}_{ramp}_{other}.txt", [range(len(pad_v)), pad_p, pad_m, out_p, out_m, [vdd] * len(pad_v), drain, drain])
    t = [2.0 * index for index in range(int(4400 / 2) + 1)]
    levels = {"j": (vdd33 * 15 / 16.5, 0.0), "k": (0.0, vdd33), "se0": (0.0, 0.0), "j2": (vdd33 * 15 / 16.5, 0.0)}
    edges = {edge: state for edge, _, _, state in WAKE_STATES}
    padp, padm, rxp, rxm = [], [], [], []
    state = "j"
    for time in t:
        if time - 10 in edges:
            state = edges[time - 10]
        padp.append(levels[state][0])
        padm.append(levels[state][1])
        expected = LINE_STATE_LEVELS[state]
        rxp.append(high if expected[0] else low)
        rxm.append(high if expected[1] else low)
    if wake:
        for metric, value in wake.items():
            start, end, pad = metric
            for index, time in enumerate(t):
                if start <= time <= end:
                    if pad == "p":
                        rxp[index] = value
                    else:
                        rxm[index] = value
    wrdata(unit / "wake.txt", [[time * 1e-9 for time in t], padp, padm, rxp, rxm, [vdd] * len(t), [vdd33] * len(t),
                               [idle_current] * len(t), [idle_current] * len(t), [2e-4] * len(t)])
    partial_ns, final_ns = SEQ_WINDOWS_BY_STOP_NS[stop_ns]
    ts = [final_ns[1] - 4.0 * index for index in range(int((final_ns[1] - partial_ns[0]) / 4) + 1)]
    ts = ts[::-1]
    rail33 = [vdd33 if time > partial_ns[1] else partial_rail33 for time in ts]
    partial_level = vdd if partial is None else partial
    rp = [partial_level if time <= partial_ns[1] else (high if final[0] is None else final[0]) for time in ts]
    rm = [partial_level if time <= partial_ns[1] else (low if final[1] is None else final[1]) for time in ts]
    wrdata(unit / "seq.txt", [[time * 1e-9 for time in ts], rail33, [vdd] * len(ts), [0.0] * len(ts), [0.0] * len(ts), rp, rm, [0.0] * len(ts), [0.0] * len(ts)])
    tran = "tran 4n 11.4u 10u 4n" if stop_ns == 11400.0 else "tran 1n 1.4u 0 0.05n\n  linearize v(vdd33s)"
    (unit / f"{unit.name}.spice").write_text(f"  {tran}\n  wrdata seq.txt v(vdd33s)\n")
    return unit


def write_rx_stress_unit(unit: Path, *, pad_max=3.6, rail=3.3, seq_rail33_min=0.0, seq_pad=3.6):
    unit.mkdir(parents=True, exist_ok=True)
    pads = [voltage for voltage in PADS if voltage <= pad_max + 1e-9]
    for pad in ("p", "m"):
        for ramp in ("up", "dn"):
            pad_v = pads if ramp == "up" else pads[::-1]
            drain = [rail if voltage < 1.5 else 0.0 for voltage in pad_v]
            wrdata(unit / f"{pad}_{ramp}_o0.txt", [range(len(pad_v)), pad_v, drain, [rail] * len(pad_v)])
    t = [2.0 * index for index in range(700)]
    rail33 = [min(rail, max(0.0, (time - 600) / 400 * rail)) for time in t]
    wrdata(unit / "seq.txt", [[time * 1e-9 for time in t], rail33, [min(1.2, max(0.0, (time - 100) / 400 * 1.2)) for time in t],
                             [seq_pad] * len(t), [seq_pad] * len(t), [0.2] * len(t), [0.2] * len(t),
                             [1.2] * len(t), [1.2] * len(t)])
    return unit


def failures(metrics, experiment="rx-se"):
    checks = load(campaign.SIM_DIR / experiment).checks
    return {(item["measurement"], item["kind"]) for item in evaluate(checks, metrics)}


class RxSeExtractorTests(unittest.TestCase):
    def test_passing_thresholds_pass_and_are_recovered(self):
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_se(write_rx_se_unit(Path(tmp)))
        self.assertEqual(failures(metrics), set())
        for pad in ("p", "m"):
            for other in ("o0", "o1"):
                self.assertAlmostEqual(metrics[f"vt_{pad}_rise_{other}"], 1.55, delta=0.01)
                self.assertAlmostEqual(metrics[f"vt_{pad}_fall_{other}"], 1.37, delta=0.01)
                self.assertAlmostEqual(metrics[f"hyst_{pad}_{other}"], 0.18, delta=0.02)
        self.assertEqual((metrics["rxse0_p_frac"], metrics["rxse0_m_frac"]), (0.0, 0.0))
        self.assertEqual((metrics["rxse1_p_frac"], metrics["rxse1_m_frac"]), (1.0, 1.0))
        self.assertEqual(metrics["wake_k_m_frac"], 1.0)
        self.assertEqual(metrics["ipu_j"], 2e-4)
        self.assertLess(metrics["i33_j"], RX_SE["i33_j"]["max"])
        self.assertEqual((metrics["seq_partial_p_min_frac"], metrics["seq_p_final_frac"]), (1.0, 1.0))
        self.assertEqual((metrics["seq_m_final_frac"]), 0.0)
        graded = set(campaign.graded_names(RX_SE))
        self.assertLessEqual(graded, metrics.keys())
        self.assertLessEqual({"hyst_m_o0", "hyst_m_o1", "hyst_p_o0", "hyst_p_o1"}, metrics.keys() - graded)

    def test_rising_threshold_above_the_window_fails(self):
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_se(write_rx_se_unit(Path(tmp), rise=2.05))
        failed = failures(metrics)
        for pad in ("p", "m"):
            for other in ("o0", "o1"):
                self.assertIn((f"vt_{pad}_rise_{other}", "max"), failed)
                self.assertIn((f"rxhi_{pad}_2v0_rise_{other}", "min"), failed)
                self.assertNotIn((f"vt_{pad}_fall_{other}", "min"), failed)

    def test_falling_threshold_below_the_window_fails(self):
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_se(write_rx_se_unit(Path(tmp), fall=0.75))
        failed = failures(metrics)
        for pad in ("p", "m"):
            for other in ("o0", "o1"):
                self.assertIn((f"vt_{pad}_fall_{other}", "min"), failed)
                self.assertIn((f"rxlo_{pad}_0v8_fall_{other}", "max"), failed)
                self.assertNotIn((f"vt_{pad}_rise_{other}", "max"), failed)

    def test_missing_crossing_is_an_error(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(MeasurementError):
                extract_rx_se(write_rx_se_unit(Path(tmp), missing="p_up_o0"))

    def test_ramp_that_does_not_move_fails(self):
        with TemporaryDirectory() as tmp:
            unit = write_rx_se_unit(Path(tmp))
            scale, (pad, *_rest) = read_wrdata(unit / "m_dn_o1.txt")
            wrdata(unit / "m_dn_o1.txt", [scale, pad[::-1]] + [[0.0] * len(pad)] * 6)
            with self.assertRaises(MeasurementError):
                extract_rx_se(unit)

    def test_joint_low_output_at_se0(self):
        # The output that is not being ramped is read at the ramp start, so
        # a receiver stuck high there fails the joint low check directly.
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_se(write_rx_se_unit(Path(tmp), se0=(0.0, 1.2)))
            self.assertEqual(failures(metrics), {("rxse0_m_frac", "max")})
        # A ramped output that is high at 0 V has no single rising trip.
        with TemporaryDirectory() as tmp:
            with self.assertRaises(MeasurementError):
                extract_rx_se(write_rx_se_unit(Path(tmp), se0=(1.2, 0.0)))

    def test_wake_current_and_power_up_gates(self):
        cases = (
            ({"wake": {(2300, 2500, "m"): 0.0}}, {("wake_k_m_frac", "min")}),
            ({"wake": {(3500, 3700, "p"): 1.2}}, {("wake_se0_p_frac", "max")}),
            ({"idle_current": 60e-6}, {(f"{rail}_{state}", "max") for rail in ("i33", "ivdd") for state in LINE_STATE_LEVELS}),
            ({"partial": 0.0}, {("seq_partial_p_min_frac", "min"), ("seq_partial_m_min_frac", "min")}),
            ({"final": (0.0, 0.0)}, {("seq_p_final_frac", "min")}),
        )
        for options, expected in cases:
            with self.subTest(options=options), TemporaryDirectory() as tmp:
                metrics = extract_rx_se(write_rx_se_unit(Path(tmp), **options))
                self.assertEqual(failures(metrics), expected)

    def test_each_recorded_schedule_selects_its_own_windows(self):
        for stop_ns in SEQ_WINDOWS_BY_STOP_NS:
            with self.subTest(stop_ns=stop_ns), TemporaryDirectory() as tmp:
                metrics = extract_rx_se(write_rx_se_unit(Path(tmp), stop_ns=stop_ns))
                self.assertEqual(failures(metrics), set())
                self.assertEqual((metrics["seq_partial_p_min_frac"], metrics["seq_p_final_frac"]), (1.0, 1.0))

    def test_retained_unit_of_the_earlier_schedule_still_replays(self):
        unit = campaign.SIM_DIR / "rx-se/corners/20261224-162205-9059168/tt_25c_3.30v"
        checks = load(unit.parent / "_batch/frozen").checks
        self.assertEqual(evaluate(checks, extract_rx_se(unit)), [])

    def test_partial_rail_window_with_vdd33_up_is_an_error(self):
        with TemporaryDirectory() as tmp:
            unit = write_rx_se_unit(Path(tmp), partial_rail33=0.29)
            with self.assertRaisesRegex(MeasurementError, "does not hold VDD33 at zero"):
                extract_rx_se(unit)

    def test_unit_without_a_known_recorded_schedule_is_an_error(self):
        with TemporaryDirectory() as tmp:
            unit = write_rx_se_unit(Path(tmp))
            (unit / f"{unit.name}.spice").write_text("  tran 1n 2u\n  wrdata seq.txt v(vdd33s)\n")
            with self.assertRaisesRegex(MeasurementError, "known power-up schedule"):
                extract_rx_se(unit)

    def test_missing_power_up_trace_with_complete_wake_trace(self):
        with TemporaryDirectory() as tmp:
            unit = write_rx_se_unit(Path(tmp))
            seq = unit / "seq.txt"
            seq.unlink()
            with self.assertRaises(FileNotFoundError) as caught:
                extract_rx_se(unit)
            self.assertEqual(Path(caught.exception.filename), seq)

    def test_partial_power_up_trace_needs_settled_samples(self):
        with TemporaryDirectory() as tmp:
            unit = write_rx_se_unit(Path(tmp))
            seq = unit / "seq.txt"
            rows = seq.read_text().splitlines(keepends=True)
            seq.write_text("".join(row for row in rows if float(row.split()[0]) <= 0.706e-6))
            with self.assertRaisesRegex(MeasurementError, "no settled samples between 1300 and 1400 ns"):
                extract_rx_se(unit)

    def test_a_failed_measurement_fails_the_record(self):
        tb = load(campaign.SIM_DIR / "rx-se")
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_se(write_rx_se_unit(Path(tmp), rise=2.3))
            point = PvtPoint(POINT.corner, 25.0, 3.3)
            result = PointResult(point, "ok", metrics)
            self.assertTrue(analyze_results(tb, [point], [result])["failures"])
            result.status = "failed"
            self.assertEqual(analyze_results(tb, [point], [result])["n_ok"], 0)


class TerminalStressTests(unittest.TestCase):
    def test_extremes_follow_the_pad_and_the_rail(self):
        stress = terminal_stress([0.0, 1.8, 3.6], [3.3, 1.6, 0.0], [3.3] * 3)
        self.assertEqual(stress["n1_vgs_max"], 3.6)
        self.assertEqual(stress["n1_vgd_max"], 3.6)
        self.assertEqual(stress["n1_vds_max"], 3.3)
        self.assertEqual(stress["p1_vgs_min"], -3.3)
        self.assertEqual(stress["p1_vgs_max"], 0.3)
        self.assertEqual(stress["p1_vgd_min"], -3.3)
        self.assertEqual(stress["p1_vds_min"], -3.3)
        self.assertEqual(set(stress), {f"{device}_{terminal}_{side}" for device, terminal in TERMINALS for side in ("max", "min")})

    def test_3v6_pad_fails_the_limit_and_3v3_drain_sits_on_it(self):
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_stress(write_rx_stress_unit(Path(tmp)))
        failed = failures(metrics, "rx-se-stress")
        self.assertIn(("rx_p_n1_vgs_max", "max"), failed)
        self.assertIn(("rx_m_n1_vgd_max", "max"), failed)
        self.assertIn(("seq_p_p1_vgs_max", "max"), failed)
        self.assertNotIn(("rx_p_n1_vds_max", "max"), failed)
        self.assertNotIn(("rx_p_p1_vgd_min", "min"), failed)
        with TemporaryDirectory() as tmp:
            metrics = extract_rx_stress(write_rx_stress_unit(Path(tmp), pad_max=3.0, seq_pad=3.0))
        self.assertEqual(failures(metrics, "rx-se-stress"), set())

    def test_value_exactly_on_the_limit_is_not_pushed_over_by_solver_noise(self):
        stress = terminal_stress([0.0, 3.3 + 4e-11], [3.3 + 6e-11, 0.0], [3.3] * 2)
        self.assertEqual((stress["n1_vds_max"], stress["p1_vds_min"]), (3.3, -3.3))


class TripVoltageTests(unittest.TestCase):
    def test_crossing_is_interpolated(self):
        pad = [0.0, 0.1, 0.2, 0.3, 0.4]
        self.assertAlmostEqual(trip_voltage(pad, [0, 0, 0.6, 1.2, 1.2], 0.6), 0.2)
        self.assertAlmostEqual(trip_voltage(pad[::-1], [1.2, 1.2, 0.9, 0.3, 0.0], 0.6), 0.15)
        self.assertAlmostEqual(trip_voltage(pad, [0, 0.6, 1.2, 1.2, 1.2], 0.6), 0.1)

    def test_missing_or_repeated_crossing_is_an_error(self):
        with self.assertRaises(MeasurementError):
            trip_voltage([0.0, 0.1, 0.2], [0.0, 0.1, 0.2], 0.6)
        with self.assertRaises(MeasurementError):
            trip_voltage([0.0, 0.1, 0.2, 0.3], [0.0, 1.0, 0.0, 1.0], 0.6)


class ReceiverCampaignTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is needed to check transient steps")
    def test_wake_steps_resolve_the_pad_edges_and_relax_on_the_plateaus(self):
        tb = load(campaign.SIM_DIR / "rx-se")
        write_wake = next(i for i, line in enumerate(tb.analyses) if line.startswith("wrdata wake.txt "))
        wake_tran = next(line for line in reversed(tb.analyses[:write_wake]) if line.startswith("tran "))
        # Run the actual fixture with unloaded inputs. Only its stimulus and
        # integration schedule are under test, so this needs no PDK models.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "schedule.spice").write_text(f"""RX-SE wake step check
.param vdd_val=3.3 vdd_nom=3.3 vdd_lv_ovr=-1 mm_en=1 n_scale=1
.subckt usb2_fs_rx_se p m rp rm hv lv g params: mm_en=1 n_scale=1
Rp rp g 1k
Rm rm g 1k
.ends
.include "{tb.include_path}"
.control
set numdgt=10
{wake_tran}
wrdata wake.txt v(padp)
quit
.endc
.end
""")
            subprocess.run(["ngspice", "-b", "schedule.spice"], cwd=root, check=True, capture_output=True)
            times, (pad,) = read_wrdata(root / "wake.txt", 1e9)
        # Use the pad waveform itself to find all four slews, including the
        # return to J which starts 10 ns after the nominal 3.8 us boundary.
        moving = [t1 - t0 for t0, t1, v0, v1 in zip(times, times[1:], pad, pad[1:]) if abs(v1 - v0) > 1e-8]
        self.assertAlmostEqual(sum(moving), 40.0, places=3)
        self.assertLessEqual(max(moving), 0.05001)
        self.assertAlmostEqual(times[-1], 4400.0)
        for start in (1000, 2300, 2900, 3500, 4100):
            plateau_steps = [b - a for a, b in zip(times, times[1:]) if start <= a < start + 100]
            self.assertAlmostEqual(max(plateau_steps), 2.0)

    def test_manifest_names_the_receiver_and_its_parameters(self):
        for experiment in ("rx-se", "rx-se-stress"):
            tb = load(campaign.SIM_DIR / experiment)
            self.assertEqual(dut_path(tb).name, "usb2_fs_rx_se.spice")
            self.assertEqual(scale_param(tb), "n_scale")
            self.assertEqual(tb.params, {"mm_en": 1, "n_scale": 1, LV_RAIL_PARAM: LV_RAIL_DEFAULT})
        tx = load(campaign.SIM_DIR / "tx-line-drive")
        self.assertEqual(dut_path(tx).name, "usb2_fs_tx.spice")
        self.assertEqual(scale_param(tx), "rser_scale")

    def check_power_up_schedule(self, analyses):
        def ns(value: str) -> float:
            scale = {"n": 1.0, "u": 1e3}
            return float(value[:-1]) * scale[value[-1]] if value[-1] in scale else float(value)

        wake = analyses.index("tran 2n 4400n 0 2n")
        tran = next(a for a in analyses[wake + 1:] if a.startswith("tran "))
        shapes = [a for a in analyses[wake:] if a.startswith("alter @VSH")]
        _, step, stop, _start, tmax = tran.split()
        self.assertLess(analyses.index(shapes[0]), analyses.index(tran))
        self.assertLess(ns(stop), WAKE_STATES[0][0])
        self.assertLessEqual(ns(tmax), 0.05)
        self.assertLessEqual(ns(step), SEQ_PARTIAL_NS[1] - SEQ_PARTIAL_NS[0])
        schedule = {name: ([ns(v) for v in points.split()[0::2]], [float(v) for v in points.split()[1::2]])
                    for name, points in (re.fullmatch(r"alter @(VSH\w+)\[pwl\] = \[ ([\d.nu ]+) \]", a).groups() for a in shapes)}
        self.assertEqual(set(schedule), {"VSHLV", "VSH33"})
        for times, levels in schedule.values():
            self.assertEqual(levels, [0.0, 0.0, 1.0, 1.0])
            self.assertEqual(times[-1], ns(stop))
        # Each shape is (0, ramp start, ramp end, stop).
        vdd_end = schedule["VSHLV"][0][2]
        vdd33_start, vdd33_end = schedule["VSH33"][0][1:3]
        self.assertLessEqual(vdd_end, SEQ_PARTIAL_NS[0])
        self.assertLessEqual(SEQ_PARTIAL_NS[1], vdd33_start)
        self.assertLess(vdd33_end, SEQ_FINAL_NS[0])
        self.assertLessEqual(SEQ_FINAL_NS[1], ns(stop))

    def test_power_up_transient_ends_before_the_wake_edges_and_steps_finely(self):
        """#73: no wake edge is integrated twice and a first-stage flip through the VDD33 ramp is stepped at 0.05 ns."""
        tb = load(campaign.SIM_DIR / "rx-se")
        self.check_power_up_schedule(tb.analyses)
        # The VDD33 ramp may not start inside the partial-rail window, even
        # though it still ends after it.
        overlapping = [a.replace("600n 0", "540n 0") if a.startswith("alter @VSH33") else a for a in tb.analyses]
        self.assertNotEqual(overlapping, list(tb.analyses))
        with self.assertRaises(AssertionError):
            self.check_power_up_schedule(overlapping)
        for shape in ("VSHLV shlv 0 PWL(0 0 1 0)", "VSH33 sh33 0 PWL(0 0 1 0)"):
            self.assertIn(shape, tb.include_path.read_text())

    def test_receiver_decks_define_only_their_parameters_and_take_an_lv_override(self):
        tb = load(campaign.SIM_DIR / "rx-se")
        deck = compose_deck(tb, PDK, POINT)
        params = dict(re.findall(r"^\.param (\w+)=(.+)$", deck, re.MULTILINE))
        self.assertEqual(params, {"vdd_nom": "3.3", "vdd_val": "3.3", "temp_c": "25.0", "mm_en": "1", "n_scale": "1", LV_RAIL_PARAM: "-1"})
        self.assertIn('.include "usb2_fs_rx_se.spice"', deck)
        overridden = compose_deck(tb, PDK, POINT, point_params={LV_RAIL_PARAM: 1.32, "mc_seed": 7, "mm_en": 0, "n_scale": 0.25}, seed=7)
        self.assertIn(f".param {LV_RAIL_PARAM}=1.32", overridden)
        self.assertIn(".param mm_en=0", overridden)
        self.assertIn(".param n_scale=0.25", overridden)
        self.assertIn("setseed 7", overridden)

    def test_lv_rail_override_reaches_the_points_of_the_named_supply(self):
        tb = load(campaign.SIM_DIR / "rx-se")
        rails = campaign._lv_rails("3.0:1.32,3.6:1.08")
        self.assertEqual(rails, {3.0: 1.32, 3.6: 1.08})
        self.assertIsNone(campaign._lv_rails(None))
        with self.assertRaises(campaign.CampaignError):
            campaign._lv_rails("3.0")
        points = campaign.build_points(tb, ["tt"], [25], [3.0, 3.3])
        with TemporaryDirectory() as tmp:
            with self.assertRaises(campaign.CampaignError) as caught:
                campaign.run("rx-se", backend="local", points=points, lv_rails={3.0: 1.32, 3.6: 1.08}, no_write=True)
            self.assertIn("names a VDD33", str(caught.exception))

    def test_terminal_extremes_ignore_solver_noise_but_keep_real_excess(self):
        # The PMOS source sits on a 3.3 V rail and its drain reads 10 uV below
        # ground; a 3.6 V pad on the same device is a real excess.
        noisy = terminal_stress([0.0, 3.3], [-0.00001, 0.0], [3.3, 3.3])
        self.assertEqual(noisy["p1_vds_min"], -3.3)
        over = terminal_stress([3.6, 0.0], [0.0, 3.30001], [3.3, 3.3])
        self.assertEqual(over["n1_vgs_max"], 3.6)
        self.assertEqual(over["n1_vds_max"], 3.3)

    def test_binding_margin_is_the_smallest_relative_clearance(self):
        metrics = {name: 1.4 for name in RX_SE}
        metrics.update({name: 1.4 for name in RX_SE if name.startswith("vt_")})
        metrics.update({name: 0.1 for name in RX_SE if name.startswith("rxlo_")})
        metrics.update({name: 0.9 for name in RX_SE if name.startswith("rxhi_")})
        metrics.update({name: 0.1 for name in RX_SE if name.startswith("rxse0_")})
        for name in campaign.graded_names(RX_SE):
            if name.startswith("wake_"):
                limits = RX_SE[name]
                metrics[name] = limits["min"] + 0.1 if "min" in limits else limits["max"] - 0.1
            elif name.startswith("i"):
                metrics[name] = 1e-9
            elif name.startswith("seq_partial"):
                metrics[name] = 0.9
            elif name.startswith("seq_"):
                limits = RX_SE[name]
                metrics[name] = limits["min"] + 0.1 if "min" in limits else limits["max"] - 0.1
        metrics["vt_p_fall_o0"] = 0.82
        metrics["vt_m_rise_o1"] = 1.98
        gap, name, bound = campaign.binding_margin("RX-SE", metrics, RX_SE)
        self.assertEqual((name, bound), ("vt_m_rise_o1", "max"))
        self.assertAlmostEqual(gap, 0.02 / 2.0)
        metrics["vt_m_rise_o1"] = 1.6
        gap, name, bound = campaign.binding_margin("RX-SE", metrics, RX_SE)
        self.assertEqual((name, bound), ("vt_p_fall_o0", "min"))
        self.assertAlmostEqual(gap, 0.02 / 0.8)

    def test_rx_binding_resolution_selects_the_grid_point_with_least_margin(self):
        tb = load(campaign.SIM_DIR / "rx-se")
        points = campaign.build_points(tb, None, None, None)
        metrics = {}
        for name, limits in tb.checks.items():
            if "min" in limits and "max" in limits:
                metrics[name] = 1.4
            elif "min" in limits:
                metrics[name] = limits["min"] + 0.2
            elif "max" in limits:
                metrics[name] = limits["max"] - 0.2 if limits["max"] < 1 else 1e-9
        results = [PointResult(point, "ok", dict(metrics)) for point in points]
        results[7].measurements["vt_m_fall_o1"] = 0.9
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            from harness.testbench import freeze
            freeze(tb, bundle / "_batch/frozen")
            shutil.copyfile(dut_path(tb), bundle / dut_path(tb).name)
            campaign.export_metrics(bundle, tb, results)
            populations = [{"binding": "RX-SE"}]
            campaign.resolve_bindings(populations, bundle, "rx-se")
            self.assertEqual((populations[0]["corner"], populations[0]["temp_c"], populations[0]["vdd33"]),
                             (points[7].corner.name, points[7].temp_c, points[7].vdd))
            self.assertIn("vt_m_fall_o1 min", populations[0]["source"])


class RxParameterCheckTests(unittest.TestCase):
    """The receiver parameter check against the committed nominal grid unit
    and copies of it edited the way a real mismatch unit differs."""

    nominal = campaign.SIM_DIR / "rx-se/corners/20261226-102322-a44f251"

    def copy(self, root: Path, name: str, seed: int, mm_en: int) -> Path:
        bundle = root / name
        unit = bundle / "tt_25c_3.30v"
        shutil.copytree(self.nominal / unit.name, unit)
        shutil.copytree(self.nominal / "_batch/frozen", bundle / "_batch/frozen")
        for name_ in (unit.name + ".spice", "usb2_fs_rx_se.spice"):
            shutil.copyfile(self.nominal / name_, bundle / name_)
        deck = bundle / (unit.name + ".spice")
        text = deck.read_text()
        text = re.sub(r'^(\.lib "[^"]+" mos_\w+)$', r"\1_mismatch", text, flags=re.MULTILINE)
        text = re.sub(r'^(\.lib "[^"]+" res_\w+)$', r"\1_mismatch", text, flags=re.MULTILINE)
        text = text.replace(".param mm_en=1", f".param mm_en={mm_en}\n.param mc_seed={seed}")
        text = text.replace("pre_osdi", f"setseed {seed}\nreset\npre_osdi", 1)
        deck.write_text(text)
        meta = json.loads((unit / "unit.json").read_text())
        meta["key"]["deck_sha256"] = meta["result"]["deck_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        (unit / "unit.json").write_text(json.dumps(meta))
        return unit

    def rename(self, unit: Path, new_name: str) -> Path:
        target = unit.with_name(new_name)
        unit.rename(target)
        deck = unit.with_name(unit.name + ".spice")
        deck.rename(unit.with_name(new_name + ".spice"))
        meta = json.loads((target / "unit.json").read_text())
        meta["key"]["deck"] = meta["result"]["deck"] = new_name + ".spice"
        meta["result"]["id"] = new_name
        (target / "unit.json").write_text(json.dumps(meta))
        return target

    @staticmethod
    def edit_deck(unit: Path, old: str, new: str) -> None:
        """Replace ``old`` by ``new`` in ``unit``'s deck and record the new digest."""
        deck = unit.parent / (unit.name + ".spice")
        text = deck.read_text().replace(old, new)
        deck.write_text(text)
        meta = json.loads((unit / "unit.json").read_text())
        meta["key"]["deck_sha256"] = meta["result"]["deck_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        (unit / "unit.json").write_text(json.dumps(meta))

    def check(self, pvt, disabled, *draws):
        argv = [str(pvt), str(disabled)]
        if draws:
            argv += ["--draws", *map(str, draws)]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return rx_parameter_check.main(argv)

    def refusal(self, pvt, disabled, message: str) -> None:
        """``disabled`` must be refused with exit code 2 and ``message`` on stderr."""
        stderr = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
            rx_parameter_check.main([str(pvt), str(disabled)])
        self.assertEqual(error.exception.code, 2)
        self.assertIn(message, stderr.getvalue())

    def disabled_copy(self, tmp: str, name: str) -> Path:
        """A renamed mismatch-disabled copy of the nominal unit, under ``tmp/name``."""
        return self.rename(self.copy(Path(tmp), name, 1, 0), "tt_mm_s1_25c_3.30v")

    def test_disabled_mismatch_unit_reproduces_the_pvt_unit(self):
        pvt = self.nominal / "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            disabled = self.disabled_copy(tmp, "disabled")
            self.assertEqual(self.check(pvt, disabled), 0)

    def test_changed_frozen_input_is_rejected(self):
        pvt = self.nominal / "tt_25c_3.30v"
        for name in ("_batch/frozen/tb_rx_se.spice", "usb2_fs_rx_se.spice"):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                disabled = self.disabled_copy(tmp, "edited")
                frozen = disabled.parent / name
                frozen.write_text(frozen.read_text() + "* edited\n")
                self.refusal(pvt, disabled, "frozen DUT or stimulus differs")

    def test_include_paths_are_refused_before_either_file_is_read(self):
        pvt = self.nominal / "tt_25c_3.30v"
        for old, new in (('"usb2_fs_rx_se.spice"', '"/nonexistent/usb2_fs_rx_se.spice"'),
                         ('"tb_rx_se.spice"', '"/nonexistent/tb_rx_se.spice"')):
            with self.subTest(include=new), TemporaryDirectory() as tmp:
                disabled = self.disabled_copy(tmp, "paths")
                self.edit_deck(disabled, old, new)
                self.refusal(pvt, disabled, "generated deck must include exactly the DUT and the fixture")

    def test_include_names_come_from_the_deck(self):
        with TemporaryDirectory() as tmp:
            disabled = self.disabled_copy(tmp, "renamed")
            for old, path in (("usb2_fs_rx_se.spice", disabled.parent / "usb2_fs_rx_se.spice"),
                              ("tb_rx_se.spice", disabled.parent / "_batch/frozen/tb_rx_se.spice")):
                path.rename(path.with_name("renamed_" + old))
                self.edit_deck(disabled, f'"{old}"', f'"renamed_{old}"')
            meta = json.loads((disabled / "unit.json").read_text())
            meta["key"]["includes"] = {"renamed_" + name: digest for name, digest in meta["key"]["includes"].items()}
            (disabled / "unit.json").write_text(json.dumps(meta))
            setup = rx_parameter_check.unit_setup(disabled, "check")
            self.assertEqual((setup["dut"], setup["fixture"]),
                             ("renamed_usb2_fs_rx_se.spice", "renamed_tb_rx_se.spice"))

    def test_any_other_difference_is_rejected(self):
        pvt = self.nominal / "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            # an enabled unit cannot stand in for the disabled one
            self.assertRaises(SystemExit, self.check, pvt, self.rename(self.copy(Path(tmp), "enabled", 1, 1), "a"))
            # a different seed parameter, a scaled input NMOS or a plain
            # section in the mismatch unit is refused
            for edit in ((".param n_scale=1", ".param n_scale=0.5"), ("mos_tt_mismatch", "mos_tt"), ("temp_c=25.0", "temp_c=27.0")):
                unit = self.rename(self.copy(Path(tmp), f"edit{edit[1]}", 1, 0), "b")
                self.edit_deck(unit, *edit)
                with self.subTest(edit=edit), self.assertRaises(SystemExit):
                    self.check(pvt, unit)

    def test_analysis_commands_come_from_the_verified_decks(self):
        """The command comparison reopens neither deck, and still refuses a changed command."""
        pvt = self.nominal / "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            disabled = self.disabled_copy(tmp, "commands")
            decks = {pvt.parent / (pvt.name + ".spice"), disabled.parent / (disabled.name + ".spice")}
            opened = []
            open_ = Path.open

            def counting_open(path, *args, **kwargs):
                if path in decks:
                    opened.append(path)
                return open_(path, *args, **kwargs)

            with patch.object(Path, "open", counting_open), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(rx_parameter_check.main([str(pvt), str(disabled)]), 0)
            self.assertCountEqual(opened, decks)
            self.edit_deck(disabled, "tran 20n 500n 0 20n", "tran 20n 500n 0 10n")
            self.refusal(pvt, disabled, "analysis commands differ from the PVT unit")

    def test_draws_must_differ_in_seed_and_in_transfer_curve(self):
        pvt = self.nominal / "tt_25c_3.30v"
        with TemporaryDirectory() as tmp:
            disabled = self.rename(self.copy(Path(tmp), "disabled", 1, 0), "tt_mm_s1_25c_3.30v")
            first = self.rename(self.copy(Path(tmp), "first", 20001, 1), "tt_mm_s20001_25c_3.30v")
            same = self.rename(self.copy(Path(tmp), "same", 20001, 1), "tt_mm_s20001_25c_3.30v")
            self.assertRaises(SystemExit, self.check, pvt, disabled, first, same)
            second = self.rename(self.copy(Path(tmp), "second", 20002, 1), "tt_mm_s20002_25c_3.30v")
            # identical transfer curves: the model did not perturb the instances
            self.assertEqual(self.check(pvt, disabled, first, second), 1)
            ramp = second / "p_up_o0.txt.gz"
            plain = gzip.decompress(ramp.read_bytes()).decode().splitlines(keepends=True)
            for index, line in enumerate(plain):
                parts = line.split()
                if 0.5 < float(parts[2]) < 2.0:
                    parts[7] = f"{1.2:.10e}"
                    plain[index] = " ".join(parts) + "\n"
            ramp.write_bytes(gzip.compress("".join(plain).encode()))
            meta = json.loads((second / "unit.json").read_text())
            meta["output_sha256"]["p_up_o0.txt"] = hashlib.sha256(gzip.decompress(ramp.read_bytes())).hexdigest()
            (second / "unit.json").write_text(json.dumps(meta))
            self.assertEqual(self.check(pvt, disabled, first, second), 0)


#: The RX-SE fleet records on the revised wake fixture (#73): record id ->
#: (units, verdict). Every unit completes; only the negative control fails.
GRID, OPPOSING = "20261226-135218-73ac5cf", "20261226-135432-73ac5cf"
NOMINAL, BINDING = "20261226-135434-73ac5cf", "20261226-141342-73ac5cf"
NEGATIVE = "20261226-145118-73ac5cf"
CHECK, DRAWS = "20261226-143402-73ac5cf", ("20261226-135833-73ac5cf", "20261226-135834-73ac5cf")
FLEET_RECORDS = {GRID: (45, "pass"), OPPOSING: (30, "pass"), NOMINAL: (400, "pass"),
                 BINDING: (400, "pass"), NEGATIVE: (8, "fail")}


class RxFleetRecordTests(unittest.TestCase):
    """The fleet records behind the README's RX-SE claims, read back from the
    committed evidence of the revised wake fixture."""

    ROOT = campaign.SIM_DIR / "rx-se"
    UNIT = re.compile(r"^- `(\S+)` (ok|failed): ", re.MULTILINE)

    @classmethod
    def record(cls, record_id):
        return (cls.ROOT / "records" / f"{record_id}.md").read_text()

    @classmethod
    def rows(cls, record_id):
        """The per-unit rows a grid or population record keeps in ``metrics.csv``."""
        with (cls.ROOT / "corners" / record_id / "metrics.csv").open(newline="") as handle:
            return list(csv.DictReader(handle))

    def test_every_record_holds_its_units_and_reads_as_recorded(self):
        for record_id, (count, verdict) in FLEET_RECORDS.items():
            with self.subTest(record=record_id):
                text = self.record(record_id)
                self.assertIn(f"**Status**: {verdict}\n", text)
                units = self.UNIT.findall(text)
                self.assertEqual(len(units), count)
                self.assertEqual({status for _, status in units}, {"ok"})

    def test_every_retained_row_carries_its_record_s_verdict(self):
        for record_id, (count, verdict) in FLEET_RECORDS.items():
            if (self.ROOT / "corners" / record_id / "metrics.csv").is_file():
                with self.subTest(record=record_id):
                    rows = self.rows(record_id)
                    self.assertEqual(len(rows), count)
                    self.assertEqual({(row["status"], row["verdict"]) for row in rows}, {("ok", verdict)})

    def test_no_fleet_unit_approached_the_timeout(self):
        for record_id in FLEET_RECORDS:
            report = json.loads((self.ROOT / "corners" / record_id / "_batch/report.json").read_text())
            with self.subTest(record=record_id):
                self.assertLess(max(unit["duration_s"] for unit in report["units"]), campaign.UNIT_TIMEOUT_S)

    def test_binding_population_sits_at_the_grid_point_of_least_margin(self):
        checks = load(self.ROOT / "corners" / GRID / "_batch/frozen").checks

        def margin(row):
            metrics = {name: float(row[name]) for name in checks if row.get(name)}
            return campaign.binding_margin("RX-SE", metrics, checks)[0]

        corner, condition = min(self.rows(GRID), key=margin)["corner_id"].split("_", 1)
        for row in self.rows(BINDING):
            self.assertRegex(row["corner_id"], rf"^{corner}_mm_s\d+_{re.escape(condition)}$")

    def test_the_former_wake_failures_complete_at_the_binding_corner(self):
        population = {row["corner_id"]: row for row in self.rows(BINDING)}
        for seed in (20030, 20133, 20141, 20220, 20329, 20356):
            self.assertEqual(population[f"sf_mm_s{seed}_125c_3.60v"]["verdict"], "pass")

    def test_negative_control_fails_on_the_rising_trip_alone(self):
        result = self.record(NEGATIVE).split("## Result")[1].split("\n## ")[0]
        violations = re.findall(r"^- (\w+) (?:min|max)=\S+ \(got \S+\)$", result, re.MULTILINE)
        self.assertEqual(len(violations), 56)
        self.assertTrue(all("_rise_" in name for name in violations))

    def test_committed_parameter_check_passes_against_its_units(self):
        def unit(record_id, name):
            return str(self.ROOT / "corners" / record_id / name)

        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            status = rx_parameter_check.main([
                unit(GRID, "sf_125c_3.60v"), unit(CHECK, "sf_mm_s1_125c_3.60v"), "--draws",
                unit(DRAWS[0], "sf_mm_s20001_125c_3.60v"), unit(DRAWS[1], "sf_mm_s20002_125c_3.60v")])
        self.assertEqual(status, 0)
        self.assertEqual(out.getvalue(), (self.ROOT / "records" / f"{CHECK}.parameter-check.txt").read_text())


if __name__ == "__main__":
    unittest.main()

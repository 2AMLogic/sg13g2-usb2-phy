"""Hermetic checks of the ATTACH verdict: envelope, calibration and die gate."""
import math
import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import CORNERS, PvtPoint
from sg13g2 import campaign, rpu
from sg13g2.benches import RPU_T_EN_NS, evaluate, extract_rpu_attach
from sg13g2.corners import register_corners
from sg13g2.extract import MeasurementError

SIM_DIR = Path(__file__).resolve().parents[1]


def sweep(rail, ohms, step=0.05, limit_a=None):
    """D+ from 0 V to ``rail`` and the current of a resistor, optionally capped."""
    volts, amps = [], []
    count = round(rail / step)
    for index in range(count + 1):
        drop = rail - index * step
        current = drop / ohms
        volts.append(round(index * step, 6))
        amps.append(min(current, limit_a) if limit_a is not None else current)
    return volts, amps


class EnvelopeTests(unittest.TestCase):
    def test_resistor_sweep_inside_the_envelope_passes(self):
        margin, at = rpu.envelope_margin(*sweep(3.3, 1500.0), 3.3)
        self.assertAlmostEqual(margin, 1 - 1500 / 1575, places=12)
        self.assertEqual(at, 0.0, "the margin of a resistor is the same at every D+ voltage")

    def test_envelope_edges_pass_and_just_outside_fails(self):
        for ohms in (1425.0, 1575.0):
            with self.subTest(ohms=ohms):
                margin, _ = rpu.envelope_margin(*sweep(3.0, ohms), 3.0)
                self.assertGreaterEqual(margin, -1e-12)
        for ohms in (1415.0, 1585.0):
            with self.subTest(ohms=ohms):
                margin, _ = rpu.envelope_margin(*sweep(3.0, ohms), 3.0)
                self.assertLess(margin, 0.0)

    def test_current_limited_source_passes_near_idle_but_fails_at_low_dp(self):
        volts, amps = sweep(3.3, 1500.0, limit_a=1.5e-3)
        idle = next(i for v, i in zip(volts, amps) if v >= 3.0)
        low, high = rpu.envelope_currents(3.3, 3.0)
        self.assertTrue(low <= idle <= high, "the capped source looks fine near idle J")
        margin, at = rpu.envelope_margin(volts, amps, 3.3)
        self.assertLess(margin, 0.0)
        self.assertLess(at, 1.0)

    def test_spec_envelope_at_zero_volts(self):
        low, high = rpu.envelope_currents(3.3, 0.0)
        self.assertAlmostEqual(low * 1e3, 2.095, places=3)
        self.assertAlmostEqual(high * 1e3, 2.316, places=3)

    def test_rail_point_with_residual_current_fails(self):
        volts, amps = sweep(3.3, 1500.0)
        amps[-1] = 5e-6
        margin, at = rpu.envelope_margin(volts, amps, 3.3)
        self.assertEqual(margin, -1.0)
        self.assertAlmostEqual(at, 3.3)

    def test_sweep_that_is_not_zero_to_rail_is_refused(self):
        volts, amps = sweep(3.3, 1500.0)
        with self.assertRaises(MeasurementError):
            rpu.envelope_margin(volts[1:], amps[1:], 3.3)
        with self.assertRaises(MeasurementError):
            rpu.envelope_margin(volts[:-1], amps[:-1], 3.3)
        with self.assertRaises(MeasurementError):
            rpu.envelope_margin(volts, amps[:-1], 3.3)

    def test_sweep_past_the_rail_is_cut_at_the_rail(self):
        volts, amps = sweep(3.6, 1500.0)
        cut_v, cut_i = rpu.to_rail(volts, amps, 3.3)
        self.assertEqual((cut_v[0], len(cut_v)), (0.0, 67))
        self.assertAlmostEqual(cut_v[-1], 3.3)
        self.assertEqual(len(cut_i), len(cut_v))

    def test_effective_resistance_is_the_sweep_slope(self):
        self.assertAlmostEqual(rpu.sweep_resistance_ohms(*sweep(3.6, 1470.0), 3.6), 1470.0, places=9)


class CalibrationTests(unittest.TestCase):
    def test_selection_takes_the_nearest_code_and_a_tie_the_lower_code(self):
        step = 23e-6
        currents = [1.7865e-3 + step * code for code in range(32)]
        cal = rpu.select_code(currents)
        self.assertEqual(cal.code, 18)
        self.assertTrue(cal.monotonic)
        self.assertAlmostEqual(cal.min_step_a, step)
        # Codes 17 and 18 sit equally far from 2.2 mA: the lower code wins.
        currents = [1.7975e-3 + step * code for code in range(32)]
        self.assertEqual(rpu.select_code(currents).code, 17)

    def test_non_monotonic_codes_are_reported(self):
        currents = [1.8e-3 + 23e-6 * code for code in range(32)]
        currents[16] = currents[15] - 1e-6
        self.assertFalse(rpu.select_code(currents).monotonic)
        self.assertLess(rpu.select_code(currents).min_step_a, 0.0)

    def test_selection_needs_every_code(self):
        with self.assertRaises(MeasurementError):
            rpu.select_code([1e-3] * 31)
        with self.assertRaises(MeasurementError):
            rpu.select_code([float("nan")] * 32)


class DieGateTests(unittest.TestCase):
    def test_a_die_passes_only_when_every_point_passes(self):
        self.assertTrue(rpu.die_verdict([0.04, 0.01, 0.03]))
        self.assertFalse(rpu.die_verdict([0.04, -0.001, 0.03]))
        self.assertFalse(rpu.die_verdict([0.04, float("nan")]))
        with self.assertRaises(MeasurementError):
            rpu.die_verdict([])

    def test_codes_passing_per_temperature_but_none_overall_fail(self):
        margins = {
            "-40 C": {10: 0.02, 16: -0.03, 22: -0.08},
            "25 C": {10: -0.03, 16: 0.02, 22: -0.03},
            "125 C": {10: -0.08, 16: -0.03, 22: 0.02},
        }
        verdict = rpu.single_code_verdict(margins)
        self.assertEqual(verdict["per_point_best"], {"-40 C": 10, "25 C": 16, "125 C": 22})
        self.assertFalse(verdict["held"])
        self.assertIsNone(verdict["code"])

    def test_a_code_held_over_every_point_passes(self):
        margins = {"-40 C": {16: 0.01, 22: -0.08}, "125 C": {16: 0.02, 22: 0.02}}
        verdict = rpu.single_code_verdict(margins)
        self.assertTrue(verdict["held"])
        self.assertEqual(verdict["code"], 16)


class NetlistTests(unittest.TestCase):
    """The committed DUT and its benches stay wired to each other (its
    subcircuit parameters are checked by tests/test_deck.py)."""

    DUT = SIM_DIR.parent / "design" / "usb2_fs_rpu.spice"

    def test_benches_instantiate_the_dut_pin_map(self):
        pins = re.search(r"^\.subckt usb2_fs_rpu (\S+ rpu_en t4 t3 t2 t1 t0 vdd33 vdd vss)", self.DUT.read_text(), re.M)
        self.assertIsNotNone(pins)
        for name in ("rpu-attach", "rpu-cal"):
            for fragment in (SIM_DIR / name / "testbench").glob("*.spice"):
                with self.subTest(fragment=fragment.name):
                    self.assertRegex(fragment.read_text(), r"(?m)^XDUT\s+\S+ rpu_en t4 t3 t2 t1 t0 vdd33 vdd 0 usb2_fs_rpu")


RAIL = 3.3
ON_DP = [round(k * 0.05, 6) for k in range(73)]
OFF_DP = [k * 0.1 for k in range(37)]
T_NS = [k * 1.0 for k in range(3301)]
I_STATIC = 1e-9
LEAK = 1e-10


def wrdata(path: Path, x, *columns) -> None:
    lines = []
    for row in range(len(x)):
        parts = []
        for column in columns:
            # ngspice writes wrdata with eleven decimals; the control current
            # is a difference of milliamperes, so it needs them all.
            parts += [f"{x[row]:.10e}", f"{column[row]:.10e}"]
        lines.append(" ".join(parts))
    path.write_text("\n".join(lines) + "\n")


def branch(dp: float, ohms: float = 1500.0, limit_a: float | None = None) -> float:
    """Current of a resistor to the rail, capped at ``limit_a`` (a source
    that runs out of headroom)."""
    current = (RAIL - dp) / ohms
    return min(current, limit_a) if limit_a is not None else current


def unit(unit_dir: Path, *, ohms: float = 1500.0, limit_a: float | None = None, drop: str = "",
         stdout_drop: str = "") -> Path:
    """One synthetic rpu-attach unit: the three waveform files the extractor
    reads and a stdout with every measurement the deck prints."""
    unit_dir.mkdir(parents=True)
    on = [branch(dp, ohms, limit_a) for dp in ON_DP]
    # A dc sweep's scale is the swept source, the forced D+ voltage.
    wrdata(unit_dir / "on.txt", ON_DP, ON_DP, [RAIL] * len(ON_DP),
           [-value for value in on], [-value - I_STATIC for value in on])
    wrdata(unit_dir / "off.txt", OFF_DP, OFF_DP, [LEAK] * 37, [LEAK] * 37, [-1e-11] * 37)
    # Released (D+ at 0 V) until t_en, then an exponential into 15 kOhm || 50 pF.
    tau = 1500.0 * 50e-12 * 1e9
    dp, en, load, i33, ivdd, i_pin = [], [], [], [], [], []
    for t in T_NS:
        after = t >= RPU_T_EN_NS
        voltage = 3.0 * (1 - math.exp(-(t - RPU_T_EN_NS) / tau)) if after else 0.0
        current = branch(voltage, ohms, limit_a) if after else 0.0
        dp.append(voltage)
        en.append(1.2 if after else 0.0)
        load.append(voltage / 15000.0)
        i33.append(-current - I_STATIC)
        ivdd.append(-I_STATIC)
        i_pin.append(-current if after else LEAK)
    wrdata(unit_dir / "j.txt", [t * 1e-9 for t in T_NS], dp, en, load, i33, ivdd,
           [RAIL] * len(T_NS), [1.2] * len(T_NS), i_pin)
    tb = campaign.load(campaign.SIM_DIR / "rpu-attach")
    names = [m.group(1) for command in tb.analyses for m in [re.match(r"\s*let (m_\w+) =", command)] if m]
    (unit_dir / "stdout.bin").write_text("".join(f"{name} = 3.3\n" for name in names if name != stdout_drop))
    if drop:
        (unit_dir / drop).unlink()
    return unit_dir


def collected(unit_dir: Path):
    """What the campaign makes of one unit: its point result."""
    register_corners()
    tb = campaign.load(campaign.SIM_DIR / "rpu-attach")
    point = PvtPoint(CORNERS["tt"], 25.0, 3.3)
    return point, campaign.collect(tb, [point], [{"id": point.corner_id, "status": "pass"}], unit_dir.parent, None)[0]


class ExtractorTests(unittest.TestCase):
    """The committed bench grades synthetic units the way the row reads."""

    def test_a_resistor_unit_passes_through_the_campaign(self):
        with TemporaryDirectory() as tmp:
            point, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v"))
            self.assertEqual(result.status, "ok", result.message)
            metrics = result.measurements
            self.assertAlmostEqual(metrics["env_margin_min"], 1 - 1500 / 1575, places=9)
            self.assertTrue(0.0 <= metrics["env_margin_at_v"] <= RAIL, "a resistor's margin is flat")
            self.assertAlmostEqual(metrics["r_eff_ohms"], 1500.0, places=6)
            self.assertAlmostEqual(metrics["r_0v_ohms"], 1500.0, places=9)
            self.assertAlmostEqual(metrics["t_attach_us"], 75 * math.log(3.0) / 1000, places=5)  # linear interpolation on the 1 ns grid
            # Idle J: 15 kOhm against the 1.5 kOhm branch, still 1.3 uV from settling.
            self.assertAlmostEqual(metrics["v_dp_idle"], 3.0, delta=2e-6)
            self.assertAlmostEqual(metrics["i_branch_idle"], 2.0e-4, delta=2e-10)
            self.assertAlmostEqual(metrics["i_static_dc"], I_STATIC, places=15)
            # From the transient, the same difference is only as good as the
            # settled D+ voltage: the DC sweep's value is the one to quote.
            self.assertAlmostEqual(metrics["i_static_idle"], I_STATIC, delta=2e-9)
            self.assertAlmostEqual(metrics["leak_off_max"], LEAK, places=15)
            self.assertAlmostEqual(metrics["backpower_33_3v6"], LEAK, places=15)
            self.assertAlmostEqual(metrics["ivdd_off_3v6"], 1e-11, places=15)
            self.assertEqual(evaluate("rpu-attach", metrics), [])
            self.assertTrue(campaign.die_verdicts([result])[0]["pass"])

    def test_a_current_limited_source_passes_near_idle_and_fails_the_sweep(self):
        with TemporaryDirectory() as tmp:
            _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", limit_a=1.5e-3))
            metrics = result.measurements
            self.assertEqual(result.status, "ok", "every measurement is present; the verdict is what fails")
            idle = branch(3.0, limit_a=1.5e-3)
            low, high = rpu.envelope_currents(RAIL, 3.0)
            self.assertTrue(low <= idle <= high, "near idle J the capped source is inside the envelope")
            self.assertLess(metrics["env_margin_min"], -0.2)
            self.assertLess(metrics["env_margin_at_v"], 1.0, "the failure is at a low D+ voltage")
            failures = {f["measurement"] for f in evaluate("rpu-attach", metrics)}
            self.assertEqual(failures, {"env_margin_min"})
            self.assertFalse(campaign.die_verdicts([result])[0]["pass"])

    def test_an_untrimmed_resistor_fails_at_the_resistor_corners(self):
        for ohms in (1350.0, 1650.0):
            with self.subTest(ohms=ohms), TemporaryDirectory() as tmp:
                _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", ohms=ohms))
                self.assertLess(result.measurements["env_margin_min"], 0.0)
                self.assertFalse(campaign.die_verdicts([result])[0]["pass"])

    def test_a_missing_waveform_or_print_fails_the_point(self):
        for drop in ("on.txt", "j.txt"):
            with self.subTest(missing=drop), TemporaryDirectory() as tmp:
                _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", drop=drop))
                self.assertEqual(result.status, "failed")
                self.assertIn("measurements missing", result.message)
                self.assertFalse(campaign.die_verdicts([result])[0]["pass"])
        with TemporaryDirectory() as tmp:
            _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", stdout_drop="m_st_off_sw_vds_abs_max"))
            self.assertEqual(result.status, "failed", "a lost report-only stress value is a failed point")
            self.assertIn("st_off_sw_vds_abs_max", result.message)

    def test_an_incomplete_disabled_sweep_is_refused(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            lines = (unit_dir / "off.txt").read_text().splitlines()[:-1]
            (unit_dir / "off.txt").write_text("\n".join(lines) + "\n")
            with self.assertRaisesRegex(MeasurementError, "incomplete disabled sweep"):
                extract_rpu_attach(unit_dir)


class AttachTimeTests(unittest.TestCase):
    def test_attach_time_is_measured_from_the_enable_edge(self):
        t = [0.0, 1000.0, 1500.0, 1600.0, 1700.0, 1800.0]
        dp = [0.0, 0.0, 0.0, 1.0, 3.0, 3.0]
        self.assertEqual(rpu.attach_time_us(t, dp, 1500.0), 0.15)
        with self.assertRaises(MeasurementError):
            rpu.attach_time_us(t, [3.0] * len(t), 1500.0)
        with self.assertRaises(MeasurementError):
            rpu.attach_time_us(t, [0.0, 0.0, 0.0, 1.0, 1.0, 1.0], 1500.0)

    def test_bench_enable_edge_matches_the_extractor(self):
        for name in ("rpu-attach", "rpu-cal"):
            text = (SIM_DIR / name / "testbench").glob("*.spice")
            match = re.search(r"^\.param t_en=([\d.]+)u", "\n".join(p.read_text() for p in text), re.M)
            if name == "rpu-attach":
                self.assertEqual(float(match.group(1)) * 1000.0, RPU_T_EN_NS)


if __name__ == "__main__":
    unittest.main()

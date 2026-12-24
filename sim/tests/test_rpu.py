"""Hermetic checks of the ATTACH verdict: envelope, calibration and die gate."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sg13g2 import rpu
from sg13g2.benches import RPU_T_EN_NS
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
    """The committed DUT and its benches stay wired to each other."""

    DUT = SIM_DIR.parent / "design" / "usb2_fs_rpu.spice"

    def test_every_subcircuit_parameter_is_used_inside_its_subcircuit(self):
        blocks, current = [], None
        for raw in self.DUT.read_text().splitlines():
            line = raw.split("*")[0].strip()
            if not line:
                continue
            fields = line.split()
            if fields[0].lower() == ".subckt":
                current = (fields[1], [f.split("=", 1)[0] for f in fields[2:] if "=" in f], [])
            elif fields[0].lower() == ".ends":
                blocks.append((*current[:2], " ".join(current[2])))
                current = None
            elif current is not None:
                current[2].append(line)
        self.assertEqual([name for name, _, _ in blocks], ["usb2_fs_rpu", "usb2_fs_rpu_lvlshev"])
        for name, params, body in blocks:
            for param in params:
                with self.subTest(subcircuit=name, parameter=param):
                    self.assertRegex(body, rf"(?<![\w.]){re.escape(param)}(?!\w)")

    def test_benches_instantiate_the_dut_pin_map(self):
        pins = re.search(r"^\.subckt usb2_fs_rpu (\S+ rpu_en t4 t3 t2 t1 t0 vdd33 vdd vss)", self.DUT.read_text(), re.M)
        self.assertIsNotNone(pins)
        for name in ("rpu-attach", "rpu-cal"):
            for fragment in (SIM_DIR / name / "testbench").glob("*.spice"):
                with self.subTest(fragment=fragment.name):
                    self.assertRegex(fragment.read_text(), r"(?m)^XDUT\s+\S+ rpu_en t4 t3 t2 t1 t0 vdd33 vdd 0 usb2_fs_rpu")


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

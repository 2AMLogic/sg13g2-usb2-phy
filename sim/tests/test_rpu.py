"""Hermetic checks of the ATTACH verdict: envelope, calibration and die gate."""
import math
import re
import sys
import unittest
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import CORNERS, PvtPoint
from harness.runner import PointResult
from harness.testbench import _logical_lines
from sg13g2 import campaign, rpu
from sg13g2.benches import RPU_T_EN_NS, evaluate, extract_rpu_attach, extract_rpu_cal
from sg13g2.corners import register_corners
from sg13g2.extract import MeasurementError, value_at

SIM_DIR = Path(__file__).resolve().parents[1]
#: The captured checks of the ATTACH grid and calibration benches.
ATTACH = campaign.load(SIM_DIR / "rpu-attach").checks
CAL = campaign.load(SIM_DIR / "rpu-cal").checks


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
    def test_die_requires_a_finite_margin_even_when_it_is_report_only(self):
        register_corners()
        point = PvtPoint(CORNERS["tt"], 25.0, RAIL)
        for margin in ({}, {"env_margin_min": float("nan")}):
            with self.subTest(margin=margin):
                row = PointResult(point, "ok", {**margin, "t_attach_us": 0.1})
                self.assertFalse(campaign.die_verdicts([row], {"t_attach_us": {"max": 2.5}})[0]["pass"])

    @staticmethod
    def graded_die(shift_by_temp_c: dict[float, float]):
        """One ``tt`` die at VDD33 3.3 V for the control that
        ``spec/target-spec.md`` (Mismatch) requires for fixed trim, graded by
        the gate that produces the recorded verdicts. Its branch is a resistor
        of 1500 ohms at code 16 and 20 ohms per code, moved by ``shift`` at
        that temperature; the envelope is 150 ohms wide, so seven codes pass
        at one temperature. Returns ``(held, margins, results)``: the code
        selected once at 25 C, the envelope margin of every code at every
        temperature, and the point results of the held code, as ``attach``
        hands them to :func:`campaign.die_verdicts`.
        """
        register_corners()
        resistance = {temp: [rpu.R_NOMINAL_OHMS + 20.0 * (code - 16) + shift for code in range(rpu.CODE_MAX + 1)]
                      for temp, shift in shift_by_temp_c.items()}
        margins = {temp: {code: rpu.envelope_margin(*sweep(RAIL, ohms), RAIL)[0] for code, ohms in enumerate(by_code)}
                   for temp, by_code in resistance.items()}
        held = rpu.select_code([RAIL / ohms for ohms in resistance[rpu.CAL_TEMP_C]]).code
        results = [PointResult(PvtPoint(CORNERS["tt"], temp, RAIL), "ok",
                               {"env_margin_min": margins[temp][held], "t_attach_us": 0.1}) for temp in resistance]
        return held, margins, results

    def test_codes_passing_per_temperature_but_none_overall_fail(self):
        held, margins, results = self.graded_die({-40.0: -120.0, 25.0: 0.0, 125.0: 120.0})
        inside = {temp: [code for code, value in by_code.items() if value >= 0.0] for temp, by_code in margins.items()}
        self.assertEqual(inside, {-40.0: list(range(19, 26)), 25.0: list(range(13, 20)), 125.0: list(range(7, 14))},
                         "codes pass at every temperature, a different band each time")
        self.assertEqual(set.intersection(*map(set, inside.values())), set(), "no single code passes the full sweep")
        self.assertEqual([temp for temp in margins if margins[temp][held] >= 0.0], [25.0], "the held code passes at 25 C only")
        self.assertFalse(campaign.die_verdicts(results, ATTACH)[0]["pass"])

    def test_a_code_held_over_every_point_passes(self):
        held, margins, results = self.graded_die({-40.0: -40.0, 25.0: 0.0, 125.0: 40.0})
        self.assertTrue(all(by_code[held] >= 0.0 for by_code in margins.values()), "the held code passes at every temperature")
        self.assertTrue(campaign.die_verdicts(results, ATTACH)[0]["pass"])


class NetlistTests(unittest.TestCase):
    """The committed DUT and its benches stay wired to each other (its
    subcircuit parameters are checked by tests/test_deck.py)."""

    DUT = SIM_DIR.parent / "design" / "usb2_fs_rpu.spice"

    def test_manifest_declares_the_reached_code_and_the_charge_check_transient(self):
        tb = campaign.load(SIM_DIR / "rpu-attach")
        self.assertEqual(tb.measure["code_reached"], "python:code_reached")
        self.assertEqual(tb.measure["leak_off_source_max"], "python:leak_off_source_max")
        self.assertIn("tran 0.5n 5.3u 0 0.5n", tb.analyses)
        self.assertIn(".param c_dp=300p", (SIM_DIR / "rpu-attach" / "testbench" / "tb_rpu_attach.spice").read_text())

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
LEAK = 1e-10          # into the DUT at a 3.6 V pad, through the body diode
LEAK_OUT = 2e-10      # out of the DUT at a 0 V pad: the switch's subthreshold current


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


VGS_ON, VGS_OFF = -RAIL, 0.01


def gate_drives(code: int, count: int) -> list[list[float]]:
    """Gate-source drive of trim switch 4 down to switch 0, held over ``count``
    points, for a die that reached ``code``."""
    return [[VGS_ON if code >> bit & 1 else VGS_OFF] * count for bit in range(4, -1, -1)]


def unit(unit_dir: Path, *, ohms: float = 1500.0, limit_a: float | None = None, drop: str = "",
         stdout_drop: str = "", code: int = 16, reached: int | None = None) -> Path:
    """One synthetic rpu-attach unit: the three waveform files the extractor
    reads and a stdout with every measurement the deck prints. ``code`` is
    the code the deck was given and ``reached`` the one its switches show."""
    unit_dir.mkdir(parents=True)
    on = [branch(dp, ohms, limit_a) for dp in ON_DP]
    # A dc sweep's scale is the swept source, the forced D+ voltage. ngspice
    # settles the code node a hair under its value (16 - 1.6e-11 V).
    wrdata(unit_dir / "on.txt", ON_DP, ON_DP, [RAIL] * len(ON_DP), [float(code) - 1.6e-11] * len(ON_DP),
           *gate_drives(code if reached is None else reached, len(ON_DP)),
           [-value for value in on], [-value - I_STATIC for value in on], [-I_STATIC] * len(ON_DP))
    # Disabled: the branch sources at a low pad and sinks at a high one.
    i_pad = [-LEAK_OUT + (LEAK_OUT + LEAK) * dp / OFF_DP[-1] for dp in OFF_DP]
    wrdata(unit_dir / "off.txt", OFF_DP, OFF_DP, i_pad, i_pad, [-1e-11] * 37)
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
            self.assertAlmostEqual(metrics["ivdd_static_dc"], I_STATIC, places=15)
            # From the transient, the same difference is only as good as the
            # settled D+ voltage: the DC sweep's value is the one to quote.
            self.assertAlmostEqual(metrics["i_static_idle"], I_STATIC, delta=2e-9)
            self.assertAlmostEqual(metrics["leak_off_max"], LEAK, places=15)
            self.assertAlmostEqual(metrics["leak_off_source_max"], LEAK_OUT, places=18)
            self.assertAlmostEqual(metrics["backpower_33_3v6"], LEAK, places=15)
            self.assertAlmostEqual(metrics["ivdd_off_3v6"], 1e-11, places=15)
            self.assertEqual(evaluate(ATTACH, metrics), [])
            self.assertTrue(campaign.die_verdicts([result], ATTACH)[0]["pass"])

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
            failures = {f["measurement"] for f in evaluate(ATTACH, metrics)}
            self.assertEqual(failures, {"env_margin_min"})
            self.assertFalse(campaign.die_verdicts([result], ATTACH)[0]["pass"])

    def test_an_untrimmed_resistor_fails_at_the_resistor_corners(self):
        for ohms in (1350.0, 1650.0):
            with self.subTest(ohms=ohms), TemporaryDirectory() as tmp:
                _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", ohms=ohms))
                self.assertLess(result.measurements["env_margin_min"], 0.0)
                self.assertFalse(campaign.die_verdicts([result], ATTACH)[0]["pass"])

    def test_a_point_whose_switches_reached_another_code_is_refused(self):
        # 24 of the 135 points of the first ATTACH grid were simulated one code
        # below the calibrated one: the bench must refuse to grade such a point.
        with TemporaryDirectory() as tmp:
            _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", reached=15))
            self.assertEqual(result.status, "failed")
            self.assertIn("trim setting reached is code 15, not code 16", result.message)
            self.assertNotIn("env_margin_min", result.measurements, "nothing of the point is graded")
            self.assertFalse(campaign.die_verdicts([result], ATTACH)[0]["pass"])

    def test_a_switch_that_changes_state_over_the_sweep_is_refused(self):
        with TemporaryDirectory() as tmp:
            unit_dir = unit(Path(tmp) / "unit")
            lines = (unit_dir / "on.txt").read_text().splitlines()
            for index, line in enumerate(lines):
                if line.startswith(f"{ON_DP[-1]:.10e} "):
                    lines[index] = line.replace(f" {VGS_ON:.10e} ", f" {VGS_OFF:.10e} ", 1)
            (unit_dir / "on.txt").write_text("\n".join(lines) + "\n")
            with self.assertRaisesRegex(MeasurementError, "trim switch 4 is neither on nor off"):
                extract_rpu_attach(unit_dir)

    def test_a_missing_waveform_or_print_fails_the_point(self):
        for drop in ("on.txt", "j.txt"):
            with self.subTest(missing=drop), TemporaryDirectory() as tmp:
                _, result = collected(unit(Path(tmp) / "units" / "tt_25c_3.30v", drop=drop))
                self.assertEqual(result.status, "failed")
                self.assertIn("measurements missing", result.message)
                self.assertFalse(campaign.die_verdicts([result], ATTACH)[0]["pass"])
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


class CalibrationBenchTests(unittest.TestCase):
    """The calibration extractor over a synthetic die, and its reached-code check."""

    def cal_unit(self, unit_dir: Path, step: float = 23e-6, *, reached_at_16: int = 16) -> Path:
        unit_dir.mkdir(parents=True)
        codes = list(range(32))
        currents = [1.8323e-3 + step * code for code in codes]        # 2.2003 mA at code 16
        reached = [reached_at_16 if code == 16 else code for code in codes]
        wrdata(unit_dir / "cal.txt", list(range(32)), codes, [RAIL] * 32,
               *[[VGS_ON if code >> bit & 1 else VGS_OFF for code in reached] for bit in range(4, -1, -1)],
               [-value for value in currents])
        for name, code, ohms in (("ext0.txt", 0, 1800.0), ("ext31.txt", 31, 1290.0)):
            wrdata(unit_dir / name, ON_DP, ON_DP, [RAIL] * len(ON_DP), *gate_drives(code, len(ON_DP)),
                   [(dp - RAIL) / ohms for dp in ON_DP])
        return unit_dir

    def test_the_nearest_code_is_selected_and_every_code_was_reached(self):
        with TemporaryDirectory() as tmp:
            metrics = extract_rpu_cal(self.cal_unit(Path(tmp) / "tt_25c_3.30v"))
        self.assertEqual(metrics["cal_code"], 16.0)
        self.assertAlmostEqual(metrics["cal_i_sel"], 2.2003e-3, places=10)
        self.assertAlmostEqual(metrics["cal_min_step_a"], 23e-6, places=12)
        self.assertEqual(metrics["cal_monotonic"], 1.0)
        self.assertAlmostEqual(metrics["r_code0_ohms"], 1800.0, places=3)
        self.assertAlmostEqual(metrics["r_code31_ohms"], 1290.0, places=3)
        self.assertLess(metrics["env_margin_code0"], 0.0)
        self.assertLess(metrics["env_margin_code31"], 0.0)
        self.assertEqual(evaluate(CAL, metrics), [])

    def test_a_code_read_at_another_setting_is_refused(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(MeasurementError, "code 16: trim setting reached is code 15"):
                extract_rpu_cal(self.cal_unit(Path(tmp) / "unit", reached_at_16=15))

    def test_a_non_monotonic_die_fails_the_monotonicity_check(self):
        with TemporaryDirectory() as tmp:
            metrics = extract_rpu_cal(self.cal_unit(Path(tmp) / "unit", step=-23e-6))
        self.assertEqual(metrics["cal_monotonic"], 0.0)
        self.assertIn("cal_min_step_a", {f["measurement"] for f in evaluate(CAL, metrics)})


class TrimDecodeTests(unittest.TestCase):
    """The bench's code decode, and the setting it is checked against."""

    def test_fixture_tables_decode_every_trim_code(self):
        for name in ("rpu-attach", "rpu-cal"):
            with self.subTest(bench=name):
                fixture = campaign.load(SIM_DIR / name).include_path.read_text()
                sources = [
                    card.lower().split(maxsplit=3)
                    for _, card in _logical_lines(fixture)
                    if re.match(r"bt\d+\b", card, re.IGNORECASE)
                ]
                self.assertCountEqual(
                    [source[0] for source in sources], [f"bt{bit}" for bit in range(5)]
                )
                for source, node, ground, expression in sources:
                    bit = int(source[2:])
                    with self.subTest(bit=bit):
                        self.assertEqual((node, ground), (f"t{bit}", "0"))
                        self.check_decode(expression, bit)

    def check_decode(self, expression, bit):
        match = re.fullmatch(
            r"v\s*=\s*\{\s*vdd_lv\s*\*\s*pwl\s*\(\s*"
            r"v\s*\(\s*code\s*\)\s*,([^()]+)\)\s*\}",
            expression.strip(),
        )
        self.assertIsNotNone(match, expression)
        values = [float(token) for token in match[1].split(",")]
        codes, levels = values[::2], values[1::2]
        self.assertEqual(len(codes), len(levels), "each PWL breakpoint needs a level")
        self.assertEqual((codes[0], codes[-1]), (0, 31))
        self.assertTrue(
            all(a < b for a, b in pairwise(codes)), "breakpoints must increase"
        )

        def decoded(code):
            # ngspice holds the first and last PWL levels outside the table.
            return value_at(codes, levels, min(max(code, codes[0]), codes[-1]))

        self.assertEqual(decoded(-5), 0)
        self.assertEqual(decoded(40), 1)
        for code in range(32):
            with self.subTest(code=code):
                expected = (code >> bit) & 1
                self.assertEqual(decoded(code), expected)
                # The operating point can settle just below the integer.
                self.assertAlmostEqual(decoded(code - 1.6e-11), expected, delta=1e-10)

    def test_benches_write_the_gate_drives(self):
        written = {"rpu-attach": ("wrdata on.txt v(dp) v(vdd33) v(code) vgs4 vgs3 vgs2 vgs1 vgs0 i(VSENSE2) i(V33) i(VDDLV)",),
                   "rpu-cal": ("wrdata cal.txt v(code) v(vdd33) vgs4 vgs3 vgs2 vgs1 vgs0 i(VSENSE2)",
                               "wrdata ext0.txt v(dp) v(vdd33) vgs4 vgs3 vgs2 vgs1 vgs0 i(VSENSE2)",
                               "wrdata ext31.txt v(dp) v(vdd33) vgs4 vgs3 vgs2 vgs1 vgs0 i(VSENSE2)")}
        for name, lines in written.items():
            analyses = campaign.load(SIM_DIR / name).analyses
            with self.subTest(bench=name):
                for line in lines:
                    self.assertIn(line, analyses)
                    index = analyses.index(line)
                    self.assertEqual([a[:7] for a in analyses[index - 5:index]], ["let vgs"] * 5,
                                     "the gate drives are computed on the plot the sweep left")

    def test_reached_code_reads_the_switches(self):
        self.assertEqual(rpu.reached_code(gate_drives(16, 3), RAIL), 16)
        self.assertEqual(rpu.reached_code(gate_drives(0, 1), RAIL), 0)
        self.assertEqual(rpu.reached_code(gate_drives(31, 67), RAIL), 31)
        with self.assertRaisesRegex(MeasurementError, "missing"):
            rpu.reached_code([[], [], [], [], []], RAIL)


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

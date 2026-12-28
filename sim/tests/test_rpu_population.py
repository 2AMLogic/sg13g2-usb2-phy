"""Hermetic checks of the ATTACH mismatch population: per-seed calibration,
held code, point set, same-draw check and seed verdict."""
import csv
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import math
import os
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import CORNERS, Corner, PvtPoint
from harness.pdk import Pdk
from harness.runner import PointResult
from sg13g2 import campaign, rpu_population as pop
from sg13g2.corners import register_corners
from sg13g2.deck import compose_deck, load
from tests.test_deck import PDK

SIM_DIR = Path(__file__).resolve().parents[1]
#: The captured checks of the population bench.
CHECKS = load(SIM_DIR / "rpu-mismatch").checks
TEMPS, SUPPLIES = [-40, 25, 125], [3.0, 3.3, 3.6]
NAMED = (125.0, 3.0)


def result(point, status="ok", **measurements):
    return PointResult(point=point, status=status, measurements=dict(measurements), missing=[], seconds=0.0,
                       deck="", log="", message="")


def cal_result(seed, status="ok", **measurements):
    name = f"tt_mm_s{seed}"
    corner = CORNERS.setdefault(name, Corner(name, ("mos_tt_mismatch",) * 3, "seed"))
    return result(PvtPoint(corner, 25.0, 3.3), status, **measurements)


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        register_corners()

    def test_each_seed_keeps_its_own_code(self):
        cal = pop.calibrations([cal_result(1, cal_code=25.0, cal_i_sel=2.2e-3, cal_min_step_a=2e-5),
                                cal_result(2, cal_code=26.0, cal_i_sel=2.21e-3, cal_min_step_a=2e-5)],
                               load(SIM_DIR / "rpu-cal").checks)
        self.assertEqual((cal[1]["code"], cal[2]["code"]), (25, 26))
        self.assertTrue(cal[1]["ok"] and cal[2]["ok"])

    def test_failed_and_non_monotonic_seeds_are_kept_not_raised(self):
        cal = pop.calibrations([cal_result(1, "failed"),
                                cal_result(2, cal_code=7.0, cal_i_sel=2.2e-3, cal_min_step_a=-1e-7)],
                               load(SIM_DIR / "rpu-cal").checks)
        self.assertEqual((cal[1]["code"], cal[1]["ok"]), (pop.NO_CODE, False))
        self.assertEqual((cal[2]["code"], cal[2]["ok"]), (7, False))


class PointTests(unittest.TestCase):
    def setUp(self):
        register_corners()

    def test_every_rail_and_temperature_with_distinct_ids(self):
        points, meta = pop.seed_points("ss_res_wcs", [5, 6], TEMPS, SUPPLIES)
        self.assertEqual(len(points), 2 * 3 * (3 + 2))
        self.assertEqual(len(meta), len(points))
        opposing = {(p.vdd, meta[p.corner_id][2]) for p in points if not meta[p.corner_id][1]}
        self.assertEqual(opposing, {(3.0, 1.32), (3.6, 1.08)})
        self.assertTrue(all(p.corner.sections == ("mos_ss_mismatch", "mos_ss_mismatch", "res_wcs_mismatch")
                            for p in points))

    def test_binding_point_is_the_least_margin_of_the_recorded_grid(self):
        die, temp, vdd33, margin = pop.binding_point("20261224-172951-e8c7630")
        self.assertEqual((die, temp, vdd33), ("ss_res_wcs", 125.0, 3.0))
        self.assertAlmostEqual(margin, 0.02381, places=5)


class VerdictTests(unittest.TestCase):
    def setUp(self):
        register_corners()
        self.points, self.meta = pop.seed_points("ss_res_wcs", [1, 2], TEMPS, SUPPLIES)
        self.cal = {seed: {"code": 25, "i_sel": 2.2e-3, "min_step": 2e-5, "ok": True} for seed in (1, 2)}

    def run_rows(self, change=None, *, control=False):
        results = [result(p, env_margin_min=0.02, t_attach_us=0.5, code_reached=25.0, i_anchor_a=2.2e-3)
                   for p in self.points]
        if change:
            change(results)
        pop.annotate(results, self.meta, self.cal)
        return pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=CHECKS, control=control)

    def of(self, results, seed, temp=25.0, vdd=3.3):
        return next(r for r in results if self.meta[r.point.corner_id][:2] == (seed, True)
                    and (r.point.temp_c, r.point.vdd) == (temp, vdd))

    def test_clean_population_passes_and_reports_the_named_condition(self):
        rows = self.run_rows(lambda rs: self.of(rs, 1, 125.0, 3.0).measurements.update(env_margin_min=0.011))
        self.assertEqual([r["pass"] for r in rows], [True, True])
        self.assertEqual((rows[0]["named_margin"], rows[0]["worst_margin"]), (0.011, 0.011))
        self.assertEqual(rows[0]["points"], 15)

    def test_one_bad_point_fails_only_its_seed(self):
        rows = self.run_rows(lambda rs: self.of(rs, 2, -40.0, 3.6).measurements.update(env_margin_min=-0.001))
        self.assertEqual([r["pass"] for r in rows], [True, False])

    def test_missing_and_refused_points_fail_and_stay_counted(self):
        def change(results):
            self.of(results, 1, -40.0).status = "failed"
            results.remove(self.of(results, 2, 125.0, 3.6))
        rows = self.run_rows(change)
        self.assertEqual(len(rows), 2)
        self.assertEqual([(r["pass"], r["points_failed"]) for r in rows], [(False, 1), (False, 1)])

    def test_missing_same_draw_anchor_fails_each_annotated_point_of_its_seed(self):
        def lose_anchor(results):
            self.of(results, 1).status = "failed"
        rows = self.run_rows(lose_anchor)
        self.assertEqual([(r["pass"], r["points_failed"], r["points_refused"]) for r in rows],
                         [(False, 15, 1), (True, 0, 0)])
        self.assertIn("same-draw", rows[0]["reason"])

    def test_failed_and_non_monotonic_calibration_fail(self):
        self.cal[1] = {"code": pop.NO_CODE, "i_sel": math.nan, "min_step": math.nan, "ok": False}
        self.cal[2] = {"code": 25, "i_sel": 2.2e-3, "min_step": -1e-7, "ok": False}
        rows = self.run_rows()
        self.assertIn("calibration failed", rows[0]["reason"])
        self.assertIn("not monotonic", rows[1]["reason"])
        self.assertEqual([r["pass"] for r in rows], [False, False])

    def test_different_draws_fail_the_same_draw_check(self):
        rows = self.run_rows(lambda rs: self.of(rs, 1).measurements.update(i_anchor_a=2.2066e-3))
        self.assertEqual([r["pass"] for r in rows], [False, True])
        self.assertIn("same-draw", rows[0]["reason"])

    def test_the_same_draw_limit_is_the_captured_draw_delta_rel_check(self):
        self.assertEqual(pop.draw_tolerance(CHECKS), 1e-4)
        results = [result(p, env_margin_min=0.02, t_attach_us=0.5, code_reached=25.0, i_anchor_a=2.2066e-3)
                   for p in self.points]
        pop.annotate(results, self.meta, self.cal)
        loosened = {**CHECKS, "draw_delta_rel": {"max": 1e-2}}
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=loosened)
        self.assertEqual([r["pass"] for r in rows], [True, True])

    def test_population_grades_annotated_metrics_except_in_the_fixed_code_control(self):
        self.cal[1]["min_step"] = 4e-5
        checks = {**CHECKS, "cal_min_step_a": {"min": 3e-5}}
        results = [result(p, env_margin_min=0.02, t_attach_us=0.5, code_reached=25.0, i_anchor_a=2.2e-3)
                   for p in self.points]
        pop.annotate(results, self.meta, self.cal)
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=checks)
        self.assertEqual([(r["pass"], r["points_failed"]) for r in rows], [(True, 0), (False, 15)])
        self.assertIn("cal_min_step_a", rows[1]["reason"])
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=checks, control=True)
        self.assertTrue(all(r["pass"] for r in rows))

    def test_seed_and_die_use_the_captured_envelope_bound(self):
        results = [result(p, env_margin_min=-0.01, t_attach_us=0.5, code_reached=25.0) for p in self.points]
        checks = {**pop.point_checks(CHECKS, control=True), "env_margin_min": {"min": -0.02}}
        for margin, passed in ((-0.01, True), (-0.03, False), (math.nan, False)):
            for r in results:
                r.measurements["env_margin_min"] = margin
            with self.subTest(margin=margin):
                dies = campaign.die_verdicts(results, checks)
                self.assertEqual({d["pass"] for d in dies}, {passed})
                rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2],
                                         checks={**CHECKS, **checks}, control=True)
                self.assertEqual([(r["pass"], r["points_failed"]) for r in rows],
                                 [(passed, 0 if passed else 15)] * 2)

    def test_fixed_code_control_fails_on_the_envelope_alone(self):
        self.cal = {s: {"code": 16, "i_sel": math.nan, "min_step": math.nan, "ok": False} for s in (1, 2)}
        results = [result(p, env_margin_min=-0.1, t_attach_us=0.5, code_reached=16.0) for p in self.points]
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=CHECKS, control=True)
        self.assertEqual([r["reason"] for r in rows], ["outside the envelope"] * 2)

    def test_the_control_grades_the_electrical_checks_it_is_given(self):
        applicable = pop.point_checks(CHECKS, control=True)
        self.assertEqual(set(campaign.graded_names(applicable)), {"env_margin_min", "t_attach_us"})
        self.cal = {s: {"code": 25, "i_sel": math.nan, "min_step": math.nan, "ok": False} for s in (1, 2)}
        results = [result(p, env_margin_min=0.02, t_attach_us=3.0, code_reached=25.0) for p in self.points]
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=CHECKS, control=True)
        self.assertEqual([r["reason"] for r in rows], ["attach limit"] * 2)
        self.assertEqual([r["points_failed"] for r in rows], [15, 15])
        loosened = {**CHECKS, "t_attach_us": {"max": 5.0}}
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=loosened, control=True)
        self.assertEqual([r["pass"] for r in rows], [True, True], "the attach time is graded at the given limit")
        for r in results:
            del r.measurements["t_attach_us"]
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=CHECKS, control=True)
        self.assertEqual([(r["pass"], r["points_failed"]) for r in rows], [(False, 15)] * 2)


class FlowTests(unittest.TestCase):
    """The calibration's code is what the graded run holds, per seed."""

    def run_flow(self, population, lost=(12,), after_cal=None):
        calls = []

        def execute(experiment, **kwargs):
            captured = load(campaign.SIM_DIR / experiment) if isinstance(experiment, str) else experiment
            experiment = captured.experiment
            calls.append((experiment, kwargs))
            if experiment == "rpu-cal":
                results = []
                for point in kwargs["points"]:
                    seed = kwargs["seeds"][point.corner_id]
                    ok = seed not in lost
                    results.append(result(point, "ok" if ok else "failed",
                                          **({"cal_code": float(seed), "cal_i_sel": 2.2e-3,
                                              "cal_min_step_a": 2e-5} if ok else {})))
                kwargs["annotate"](captured, results)
                if after_cal:
                    after_cal()
                return int(any(campaign.evaluate(captured.checks, r.measurements) for r in results)), None, results
            results = [result(p, env_margin_min=0.02, t_attach_us=0.5, i_anchor_a=2.2e-3,
                              code_reached=float(kwargs["point_params"][p.corner_id]["rpu_code"]))
                       for p in kwargs["points"]]
            kwargs["annotate"](captured, results)
            for name in ("cal_ok", "seed_ok"):
                calls.append((name, {kwargs["seeds"][r.point.corner_id]: r.measurements[name] for r in results}))
            if kwargs.get("result_notes"):
                calls.append(("notes", kwargs["result_notes"](captured, results)))
            with TemporaryDirectory() as tmp:
                kwargs["bundle_hook"](Path(tmp), results)
                with (Path(tmp) / "seeds.csv").open(newline="") as handle:
                    calls.append(("seeds.csv", list(csv.DictReader(handle))))
            return 0, None, results

        sheets = {"rppd": 260.0, "rhigh": 1360.0}
        with mock.patch.object(campaign, "execute", execute), mock.patch.object(campaign, "find_sg13g2_pdk"), \
                mock.patch.object(pop.sg_corners, "section_sheets", return_value=sheets), \
                mock.patch("builtins.print"):
            rc = pop.run_population(population, backend="batch", no_write=True)
        return rc, dict(calls)

    def test_resistor_settings_in_calibration_and_grading_decks(self):
        for enabled, nominal in ((1, False), (0, True), (0, False)):
            population = {"label": "test", "corner": "tt", "temp_c": 25, "vdd33": 3.3,
                          "count": 1, "first_seed": 11, "mm_en": enabled, "res_nominal_point": nominal}
            _, calls = self.run_flow(population)
            for experiment in ("rpu-cal", "rpu-mismatch"):
                with self.subTest(enabled=enabled, nominal=nominal, experiment=experiment):
                    call = calls[experiment]
                    point = call["points"][0]
                    tb = load(SIM_DIR / experiment)
                    deck = compose_deck(tb, PDK, point, seed=11, point_params=call["point_params"][point.corner_id],
                                        prelude=call["prelude"])
                    commands = [line.strip() for line in deck.splitlines()]
                    settings = commands[commands.index("reset") + 1:commands.index(tb.analyses[0])]
                    shifts, overrides = [], []
                    for resistor in ("xrb", "xr0t", "xr1", "xr2", "xr3", "xr4"):
                        device = f"n.xdut.{resistor}.nr1"
                        for param in ("nsmm_rsh", "nsmm_w", "nsmm_l"):
                            shifts.append(f"alter {device} {param} = @{device}[{param}] - 1")
                            if not enabled:
                                overrides.append(f"alter {device} {param}={0 if nominal else 1}")
                    self.assertCountEqual(settings[:len(shifts)], shifts)
                    self.assertCountEqual(settings[len(shifts):], overrides)

    def test_code_is_held_per_seed_and_a_lost_calibration_stays_in(self):
        rc, calls = self.run_flow({"label": "t", "corner": "tt", "temp_c": 25, "vdd33": 3.3,
                                   "count": 3, "first_seed": 11})
        self.assertEqual(rc, 1)
        grade = calls["rpu-mismatch"]
        codes = {}
        for cid, params in grade["point_params"].items():
            codes.setdefault(params["mc_seed"], set()).add(params["rpu_code"])
            self.assertEqual(grade["seeds"][cid], params["mc_seed"])
        self.assertEqual(codes, {11: {11}, 12: {pop.NO_CODE}, 13: {13}})
        self.assertEqual([row["pass"] for row in calls["seeds.csv"]], ["True", "False", "True"])
        cal = calls["rpu-cal"]
        self.assertEqual(sorted(cal["seeds"].values()), [11, 12, 13])
        self.assertEqual({(p.temp_c, p.vdd) for p in cal["points"]}, {(25.0, 3.3)})
        self.assertEqual(calls["seed_ok"], {11: 1.0, 12: 0.0, 13: 1.0})
        self.assertTrue(any("Same-draw check" in line and "(limit 0.0001)" in line for line in calls["notes"]), calls["notes"])

    def test_failed_captured_calibration_fails_its_seed(self):
        population = {"label": "t", "corner": "tt", "temp_c": 25, "vdd33": 3.3, "count": 1, "first_seed": 11}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for experiment in ("rpu-cal", "rpu-mismatch"):
                shutil.copytree(SIM_DIR / experiment / "testbench", root / experiment / "testbench")
            path = root / "rpu-cal/testbench/tb.json"
            original = path.read_text()
            manifest = json.loads(original)
            manifest["checks"]["cal_min_step_a"]["min"] = 3e-5
            path.write_text(json.dumps(manifest))
            with mock.patch.object(campaign, "SIM_DIR", root):
                rc, calls = self.run_flow(population, lost=(), after_cal=lambda: path.write_text(original))
        self.assertEqual(rc, 1)
        self.assertEqual(calls["cal_ok"], {11: 0.0})
        self.assertEqual(calls["seed_ok"], {11: 0.0})
        row, = calls["seeds.csv"]
        self.assertEqual((row["seed"], row["pass"], row["code"], row["monotonic"]), ("11", "False", "11", "True"))

    def test_variation_note_uses_the_graded_runs_threshold(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for experiment in ("rpu-cal", "rpu-mismatch"):
                shutil.copytree(SIM_DIR / experiment / "testbench", root / experiment / "testbench")
            path = root / "rpu-mismatch/testbench/tb.json"
            manifest = json.loads(path.read_text())
            manifest["checks"]["draw_delta_rel"]["max"] = 0.02
            with mock.patch.object(campaign, "SIM_DIR", root):
                _, calls = self.run_flow({"label": "vary", "corner": "tt", "temp_c": 25, "vdd33": 3.3,
                                          "count": 2, "first_seed": 11, "require_variation": True},
                                         lost=(), after_cal=lambda: path.write_text(json.dumps(manifest)))
        notes = calls["rpu-mismatch"]["notes"] + calls["notes"]
        self.assertTrue(any("more than 0.02 relative" in note for note in notes), notes)
        self.assertTrue(any("limit 0.02" in note for note in notes), notes)

    def test_a_population_with_no_calibration_is_still_graded(self):
        rc, calls = self.run_flow({"label": "t", "corner": "tt", "temp_c": 25, "vdd33": 3.3,
                                   "count": 2, "first_seed": 11}, lost=(11, 12))
        self.assertEqual(rc, 1)
        self.assertEqual([(row["seed"], row["pass"]) for row in calls["seeds.csv"]],
                         [("11", "False"), ("12", "False")])

    def test_temperatures_cannot_be_narrowed(self):
        with self.assertRaises(campaign.CampaignError):
            self.run_flow({"label": "t", "corner": "tt", "temp_c": 25, "vdd33": 3.3, "count": 1,
                           "first_seed": 11, "temps_c": [25]})


class RecordedPopulationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for experiment in ("rpu-cal", "rpu-mismatch"):
            shutil.copytree(SIM_DIR / experiment / "testbench", self.root / experiment / "testbench")

    def set_checks(self, experiment, **changes):
        path = self.root / experiment / "testbench/tb.json"
        manifest = json.loads(path.read_text())
        manifest["checks"].update(changes)
        path.write_text(json.dumps(manifest))

    def run_population(self, *, fixed_code=None, vary=False, step=2e-5, margin=0.02, attach_us=0.5):
        # Two identical draws, each with a calibration and all 15 graded points.
        population = {"label": "test", "corner": "tt", "temp_c": 25, "vdd33": 3.3,
                      "count": 2, "first_seed": 1, "require_variation": vary}
        cal = dict.fromkeys(load(self.root / "rpu-cal").measure, 0.0)
        cal.update(cal_code=16.0, cal_min_step_a=step, cal_monotonic=float(step > 0), cal_i_sel=0.0022)
        measured = {name: 0.0 for name in load(self.root / "rpu-mismatch").measure if name not in pop.DERIVED}
        measured.update(code_reached=16.0, i_anchor_a=0.0022, env_margin_min=margin, t_attach_us=attach_us)
        pdk = Pdk("sg13g2", self.root, "ihp-sg13g2", "test", "models.lib")

        def submit(request, backend, outdir, *args, **kwargs):
            units = [{"id": deck["id"], "status": "pass"} for deck in json.loads(request.read_text())["decks"]]
            for unit in units:
                (outdir / unit["id"]).mkdir(parents=True)
            return {"units": units}

        with mock.patch.object(campaign, "SIM_DIR", self.root), \
                mock.patch.dict(campaign.EXTRACTORS, {"rpu-mismatch": lambda _: measured.copy(),
                                                      "rpu-cal": lambda _: cal.copy()}), \
                mock.patch.object(campaign, "find_sg13g2_pdk", return_value=pdk), \
                mock.patch.object(pop.sg_corners, "section_sheets", return_value={"rppd": 260., "rhigh": 1360.}), \
                mock.patch.object(campaign, "ngspice_version", return_value="ngspice-47"), \
                mock.patch.object(campaign, "run_klt", submit), mock.patch.object(campaign, "MAX_INLINE_POINTS", 1), \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return pop.run_population(population, backend="local", fixed_code=fixed_code, allow_toolchain_drift=True)

    def evidence(self):
        experiment = self.root / "rpu-mismatch"
        record, = (experiment / "records").glob("*.md")
        bundle = experiment / "corners" / record.stem
        with (bundle / "seeds.csv").open() as handle:
            seeds = list(csv.DictReader(handle))
        with (bundle / "metrics.csv").open() as handle:
            points = list(csv.DictReader(handle))
        self.assertEqual((len(seeds), len(points)), (2, 2 * len(pop.REQUIRED_POINTS)))
        return record.read_text(), seeds, points

    def test_fixed_code_csv_agrees_with_the_seed_and_record(self):
        self.set_checks("rpu-mismatch", draw_delta_rel={"description": "calibrated runs only"}, seed_ok={"min": 0.5})
        self.assertEqual(self.run_population(fixed_code=16), 0)
        record, seeds, rows = self.evidence()
        self.assertIn("**Status**: pass", record)
        self.assertEqual({s["pass"] for s in seeds}, {"True"})
        self.assertEqual({(r["verdict"], r["seed_ok"], r["cal_ok"], r["draw_delta_rel"]) for r in rows},
                         {("pass", "1.0", "", "")})

    def test_population_rejects_a_seed_check_that_cannot_carry_its_verdict(self):
        for spec in ({"description": "report only"}, {"min": 0}, {"min": 2}, {"max": 0}):
            with self.subTest(spec=spec):
                self.set_checks("rpu-mismatch", seed_ok=spec)
                with self.assertRaisesRegex(campaign.CampaignError, "seed_ok"):
                    self.run_population(vary=True)
                self.assertFalse((self.root / "rpu-mismatch/corners").exists())

    def test_fixed_code_requires_electrical_bounds(self):
        self.set_checks("rpu-mismatch", env_margin_min={"description": "report only"},
                        t_attach_us={"description": "report only"})
        with self.assertRaisesRegex(campaign.CampaignError, "env_margin_min|t_attach_us"):
            self.run_population(fixed_code=16, margin=-0.4, attach_us=10.0)
        self.assertFalse((self.root / "rpu-mismatch/corners").exists())

    def test_calibrated_population_requires_a_same_draw_ceiling(self):
        self.set_checks("rpu-mismatch", draw_delta_rel={"description": "report only"})
        with self.assertRaisesRegex(campaign.CampaignError, "draw_delta_rel"):
            self.run_population()
        self.assertFalse((self.root / "rpu-mismatch/corners").exists())

    def test_zero_step_fails_every_point_even_when_the_captured_minimum_is_zero(self):
        self.set_checks("rpu-cal", cal_min_step_a={"min": 0.0})
        self.assertEqual(self.run_population(step=0.0), 1)
        record, seeds, rows = self.evidence()
        self.assertIn("**Status**: fail", record)
        self.assertEqual({(s["pass"], s["monotonic"]) for s in seeds}, {("False", "False")})
        self.assertEqual({(r["verdict"], r["cal_ok"], r["seed_ok"]) for r in rows}, {("fail", "0.0", "0.0")})

    def test_identical_draws_fail_every_point_when_variation_is_required(self):
        self.assertEqual(self.run_population(vary=True), 1)
        record, seeds, rows = self.evidence()
        self.assertIn("**Status**: fail", record)
        self.assertEqual({s["pass"] for s in seeds}, {"False"})
        self.assertTrue(all("no measurable variation" in s["reason"] for s in seeds))
        self.assertEqual({(r["verdict"], r["seed_ok"]) for r in rows}, {("fail", "0.0")})


class GradingGuardTests(unittest.TestCase):
    setUp = VerdictTests.setUp
    run_rows = VerdictTests.run_rows
    of = VerdictTests.of

    def test_a_changed_code_fails_the_seed(self):
        rows = self.run_rows(lambda rs: self.of(rs, 1, 125.0, 3.0).measurements.update(code_reached=26.0))
        self.assertEqual([r["pass"] for r in rows], [False, True])
        self.assertIn("another code", rows[0]["reason"])
        self.assertEqual((rows[0]["points_failed"], rows[0]["points_refused"]), (1, 0))

    def test_points_never_submitted_fail(self):
        self.points = [p for p in self.points if p.temp_c == 25.0]
        rows = self.run_rows()
        self.assertEqual([(r["pass"], r["points"], r["points_refused"]) for r in rows], [(False, 15, 10)] * 2)

    def test_electrical_failures_are_counted(self):
        def change(results):
            for r in results:
                r.measurements["env_margin_min"] = -0.1
        rows = self.run_rows(change)
        self.assertEqual([(r["points_failed"], r["points_refused"]) for r in rows], [(15, 0)] * 2)

    def check_rows(self, currents, margin=0.02, code=25):
        results = [result(p, env_margin_min=0.02, t_attach_us=0.5, code_reached=25.0,
                          i_anchor_a=currents[self.meta[p.corner_id][0]]) for p in self.points]
        return pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=CHECKS, control=True,
                                 reference=(margin, code), require_variation=True)

    def test_parameter_check_compares_grid_and_requires_variation(self):
        distinct, same = {1: 2.2e-3, 2: 2.21e-3}, {1: 2.2e-3, 2: 2.2e-3}
        self.assertEqual([r["pass"] for r in self.check_rows(distinct)], [True, True])
        for rows in (self.check_rows(same), self.check_rows(distinct, margin=0.04762),
                     self.check_rows(distinct, code=26)):
            self.assertEqual([r["pass"] for r in rows], [False, False])

    def test_grid_reference_is_the_recorded_point(self):
        margin, code = pop.grid_point("20261224-172951-e8c7630", "ss_res_wcs", 125.0, 3.0)
        self.assertEqual(code, 25)
        self.assertAlmostEqual(margin, 0.02381, places=5)


class FleetLossTests(unittest.TestCase):
    def test_fleet_losses_are_told_apart_from_failed_simulations(self):
        units = [{"id": "a", "status": "pass"},
                 {"id": "b", "status": "error", "diagnostics": [{"code": "lost_shard"}]},
                 {"id": "c", "status": "error", "diagnostics": [{"code": "batch_job_interrupted"}]},
                 {"id": "d", "status": "error", "diagnostics": [{"code": "ngspice_error"}]}]
        self.assertEqual(campaign.lost_units(units), ["b: lost_shard", "c: batch_job_interrupted"])


class FixtureTests(unittest.TestCase):
    FRAGMENT = "tb_rpu_attach.spice"

    def test_graded_fixture_is_the_grid_fixture(self):
        link = SIM_DIR / "rpu-mismatch" / "testbench" / self.FRAGMENT
        self.assertTrue(link.is_symlink(), "the mismatch bench must share, not copy, the grid fixture")
        self.assertEqual(os.readlink(link), f"../../rpu-attach/testbench/{self.FRAGMENT}")
        grid, mm = load(SIM_DIR / "rpu-attach"), load(SIM_DIR / "rpu-mismatch")
        self.assertEqual(grid.captured_netlist(), mm.captured_netlist())
        self.assertEqual(mm.params, grid.params)
        for name in ("env_margin_min", "t_attach_us"):
            self.assertEqual({k: mm.checks[name].get(k) for k in ("min", "max")},
                             {k: grid.checks[name].get(k) for k in ("min", "max")})
        for command in ("dc VDP 0 3.6 0.05", "tran 0.5n 5.3u 0 0.5n"):
            self.assertIn(command, mm.analyses)


if __name__ == "__main__":
    unittest.main()

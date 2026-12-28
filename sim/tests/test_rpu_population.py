"""Hermetic checks of the ATTACH mismatch population: per-seed calibration,
held code, point set, same-draw check and seed verdict."""
import csv
import math
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import CORNERS, Corner, PvtPoint
from harness.runner import PointResult
from sg13g2 import campaign, rpu_population as pop
from sg13g2.corners import register_corners
from sg13g2.deck import RPU_DUT, load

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
                                cal_result(2, cal_code=26.0, cal_i_sel=2.21e-3, cal_min_step_a=2e-5)])
        self.assertEqual((cal[1]["code"], cal[2]["code"]), (25, 26))
        self.assertTrue(cal[1]["ok"] and cal[2]["ok"])

    def test_failed_and_non_monotonic_seeds_are_kept_not_raised(self):
        cal = pop.calibrations([cal_result(1, "failed"),
                                cal_result(2, cal_code=7.0, cal_i_sel=2.2e-3, cal_min_step_a=-1e-7)])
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
            self.of(results, 1).status = "failed"
            results.remove(self.of(results, 2, 125.0, 3.6))
        rows = self.run_rows(change)
        self.assertEqual(len(rows), 2)
        self.assertEqual([(r["pass"], r["points_failed"]) for r in rows], [(False, 1), (False, 1)])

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

    def test_fixed_code_control_fails_on_the_envelope_alone(self):
        self.cal = {s: {"code": 16, "i_sel": math.nan, "min_step": math.nan, "ok": False} for s in (1, 2)}
        results = [result(p, env_margin_min=-0.1, t_attach_us=0.5, code_reached=16.0) for p in self.points]
        rows = pop.seed_verdicts(results, self.meta, self.cal, NAMED, [1, 2], checks=CHECKS, control=True)
        self.assertEqual([r["reason"] for r in rows], ["outside the envelope"] * 2)

    def test_the_control_grades_the_electrical_checks_it_is_given(self):
        self.assertEqual(set(pop.point_checks(CHECKS)), {"env_margin_min", "t_attach_us"})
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

    def run_flow(self, population, lost=(12,)):
        calls = []

        def execute(experiment, **kwargs):
            calls.append((experiment, kwargs))
            if experiment == "rpu-cal":
                results = []
                for point in kwargs["points"]:
                    seed = kwargs["seeds"][point.corner_id]
                    ok = seed not in lost
                    results.append(result(point, "ok" if ok else "failed",
                                          **({"cal_code": float(seed), "cal_i_sel": 2.2e-3,
                                              "cal_min_step_a": 2e-5} if ok else {})))
                return 0, None, results
            results = [result(p, env_margin_min=0.02, t_attach_us=0.5, i_anchor_a=2.2e-3,
                              code_reached=float(kwargs["point_params"][p.corner_id]["rpu_code"]))
                       for p in kwargs["points"]]
            captured = load(SIM_DIR / experiment)
            kwargs["annotate"](captured, results)
            calls.append(("seed_ok", {kwargs["seeds"][r.point.corner_id]: r.measurements["seed_ok"]
                                      for r in results}))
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

    def test_nominal_point_covers_every_dut_resistor(self):
        lines = pop.resistor_nominal_prelude(RPU_DUT.read_text())
        self.assertEqual(len(lines), 6 * 3)
        self.assertIn("alter n.xdut.xr0t.nr1 nsmm_rsh=0", lines)


if __name__ == "__main__":
    unittest.main()

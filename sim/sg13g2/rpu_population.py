"""ATTACH mismatch populations: calibrate every seed, hold its code, grade it.

``spec/target-spec.md`` ("Mismatch") asks for seeded trials of the switched
D+ pull-up in which each seed gets one trim code at the declared calibration
condition and keeps that code, its MOS/resistor corner and its device draws
through the whole supply, temperature and D+ sweep. This module runs that:

1. ``rpu-cal`` at 25 C, 3.3 V / 1.2 V, D+ 0 V, one deck per seed;
2. ``rpu-mismatch`` (the graded states of ``rpu-attach``) with the seed's
   code held, at every temperature and supply pair of the population's corner,
   opposing rail extremes included;
3. one verdict per seed, written to ``seeds.csv`` beside the record.

The draws of a deck follow from its seed (``setseed`` + ``reset``). The two
runs use different testbench fragments, so every seed is checked: the branch
current at the held code, 25 C / 3.3 V / D+ 0 V, must be the same in both.

A seed whose calibration fails or is not monotonic, that lacks a graded
point of the required set, or that reaches another code than its own, is a
fail: it stays in the population and nothing is aborted. The verdict is put on
every point of the seed (``seed_ok``), so the record fails with it. The calibration
and the annotated points are each graded against their own captured manifest.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from harness.corners import CORNERS, Corner, PvtPoint, resolve_corners, supply_points
from harness.pdk import PdkNotFound
from sg13g2 import campaign
from sg13g2 import corners as sg_corners
from sg13g2.benches import evaluate
from sg13g2.deck import RPU_DUT, load
from sg13g2.rpu import CAL_TEMP_C, CAL_VDD33_V, CODE_MAX, monotonic_step

EXPERIMENT = "rpu-mismatch"
#: Measurements available only with a per-seed calibration.
CALIBRATION_METRICS = ("cal_code", "cal_min_step_a", "cal_ok", "draw_delta_rel")
#: Metrics added after collection, from the calibration and across points.
DERIVED = (*CALIBRATION_METRICS, "seed_ok")
#: A code that no switch setting reaches: the extractor refuses every point of
#: a seed that has no calibrated code, so it is counted and never graded.
NO_CODE = -1
UNITS_PER_JOB = 600
#: The temperatures a seed is graded at. With the mandated and opposing rail
#: pairs they are the coverage a seed needs, whatever points were submitted.
TEMPS_C = (-40.0, 25.0, 125.0)
#: ``(temp, VDD33, forced VDD or None)`` of every point a seed needs.
REQUIRED_POINTS = frozenset(
    (temp, vdd33, override)
    for temp in TEMPS_C
    for vdd33, override in [*((v33, None) for v33, _ in sg_corners.RAIL_PAIRS_V), *sg_corners.OPPOSING_RAILS_V]
)
#: Parameter check: largest difference (fraction of nominal current) between
#: the margin at the named condition and the recorded grid's, at the same code.
GRID_MARGIN_TOLERANCE = 1e-4
SEED_FIELDS = (
    "seed", "pass", "reason", "code", "code_reached", "cal_i_sel_a", "cal_min_step_a", "monotonic",
    "draw_delta_rel", "i_anchor_a", "points", "points_ok", "points_failed", "points_refused", "worst_margin",
    "worst_point", "named_margin", "t_attach_us_max",
)


def binding_point(record_id: str) -> tuple[str, float, float, float]:
    """``(die, temp, vdd33, margin)`` of the least envelope margin of a recorded
    ``rpu-attach`` grid (its ``metrics.csv``)."""
    path = campaign.SIM_DIR / campaign.ATTACH_GRID_EXPERIMENT / campaign.EVIDENCE_DIR / record_id / "metrics.csv"
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or any(row["status"] != "ok" for row in rows):
        raise campaign.CampaignError(f"{record_id}: binding selection needs a completed grid")
    row = min(rows, key=lambda r: float(r["env_margin_min"]))
    die, temp, vdd33 = row["corner_id"].rsplit("_", 2)
    return die, float(temp.rstrip("c")), float(vdd33.rstrip("v")), float(row["env_margin_min"])


def grid_point(record_id: str, die: str, temp: float, vdd33: float) -> tuple[float, int]:
    """``(envelope margin, code)`` of one point of a recorded ``rpu-attach`` grid."""
    path = campaign.SIM_DIR / campaign.ATTACH_GRID_EXPERIMENT / campaign.EVIDENCE_DIR / record_id / "metrics.csv"
    wanted = f"{die}_{temp:g}c_{vdd33:.2f}v"
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            if row["corner_id"] == wanted and row["status"] == "ok":
                return float(row["env_margin_min"]), int(float(row["code_reached"]))
    raise campaign.CampaignError(f"{record_id}: no completed grid point {wanted}")


def resistor_nominal_prelude(netlist: str, subckt: str = "usb2_fs_rpu") -> tuple[str, ...]:
    """Control lines that put every ``rppd`` of the DUT at its nominal point.

    The PDK's mismatch subcircuit draws ``nsmm_* = gauss(1, 1, ...)``, centred
    on one standard deviation, and with ``mm_ok=0`` returns exactly 1 while the
    r3_cmc mismatch switch stays on. So ``mm_en=0`` on a ``*_mismatch`` section
    is *not* the resistor of the plain section; zeroing the three deviation
    counts is. The parameter check uses this; the populations run the model as
    the PDK ships it.
    """
    body = re.search(rf"^\.subckt\s+{subckt}\s.*?^\.ends", netlist, re.M | re.S | re.I)
    names = re.findall(r"^(X\w+)\s[^\n]*?\srppd\s", body.group(0), re.M | re.I) if body else []
    if not names:
        raise campaign.CampaignError(f"no rppd instance found in subcircuit {subckt}")
    return tuple(f"alter n.xdut.{name.lower()}.nr1 nsmm_{what}=0" for name in names for what in ("rsh", "w", "l"))


def seed_points(die: str, seeds, temps, supplies, *, opposing: bool = True):
    """The graded points of every seed and the parameters that differ per point.

    Returns ``(points, meta)``; ``meta[corner_id]`` is ``(seed, paired, vdd_lv
    override or None)``. An opposing-rail point gets a corner name of its own
    so that its id stays distinct from the paired point of the same VDD33.
    """
    mm = sg_corners.mismatch_corner(resolve_corners([die])[0])
    points, meta = [], {}
    for seed in seeds:
        rails = [(vdd33, None) for vdd33 in supplies]
        if opposing:
            rails += [(vdd33, vdd) for vdd33, vdd in sg_corners.OPPOSING_RAILS_V if vdd33 in supplies]
        for vdd33, override in rails:
            name = f"{mm.name}_s{seed}" + ("" if override is None else "_x")
            corner = CORNERS.setdefault(name, Corner(name, mm.sections, f"seed {seed}"))
            for temp in temps:
                point = PvtPoint(corner, float(temp), float(vdd33))
                points.append(point)
                meta[point.corner_id] = (seed, override is None, override)
    return points, meta


def calibrations(results, checks: dict) -> dict[int, dict]:
    """Per-seed calibration findings from the ``rpu-cal`` point results.

    A seed whose unit failed or derived no code has ``code`` :data:`NO_CODE`.
    """
    found = {}
    for result in results:
        seed = int(result.point.corner.name.rsplit("_s", 1)[1])
        values = result.measurements
        if result.status != "ok" or "cal_code" not in values:
            found[seed] = {"code": NO_CODE, "i_sel": math.nan, "min_step": math.nan, "ok": False}
            continue
        step = values.get("cal_min_step_a", math.nan)
        found[seed] = {"code": int(values["cal_code"]), "i_sel": values.get("cal_i_sel", math.nan),
                       "min_step": step, "ok": monotonic_step(step) and not evaluate(checks, values)}
    return found


def annotate(results, meta, cal: dict[int, dict]) -> None:
    """Add the calibration and same-draw metrics to every completed point."""
    anchors = {}
    for result in results:
        seed, paired, _ = meta[result.point.corner_id]
        if (paired and result.status == "ok" and result.point.temp_c == CAL_TEMP_C
                and result.point.vdd == CAL_VDD33_V):
            current, expected = result.measurements.get("i_anchor_a", math.nan), cal[seed]["i_sel"]
            if math.isfinite(expected) and expected and math.isfinite(current):
                anchors[seed] = abs(current - expected) / abs(expected)
    for result in results:
        seed = meta[result.point.corner_id][0]
        if result.status != "ok":
            continue
        found = cal[seed]
        result.measurements["cal_code"] = float(found["code"])
        if math.isfinite(found["min_step"]):
            result.measurements["cal_min_step_a"] = found["min_step"]
        result.measurements["cal_ok"] = 1.0 if found["ok"] else 0.0
        if seed in anchors:
            result.measurements["draw_delta_rel"] = anchors[seed]


def point_checks(checks: dict, *, control: bool = False) -> dict:
    """Checks applicable after annotation. The seed verdict is the output of
    this grade. A fixed-code control also has no calibration or same-draw data."""
    excluded = DERIVED if control else ("seed_ok",)
    return {name: spec for name, spec in checks.items() if name not in excluded}


def draw_tolerance(checks: dict, *, require_variation: bool = False) -> float | None:
    """The same-draw ceiling, also used to distinguish draws in the parameter check."""
    tolerance = checks.get("draw_delta_rel", {}).get("max")
    if require_variation and tolerance is None:
        raise campaign.CampaignError("draw variation requires a draw_delta_rel maximum in the population checks")
    return tolerance


def validate_population_checks(checks: dict, *, control: bool, require_variation: bool) -> float | None:
    """Check the gates for this mode and return the captured relative tolerance."""
    for name, bound in (("env_margin_min", "min"), ("t_attach_us", "max")):
        if bound not in checks.get(name, {}):
            raise campaign.CampaignError(f"population qualification requires checks.{name}.{bound}")
    tolerance = draw_tolerance(checks, require_variation=require_variation)
    if (not control or require_variation) and (tolerance is None or tolerance < 0):
        raise campaign.CampaignError("comparing device draws requires a nonnegative draw_delta_rel maximum")
    # A failed seed must fail its points and record, including for failures
    # that are visible only across points (coverage, held code or variation).
    gate = {"seed_ok": checks.get("seed_ok", {})}
    if not evaluate(gate, {"seed_ok": 0.0}) or evaluate(gate, {"seed_ok": 1.0}):
        raise campaign.CampaignError("the seed_ok check must reject 0 and accept 1")
    return tolerance


def seed_verdicts(results, meta, cal: dict[int, dict], named: tuple[float, float], seeds, *,
                  checks: dict, control: bool = False, reference: tuple[float, int] | None = None,
                  require_variation: bool = False) -> list[dict]:
    """One row per seed of the population, in ``seeds`` order.

    Every seed needs :data:`REQUIRED_POINTS`, so a point that was never
    submitted or has no result is a fail, never a smaller population. Each
    completed, annotated point is graded against its applicable captured
    checks (:func:`point_checks`). ``control`` (a fixed code, no calibration)
    grades the electrical limits alone. The parameter check passes
    ``reference``, the recorded grid's ``(margin, code)`` at the named
    condition, and ``require_variation``: the seeds' branch currents at the
    calibration condition must differ.
    """
    by_seed: dict[int, dict] = {}
    for result in results:
        seed, paired, override = meta[result.point.corner_id]
        key = (float(result.point.temp_c), float(result.point.vdd), None if paired else override)
        by_seed.setdefault(seed, {})[key] = result
    anchors = {}
    for seed in seeds:
        anchor = by_seed.get(seed, {}).get((CAL_TEMP_C, CAL_VDD33_V, None))
        anchors[seed] = (anchor.measurements.get("i_anchor_a", math.nan)
                         if anchor is not None and anchor.status == "ok" else math.nan)
    applicable = point_checks(checks, control=control)
    tolerance = validate_population_checks(checks, control=control, require_variation=require_variation)
    rows = []
    for seed in seeds:
        found = cal[seed]
        points = [result for key, result in by_seed.get(seed, {}).items() if key in REQUIRED_POINTS]
        ok = [r for r in points if r.status == "ok"]
        margins = [(r.measurements["env_margin_min"], r.point.corner_id) for r in ok
                   if math.isfinite(r.measurements.get("env_margin_min", math.nan))]
        worst, worst_id = min(margins) if margins else (math.nan, "")
        named_margin = next((r.measurements.get("env_margin_min", math.nan) for r in ok
                             if meta[r.point.corner_id][1] and (r.point.temp_c, r.point.vdd) == named), math.nan)
        delta = next((r.measurements["draw_delta_rel"] for r in ok if "draw_delta_rel" in r.measurements), math.nan)
        times = [r.measurements["t_attach_us"] for r in ok if "t_attach_us" in r.measurements]
        reached = sorted({int(r.measurements["code_reached"]) for r in ok if "code_reached" in r.measurements})
        wrong_code = 0
        failed_metrics = set()
        passing = 0
        for result in ok:
            failures = {f["measurement"] for f in evaluate(applicable, result.measurements)}
            if not math.isfinite(result.measurements.get("env_margin_min", math.nan)):
                failures.add("env_margin_min")
            failed_metrics.update(failures)
            if result.measurements.get("code_reached") != found["code"]:
                wrong_code += 1
            elif not failures:
                passing += 1
        refused = len(REQUIRED_POINTS) - len(ok)
        reasons = []
        monotonic = monotonic_step(found["min_step"])
        if not control:
            if found["code"] != NO_CODE and not monotonic:
                reasons.append("calibration not monotonic")
            elif found["code"] == NO_CODE or not found["ok"]:
                reasons.append("calibration failed")
        if refused:
            reasons.append(f"{refused} graded point(s) missing or refused")
        if wrong_code:
            reasons.append(f"{wrong_code} point(s) at another code than the held one")
        labels = {"env_margin_min": "outside the envelope", "t_attach_us": "attach limit",
                  "draw_delta_rel": "same-draw check failed"}
        reasons.extend(labels.get(name, f"{name} check failed") for name in sorted(failed_metrics))
        if reference is not None:
            margin, code = reference
            if found["code"] != code:
                reasons.append(f"code {found['code']} differs from the grid's {code}")
            if not abs(named_margin - margin) <= GRID_MARGIN_TOLERANCE:
                reasons.append(f"named-condition margin {named_margin:.6g} differs from the grid's {margin:.6g}")
        if require_variation:
            others = [anchors[other] for other in seeds if other != seed]
            if not others or not all(abs(anchors[seed] - value) > tolerance * abs(value)
                                     for value in others):
                reasons.append("no measurable variation between the enabled seeds")
        rows.append({
            "seed": seed, "pass": not reasons, "reason": "; ".join(reasons), "code": found["code"],
            "code_reached": " ".join(map(str, reached)), "cal_i_sel_a": found["i_sel"],
            "cal_min_step_a": found["min_step"],
            "monotonic": "" if control or found["code"] == NO_CODE else monotonic,
            "draw_delta_rel": delta, "i_anchor_a": anchors[seed], "points": len(REQUIRED_POINTS),
            "points_ok": passing, "points_failed": len(REQUIRED_POINTS) - passing,
            "points_refused": refused, "worst_margin": worst, "worst_point": worst_id,
            "named_margin": named_margin, "t_attach_us_max": max(times) if times else math.nan,
        })
    return rows


def _span(values, scale=1.0, digits=4) -> str:
    finite = [v * scale for v in values if isinstance(v, (int, float)) and math.isfinite(v)]
    if not finite:
        return "none"
    spread = statistics.pstdev(finite) if len(finite) > 1 else 0.0
    return (f"min {min(finite):.{digits}g}, mean {statistics.fmean(finite):.{digits}g}, "
            f"max {max(finite):.{digits}g}, sigma {spread:.{digits}g}")


def summary_notes(rows, *, tolerance: float | None, control: bool = False) -> list[str]:
    """The population verdict as record notes."""
    passed = sum(1 for row in rows if row["pass"])
    codes = Counter(row["code"] for row in rows)
    notes = [
        f"Seed verdict: {passed} of {len(rows)} seeds pass, {len(rows) - passed} fail "
        "(a seed passes only if every one of its points is graded and inside the limits)",
        "Trim code by seed: " + ", ".join(f"code {code}: {count}" for code, count in sorted(codes.items())),
        "Failed or refused points: " + f"{sum(row['points_failed'] for row in rows)} of "
        f"{sum(row['points'] for row in rows)}, of which refused or missing "
        f"{sum(row['points_refused'] for row in rows)} and the rest outside a limit or the held code",
        "Worst envelope margin per seed over all its points, % of nominal current: "
        + _span([row["worst_margin"] for row in rows], 100),
        "Envelope margin at the named condition, % of nominal current: "
        + _span([row["named_margin"] for row in rows], 100),
        "Attach time, worst per seed, us: " + _span([row["t_attach_us_max"] for row in rows]),
    ]
    if not control:
        bad = [row["seed"] for row in rows if row["monotonic"] is False]
        lost = [row["seed"] for row in rows if row["code"] == NO_CODE]
        notes += [
            f"Trim-code monotonicity: {len(rows) - len(bad) - len(lost)} of {len(rows)} seeds monotonic, "
            f"{len(bad)} not monotonic, {len(lost)} without a calibration",
            "Smallest trim step per seed, uA: " + _span([row["cal_min_step_a"] for row in rows], 1e6),
            "Same-draw check, relative difference of the branch current between the calibration and graded "
            "runs: " + _span([row["draw_delta_rel"] for row in rows])
            + (f" (limit {tolerance:g})" if tolerance is not None else ""),
        ]
    failed = [row for row in rows if not row["pass"]]
    notes += [f"Failed seed {row['seed']}: code {row['code']}, {row['reason']}" for row in failed[:20]]
    if len(failed) > 20:
        notes.append(f"{len(failed) - 20} further failed seeds are listed in seeds.csv")
    return notes


def write_seeds(bundle: Path, rows) -> Path:
    path = bundle / "seeds.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SEED_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def run_population(population: dict, *, backend: str, no_write: bool = False, fixed_code: int | None = None,
                   allow_toolchain_drift: bool = False) -> int:
    """Calibrate and grade one population; exit status 0 only if every seed passes."""
    sg_corners.register_corners()
    tag = population["label"]
    extra = {}
    if "binding_record" in population:
        die, temp, rail, margin = binding_point(population["binding_record"])
        extra["Binding grid"] = (f"{population['binding_record']}: {die} at {temp:g} C, VDD33 {rail:g} V, "
                                 f"envelope margin {margin:.6g}")
    else:
        die, temp, rail = population["corner"], float(population["temp_c"]), float(population["vdd33"])
    mm = sg_corners.mismatch_corner(resolve_corners([die])[0])
    mm_en = int(population.get("mm_en", 1))
    count, first = int(population["count"]), int(population["first_seed"])
    seeds = list(range(first, first + count))
    if "temps_c" in population:
        raise campaign.CampaignError(f"population {tag}: temps_c cannot be overridden; a seed needs all of "
                                     + ", ".join(f"{t:g}" for t in TEMPS_C) + " C")
    temps = list(TEMPS_C)
    reference = None
    if "match_grid" in population:
        reference = grid_point(population["match_grid"], die, temp, rail)
    vary = bool(population.get("require_variation"))
    control = fixed_code is not None
    if control and not 0 <= fixed_code <= CODE_MAX:
        raise campaign.CampaignError(f"--fixed-code must be 0..{CODE_MAX}")
    sheets = sg_corners.section_sheets(campaign.find_sg13g2_pdk(), mm.sections[2])
    common = {"mm_en": mm_en}
    pinned = bool(population.get("res_nominal_point"))
    if pinned and mm_en:
        raise campaign.CampaignError(f"population {tag}: res_nominal_point needs mm_en 0")
    prelude = resistor_nominal_prelude(RPU_DUT.read_text()) if pinned else ()
    notes = [
        f"Population {tag}: die {die}, named condition {temp:g} C / VDD33 {rail:g} V, seeds "
        f"{first}..{first + count - 1}, mm_en {mm_en}",
        f"Resistor section {mm.sections[2]}: rppd {sheets['rppd']:g} ohm/sq, rhigh {sheets['rhigh']:g} ohm/sq",
    ]
    if pinned:
        notes.append("Parameter check at the nominal point: every rppd instance has nsmm_rsh, nsmm_w and nsmm_l "
                     "altered to 0 (the PDK mismatch subcircuit centres them on 1, also with mm_ok=0)")
    elif not mm_en:
        notes.append("mm_en 0 with the PDK resistor subcircuit as shipped: its nsmm_* stay at 1, one standard "
                     "deviation from the plain resistor section")
    if reference is not None:
        notes.append(f"Parameter check against grid {population['match_grid']}: at the named condition every seed "
                     f"needs code {reference[1]} and envelope margin {reference[0]:.6g} within "
                     f"{GRID_MARGIN_TOLERANCE:g} of nominal current")
    record_extra = {**extra, "Mismatch sections": " ".join(mm.sections), "Seeds": f"{first}..{first + count - 1}",
                    "Sample count": str(count), "mm_en": str(mm_en)}

    if control:
        cal = {seed: {"code": fixed_code, "i_sel": math.nan, "min_step": math.nan, "ok": False} for seed in seeds}
        notes.append(f"NEGATIVE CONTROL: no calibration, every seed forced to code {fixed_code}")
    else:
        points, params, deck_seeds = [], {}, {}
        for seed in seeds:
            name = f"{mm.name}_s{seed}"
            corner = CORNERS.setdefault(name, Corner(name, mm.sections, f"seed {seed}"))
            point = PvtPoint(corner, CAL_TEMP_C, CAL_VDD33_V)
            points.append(point)
            params[point.corner_id] = {**common, "mc_seed": seed}
            deck_seeds[point.corner_id] = seed
        cal = {}

        def grade_calibration(captured, results):
            cal.update(calibrations(results, captured.checks))

        _, record, _ = campaign.execute(
            campaign.ATTACH_CAL_EXPERIMENT, backend=backend, no_write=no_write, points=points, point_params=params,
            seeds=deck_seeds, subset_reason=(f"ATTACH mismatch calibration, population {tag}: {count} seeds at the "
                                             "declared calibration condition"),
            notes=notes, extra=record_extra, annotate=grade_calibration, allow_toolchain_drift=allow_toolchain_drift,
            max_units_per_job=UNITS_PER_JOB, prelude=prelude, require_fleet_results=True,
        )
        cal_id = record["record_id"] if record else ""
        notes.append(f"Codes selected once per seed by rpu-cal at {CAL_TEMP_C:g} C, VDD33 {CAL_VDD33_V:g} V, "
                     "D+ 0 V and held through every point"
                     + (f"; calibration record {cal_id}" if cal_id else ""))

    tb = load(campaign.SIM_DIR / EXPERIMENT)
    tolerance = validate_population_checks(tb.checks, control=control, require_variation=vary)
    if vary:
        notes.append("Parameter check of the draws: the branch current at the held code, 25 C / 3.3 V / D+ 0 V, "
                     f"must differ between every two seeds by more than {tolerance:g} relative")
    supplies = supply_points(tb.nominal_supply_v, tb.supply_tolerance)
    points, meta = seed_points(die, seeds, temps, supplies)
    params, deck_seeds = {}, {}
    for point in points:
        seed, _, override = meta[point.corner_id]
        params[point.corner_id] = {**common, "mc_seed": seed, "rpu_code": cal[seed]["code"],
                                   **({} if override is None else {"vdd_lv": repr(override)})}
        deck_seeds[point.corner_id] = seed
    rows: list[dict] = []

    def grade(captured, results):
        if not control:
            annotate(results, meta, cal)
        rows.extend(seed_verdicts(results, meta, cal, (temp, rail), seeds, checks=captured.checks, control=control,
                                  reference=reference, require_variation=vary))
        passed = {row["seed"]: row["pass"] for row in rows}
        for result in results:
            if result.status == "ok":
                result.measurements["seed_ok"] = 1.0 if passed[meta[result.point.corner_id][0]] else 0.0

    rc, _, _ = campaign.execute(
        tb, backend=backend, no_write=no_write, points=points, point_params=params, seeds=deck_seeds,
        subset_reason=(("Negative control: " if control else "") + f"Monte-Carlo population {tag}: {count} seeds "
                       f"at die {die}, not a PVT grid over dies"),
        notes=[*notes, "Points named *_x are the opposing rail extremes (VDD33, VDD) = (3 V, 1.32 V) and "
                       "(3.6 V, 1.08 V); the others pair VDD with VDD33"],
        extra=record_extra,
        result_notes=lambda _tb, _: summary_notes(rows, tolerance=tolerance, control=control),
        derived=("seed_ok",) if control else DERIVED, optional_metrics=CALIBRATION_METRICS if control else (),
        allow_toolchain_drift=allow_toolchain_drift, max_units_per_job=UNITS_PER_JOB, require_fleet_results=True,
        prelude=prelude, annotate=grade, bundle_hook=lambda bundle, _: write_seeds(bundle, rows),
    )
    for line in summary_notes(rows, tolerance=tolerance, control=control):
        print(f"{tag}: {line}")
    return rc or int(not rows or not all(row["pass"] for row in rows))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.rpu_population", description=__doc__)
    parser.add_argument("--config", type=Path, default=campaign.SIM_DIR / EXPERIMENT / "campaign.json")
    parser.add_argument("--label", action="append", help="run only these populations (repeatable)")
    parser.add_argument("--backend", default="batch", choices=("batch", "local"))
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--fixed-code", type=int, default=None, help="negative control: no calibration, force this code")
    parser.add_argument("--allow-toolchain-drift", action="store_true")
    args = parser.parse_args(argv)
    try:
        populations = json.loads(args.config.read_text())["populations"]
        if args.label:
            unknown = set(args.label) - {p["label"] for p in populations}
            if unknown:
                raise campaign.CampaignError(f"unknown population label(s): {', '.join(sorted(unknown))}")
            populations = [p for p in populations if p["label"] in args.label]
        rc = 0
        for population in populations:
            rc |= run_population(population, backend=args.backend, no_write=args.no_write,
                                 fixed_code=args.fixed_code if args.fixed_code is not None
                                 else population.get("fixed_code"),
                                 allow_toolchain_drift=args.allow_toolchain_drift)
        return rc
    except (campaign.CampaignError, PdkNotFound, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

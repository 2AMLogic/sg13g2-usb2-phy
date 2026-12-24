"""Run a TX experiment's decks through ``klt sim`` and mint the harness record.

The harness owns the mechanics (``sim/harness``): manifest loading and
freezing, the PVT grid, the reserved-name checks, measurement parsing, record
minting and the append-only writer. This module adds only what the fleet's
deck transport needs: it composes one deck per PVT point
(:mod:`sg13g2.deck`), ships them as a ``klt sim`` deck-list request, reads
each unit's raw stdout and declared waveform files back, derives the
waveform metrics with the bench extractor and hands the results to
``harness.report.build_record``.

Backends: ``batch`` (the EDA fleet; every grid) and ``local`` (one deck on
this host, for a debug probe). A unit is ``ok`` only when the engine exited
0, ngspice printed no error line, and every metric the bench requires was
derived; anything else is a failed point, which the record shows as a
failure rather than dropping it.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import datetime as _dt
import gzip
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import time
from dataclasses import replace
from pathlib import Path

from harness import toolchain as toolchain_mod
from harness.corners import (
    CORNERS,
    Corner,
    PvtPoint,
    build_grid,
    parse_corner_list,
    resolve_corners,
    select_corner_names,
    supply_points,
)
from harness.evidence import BaseExtensions
from harness.pdk import PdkNotFound
from harness.report import (
    EVIDENCE_DIR,
    analyze_results,
    build_record,
    finalize_bundle,
    git_provenance,
    mark_incomplete,
    matrix_conformance,
    reserve_record_id,
    write_netlist_snapshot,
    write_record,
)
from harness.runner import PointResult, _ERROR_RE, ngspice_version, parse_measurements
from harness.testbench import freeze, load
from sg13g2 import corners as sg_corners
from sg13g2.benches import EXTRACTORS, LINE_DRIVE_LIMITS, OUTPUTS, evaluate, extract_rpu_cal
from sg13g2.rpu import CAL_TEMP_C, CAL_VDD33_V, CODE_MAX, die_verdict
from sg13g2.deck import compose_deck, dut_netlist_for, dut_params_for
from sg13g2.pdk import find_sg13g2_pdk

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
DUT_PATH = REPO_ROOT / "design" / "usb2_fs_tx.spice"
#: The other DUT the block layer simulates, by experiment slug prefix; an
#: experiment that matches none uses ``DUT_PATH``.
DUT_PATHS: dict[str, Path] = {"rpu-": REPO_ROOT / "design" / "usb2_fs_rpu.spice"}


def dut_path_for(experiment: str) -> Path:
    """The ``design/`` netlist an experiment's decks include and archive."""
    for prefix, path in DUT_PATHS.items():
        if experiment.startswith(prefix):
            return path
    return DUT_PATH
KLT = "klt"
UNIT_TIMEOUT_S = 900
MAX_WORKERS = 8
CAPACITY_WAIT_S = 600


class CampaignError(RuntimeError):
    """The run cannot start; nothing was written to the evidence tree."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_points(
    tb,
    corner_names: list[str] | None,
    temps: list[float] | None,
    supplies: list[float] | None,
) -> list[PvtPoint]:
    sg_corners.register_corners()
    names = select_corner_names(corner_names, tb.corners)
    corners = resolve_corners(names)
    temperatures = temps if temps else tb.temperatures_c
    voltages = supplies if supplies else supply_points(tb.nominal_supply_v, tb.supply_tolerance)
    return build_grid(corners, temperatures, voltages)


def write_decks(
    tb, pdk, points, deck_dir: Path, *, style: str, point_params=None, seeds=None, num_threads: int = 1
) -> list[dict]:
    """Compose every deck and return the request's ``decks[]`` entries."""
    deck_dir.mkdir(parents=True, exist_ok=True)
    dut = dut_path_for(tb.experiment)
    dut_netlist = dut.name
    staged_dut = deck_dir / dut_netlist
    shutil.copyfile(dut, staged_dut)
    shutil.copyfile(tb.include_path, deck_dir / tb.netlist.name)
    point_params = point_params or {}
    seeds = seeds or {}
    entries = []
    for point in points:
        cid = point.corner_id
        deck = compose_deck(
            tb, pdk, point, style=style, point_params=point_params.get(cid),
            seed=seeds.get(cid), dut_path=staged_dut, num_threads=num_threads,
            dut_netlist=dut_netlist, dut_params=dut_params_for(tb.experiment),
        )
        (deck_dir / f"{cid}.spice").write_text(deck)
        entries.append({
            "id": cid,
            "deck": f"decks/{cid}.spice",
            "outputs": list(OUTPUTS[tb.experiment]),
            "timeout_s": UNIT_TIMEOUT_S,
        })
    return entries


def run_klt(request_path: Path, backend: str, outdir: Path, report_path: Path, transcript, *, pdk) -> dict:
    """Submit one deck-list request and return its report (``status`` is the verdict)."""
    argv = [
        KLT, "sim", str(request_path), "--backend", backend, "--format", "json",
        "-o", str(outdir), "--report-out", str(report_path),
    ]
    if backend == "batch":
        argv += ["--wait-for-capacity", str(CAPACITY_WAIT_S)]
    env = None
    if backend == "local":
        env = {**os.environ, "PDK_ROOT": str(pdk.path.parent), "PDK": pdk.variant}
    done = subprocess.run(argv, capture_output=True, text=True, check=False, env=env)
    transcript(done.stderr)
    if done.returncode in (0, 3, 4) and done.stdout.strip():
        return json.loads(done.stdout)
    raise CampaignError(
        f"klt sim exited {done.returncode} without a report: {done.stderr.strip()[-2000:]}"
    )


def collect(tb, points, units: list[dict], outdir: Path, bundle: Path | None) -> list[PointResult]:
    """Turn klt units into harness point results, deriving waveform metrics."""
    experiment = tb.experiment
    extractor = EXTRACTORS[experiment]
    # Named stress and rail-current prints in the analysis block are also
    # evidence, even when the manifest assigns them no numerical limit.
    required = set(tb.measure)
    for command in tb.analyses:
        tokens = command.lower().split()
        if tokens[:1] == ["print"]:
            required.update(name[2:] for name in tokens[1:] if name.startswith("m_") and name.isidentifier())
    requested = {point.corner_id for point in points}
    counts = Counter(unit["id"] for unit in units)
    unexpected = [f'{cid} ({counts[cid]} entries)' if counts[cid] > 1 else cid
                  for cid in sorted(counts.keys() - requested)]
    # Only an unambiguous result can represent a requested point.
    by_id = {unit["id"]: unit for unit in units
             if unit["id"] in requested and counts[unit["id"]] == 1}
    results = []
    for index, point in enumerate(points):
        cid = point.corner_id
        unit = by_id.get(cid, {})
        unit_dir = outdir / cid
        stdout_path = unit_dir / "stdout.bin"
        stdout = stdout_path.read_text(errors="replace") if stdout_path.is_file() else ""
        measurements = parse_measurements(stdout)
        problems = []
        if unexpected:
            problems.append("unexpected result IDs: " + ", ".join(unexpected))
        if counts[cid] > 1:
            problems.append(f"duplicate result ID {cid} ({counts[cid]} entries)")
        elif counts[cid] == 0:
            problems.append(f"missing result ID {cid}")
        elif unit.get("status") != "pass":
            diagnostics = "; ".join(
                f"{d.get('code')}: {d.get('message', '')}" for d in unit.get("diagnostics") or []
            ) or f"unit status {unit.get('status')!r}"
            problems.append(diagnostics)
        first_error = next((line.strip() for line in stdout.splitlines() if _ERROR_RE.match(line)), "")
        if first_error:
            problems.append(first_error)
        if unit.get("missing_outputs"):
            problems.append("missing outputs: " + ", ".join(unit["missing_outputs"]))
        try:
            measurements.update(extractor(unit_dir))
        except (ValueError, OSError, ZeroDivisionError) as exc:
            problems.append(f"extraction: {exc}")
        nonfinite = [n for n, v in measurements.items() if not math.isfinite(v)]
        if nonfinite:
            problems.append("nonfinite measurement(s): " + ", ".join(nonfinite))
        missing = sorted(required - measurements.keys())
        if missing:
            problems.append("measurements missing: " + ", ".join(missing))
        status = "ok" if not problems else "failed"
        log_ref, deck_ref = f"{cid}.log", f"{cid}.spice"
        if bundle is not None:
            (bundle / log_ref).write_text(stdout)
            shutil.copyfile(outdir.parent / "decks" / deck_ref, bundle / deck_ref)
            if unit_dir.is_dir():
                shutil.copytree(unit_dir, bundle / cid, dirs_exist_ok=True)
                for wave in sorted((bundle / cid).glob("*.txt")):
                    with wave.open("rb") as src, gzip.open(wave.with_name(wave.name + ".gz"), "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    wave.unlink()
        results.append(PointResult(
            point=replace(point, index=index), status=status, measurements=measurements,
            missing=missing, seconds=float(unit.get("duration_s") or 0.0),
            deck=deck_ref, log=log_ref, message="; ".join(problems),
        ))
    return results


def export_metrics(bundle: Path, experiment: str, results) -> Path:
    """Write every point's metrics to ``metrics.csv`` beside the record's
    bundle, so a large population's per-trial values survive without its
    waveforms."""
    from sg13g2.benches import LIMITS

    tb = load(SIM_DIR / experiment)
    names = list(LIMITS[experiment]) + [name for name in tb.measure if name not in LIMITS[experiment]]
    path = bundle / "metrics.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["corner_id", "status", "verdict", *names], lineterminator="\n")
        writer.writeheader()
        for result in results:
            row = {"corner_id": result.point.corner_id, "status": result.status, "verdict": "error"}
            if result.status == "ok":
                row["verdict"] = "fail" if evaluate(experiment, result.measurements) else "pass"
                row.update({name: result.measurements[name] for name in names if name in result.measurements})
            writer.writerow(row)
    return path


#: Points above which a bundle keeps its per-point decks, logs and waveform
#: files in ``points.tar.gz`` instead of file by file.
MAX_INLINE_POINTS = 100

#: The opposing rail extremes beyond the 45-point grid, as (VDD33, VDD) V.
OPPOSING_RAILS: tuple[tuple[float, float], ...] = ((3.0, 1.32), (3.6, 1.08))
ATTACH_CAL_EXPERIMENT = "rpu-cal"


def archive_points(bundle: Path, points) -> Path | None:
    """Move a large bundle's per-point files into ``points.tar.gz``."""
    members = []
    for point in points:
        cid = point.corner_id
        for name in (f"{cid}.spice", f"{cid}.log"):
            if (bundle / name).exists():
                members.append(name)
        shutil.rmtree(bundle / cid, ignore_errors=True)
    if not members:
        return None
    archive = bundle / "points.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in members:
            tar.add(bundle / name, arcname=name)
    for name in members:
        target = bundle / name
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    return archive


def report_disposable(tb, points, results) -> int:
    """Grade a no-write run with the harness analysis used by build_record."""
    analysis = analyze_results(tb, points, results)
    failures = analysis["failures"]
    for failure in failures:
        print(f"FAIL {failure['at']}: {failure['measurement']} {failure['kind']} "
              f"limit={failure['limit']} got={failure['value']}", file=sys.stderr)
    for result in results:
        if result.status != "ok":
            print(f"ERROR {result.point.corner_id}: {result.message}", file=sys.stderr)
    complete = analysis["reconciliation"]["complete"] and analysis["n_ok"] == len(points)
    print(f"{analysis['n_ok']}/{len(points)} completed, {len(failures)} limit violations")
    return 0 if complete and not failures else 1


def run(experiment: str, **kwargs) -> int:
    """Exit status of one recorded or disposable run (see :func:`execute`)."""
    return execute(experiment, **kwargs)[0]


def execute(
    experiment: str,
    *,
    backend: str,
    corner_names: list[str] | None = None,
    temps: list[float] | None = None,
    supplies: list[float] | None = None,
    no_write: bool = False,
    subset_reason: str = "",
    supersedes: str = "",
    points=None,
    point_params=None,
    seeds=None,
    extra=None,
    notes=None,
    allow_toolchain_drift: bool = False,
    record_hook=None,
) -> tuple[int, dict | None, list[PointResult]]:
    """Run one experiment's points and return ``(exit status, record, results)``.

    The exit status is what :func:`run` returns; ``record`` is the record
    dict of a recorded run (``None`` for ``--no-write``) and ``results`` the
    per-point results, so a caller such as the ATTACH calibration can read
    a measurement back before it composes the next run.
    """
    tb = load(SIM_DIR / experiment)
    if tb.experiment not in EXTRACTORS:
        raise CampaignError(f"{experiment}: no bench extractor registered")
    sg_corners.register_corners()
    points = points if points is not None else build_points(tb, corner_names, temps, supplies)
    pdk = find_sg13g2_pdk()
    ngspice = ngspice_version()
    pins = toolchain_mod.load_pins(SIM_DIR)
    drifts = toolchain_mod.check(pdk.version, ngspice, sys.version.split()[0], pins)
    if drifts and not allow_toolchain_drift:
        raise CampaignError("toolchain drift (pass --allow-toolchain-drift to override):\n  " + "\n  ".join(map(str, drifts)))
    matrix = matrix_conformance(tb, points)
    if not no_write and not matrix["full"] and not subset_reason.strip():
        raise CampaignError(
            "this run is a subset of the mandated PVT matrix ("
            + "; ".join(matrix["missing"]) + "); give --subset-reason or use --no-write"
        )
    supersedes = supersedes.strip()
    if not no_write and supersedes:
        from harness.report import record_exists

        if not record_exists(tb.experiment_dir, supersedes):
            raise CampaignError(f"--supersedes {supersedes!r} does not name a record of {experiment}")

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(REPO_ROOT)
    record_id = bundle = None
    if not no_write:
        record_id, bundle = reserve_record_id(REPO_ROOT, tb.experiment_dir, started, git)
        work_root = bundle / "_batch"
    else:
        work_root = tb.experiment_dir / "_build" / f"nowrite-{time.time_ns()}"
    freeze(tb, work_root / "frozen")
    deck_dir = work_root / "decks"
    outdir = work_root / "units"
    entries = write_decks(tb, pdk, points, deck_dir, style="klt", point_params=point_params, seeds=seeds)
    request = {
        "backend": backend,
        "models": {"pdk": pdk.variant},
        "decks": entries,
        "options": {"max_workers": MAX_WORKERS, "timeout_s": UNIT_TIMEOUT_S, "threads_per_worker": 1},
        "batch": {"capacity_wait_s": CAPACITY_WAIT_S},
    }
    request_path = work_root / "request.json"
    request_path.write_text(json.dumps(request, indent=2))
    transcript_path = work_root / "transcript.log"
    print(f"submitting {len(entries)} deck(s) to {backend}; decks in {deck_dir}", flush=True)
    with transcript_path.open("w") as transcript:
        report = run_klt(request_path, backend, outdir, work_root / "report.json", transcript.write, pdk=pdk)
    results = collect(tb, points, report.get("units") or [], outdir, bundle)
    if bundle is not None and (matrix["full"] or len(points) > MAX_INLINE_POINTS):
        export_metrics(bundle, tb.experiment, results)
    if record_id is None:
        return report_disposable(tb, points, results), None, results

    # Archive and hash the staged input that the decks included. The live
    # design may have changed since submission.
    archived_dut = bundle / dut_path_for(tb.experiment).name
    shutil.copyfile(deck_dir / dut_path_for(tb.experiment).name, archived_dut)
    remote = report.get("environment") or {}
    extra = {
        **tb.evidence.extra,
        "klt sim status": report.get("status"),
        "Fleet": json.dumps(remote.get("remote") or {}, sort_keys=True),
        "Engine version": str(remote.get("engine_version")),
        "klt version": str(remote.get("klt_version")),
        "DUT netlist": f"design/{archived_dut.name} sha256 {_sha256(archived_dut)}",
        "Deck list request": f"{EVIDENCE_DIR}/{record_id}/_batch/request.json",
        **(extra or {}),
    }
    evidence_notes = [*tb.evidence.notes, *(notes or [])]
    if len(points) > MAX_INLINE_POINTS:
        evidence_notes.append(f"Original unit IDs and verdicts are in {EVIDENCE_DIR}/{record_id}/metrics.csv. "
                              "points.tar.gz contains the per-unit decks and logs.")
    extensions = replace(tb.evidence, extra=extra, notes=evidence_notes)
    wall = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
    for result in results:
        result.deck_path = bundle / result.deck
        result.log_path = bundle / result.log
    record = build_record(
        tb, pdk, points, results, ngspice, REPO_ROOT, record_id, started.isoformat(), wall,
        claim=tb.claim, supersedes=supersedes, subset_reason=subset_reason, git=git,
        extensions=extensions, toolchain=toolchain_mod.summary(drifts, pins, allowed=allow_toolchain_drift),
        evidence_dir=bundle,
    )
    write_netlist_snapshot(tb, tb.experiment_dir, record_id)
    if len(points) > MAX_INLINE_POINTS:
        archive_points(bundle, points)
    if record_hook is not None:
        record_hook(record, results)
    path = write_record(record, tb.experiment_dir)
    finalize_bundle(bundle)
    print(record["status"].upper(), path)
    for failure in record["checks"]["failures"]:
        print(f"FAIL {failure['at']}: {failure['measurement']} {failure['kind']} limit={failure['limit']} got={failure['value']}", file=sys.stderr)
    for result in results:
        if result.status != "ok":
            print(f"ERROR {result.point.corner_id}: {result.message}", file=sys.stderr)
    return (0 if record["status"] in ("pass", "characterized") else 1), record, results


def _floats(text: str | None) -> list[float] | None:
    return [float(part) for part in text.split(",")] if text else None


def binding_margin(group, metrics):
    """Smallest signed clearance to a limit, with its metric and bound."""
    prefixes, bounds = {
        "TX-DC": (("voh_", "vol_"), ("min", "max")),
        "TX-Z": (("z_", "iv_"), ("min", "max")),
        "TX-EDGE lower": (("t_", "xc_", "rf_ratio_", "reversal_"), ("min",)),
        "TX-EDGE upper": (("t_", "xc_", "rf_ratio_", "reversal_"), ("max",)),
    }[group]
    margins = []
    for name, limits in LINE_DRIVE_LIMITS.items():
        if not name.startswith(prefixes):
            continue
        for bound in bounds:
            if bound in limits:
                limit = limits[bound]
                gap = metrics[name] - limit if bound == "min" else limit - metrics[name]
                # Reversal and envelope excess are nonnegative by definition.
                # Zero satisfies their ceiling but carries no ranking
                # information; positive excess still has a negative margin.
                if bound == "max" and limit == 0 and gap == 0:
                    continue
                # DC limits share volts. Else use relative clearance, with
                # Fig. 7-4 excess already expressed as a fraction of current.
                scale = 1 if group == "TX-DC" or limit == 0 else abs(limit)
                margins.append((gap / scale, name, bound))
    return min(margins)


def resolve_bindings(populations, bundle: Path):
    """Pin each binding population to the least margin on a corrected full grid."""
    tb = load(SIM_DIR / "tx-line-drive")
    frozen = bundle / "_batch/frozen"
    for path, expected in ((frozen / "tb.json", tb.captured_manifest()),
                           (frozen / tb.netlist.name, tb.captured_netlist()),
                           (bundle / DUT_PATH.name, DUT_PATH.read_bytes())):
        if path.read_bytes() != expected:
            raise CampaignError(f"{path} differs from the current TX fixture or DUT")
    points = build_points(tb, None, None, None)
    with (bundle / "metrics.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_id = {row["corner_id"]: row for row in rows}
    if (len(rows) != len(points) or any(row["status"] != "ok" for row in rows)
            or set(by_id) != {p.corner_id for p in points}):
        raise CampaignError("binding selection requires a completed full TX PVT grid")
    measured = [(point, {name: float(by_id[point.corner_id][name]) for name in LINE_DRIVE_LIMITS})
                for point in points]
    if any(not math.isfinite(v) for _, metrics in measured for v in metrics.values()):
        raise CampaignError("binding grid has a nonfinite measurement")
    for pop in populations:
        group = pop.get("binding")
        if group:
            margin, point = min(((binding_margin(group, m), p) for p, m in measured),
                                key=lambda pair: pair[0])
            gap, name, bound = margin
            pop.update(corner=point.corner.name, temp_c=point.temp_c, vdd33=point.vdd,
                       source=f"{bundle.name}: {point.corner_id}, {name} {bound}, margin {gap:.6g}")


def mismatch(
    experiment: str, config_path: Path, *, backend: str, no_write: bool = False, scale: float = 1.0,
    label: str = "", binding_grid: Path | None = None,
) -> int:
    """Monte-Carlo populations of ``config_path`` through the same gate.

    ``experiment`` is a bench directory whose fragment and manifest match a
    PVT experiment (``EXTRACTORS`` maps it to the same extractor); its
    ``campaign.json`` lists populations as ``label``, ``corner`` (the PVT
    corner whose mismatch twin is used), ``temp_c``, ``vdd33``, ``count``,
    ``first_seed`` and optional ``mm_en`` (0 forces nominal instances for the
    parameter check). ``scale`` multiplies the series termination: the
    negative control runs a population with a scale known to violate TX-Z
    and must come back ``fail``.
    """
    sg_corners.register_corners()
    config = json.loads(config_path.read_text())
    populations = [p for p in config["populations"] if not label or p["label"] == label]
    if not populations:
        raise CampaignError(f"unknown population label {label!r}")
    if binding_grid is not None and any("binding" in p for p in populations):
        resolve_bindings(populations, binding_grid)
    if any("corner" not in p for p in populations):
        raise CampaignError("supply --binding-grid with the corrected 45-point line-drive bundle")
    rc = 0
    for population in populations:
        corner = resolve_corners([population["corner"]])[0]
        mm = sg_corners.mismatch_corner(corner)
        temp = float(population["temp_c"])
        rail = float(population["vdd33"])
        count = int(population["count"])
        first = int(population["first_seed"])
        mm_en = int(population.get("mm_en", 1))
        points, params, seeds = [], {}, {}
        for k in range(count):
            seed = first + k
            name = f"{mm.name}_s{seed}"
            CORNERS.setdefault(name, Corner(name, mm.sections, f"seed {seed}"))
            point = PvtPoint(CORNERS[name], temp, rail)
            points.append(point)
            params[point.corner_id] = {"mc_seed": seed, "mm_en": mm_en, "rser_scale": repr(scale)}
            seeds[point.corner_id] = seed
        tag = population["label"]
        rc |= run(
            experiment, backend=backend, no_write=no_write, points=points, point_params=params, seeds=seeds,
            subset_reason=f"Monte-Carlo population {tag}: {count} seeds at one PVT point, not a PVT grid",
            notes=[f"Population {tag}: corner {corner.name}, {temp:g} C, VDD33 {rail} V, VDD {sg_corners.lv_rail_v(rail)} V, "
                   f"seeds {first}..{first + count - 1}, mm_en {mm_en}, rser_scale {scale}"],
            extra={**({"Binding grid": population["source"]} if "source" in population else {}),
                   "Mismatch sections": " ".join(mm.sections), "Seeds": f"{first}..{first + count - 1}",
                   "Sample count": str(count), "mm_en": str(mm_en), "rser_scale": repr(scale)},
        )
    return rc


def attach_points(dies, temps, supplies, codes: dict[str, int], *, opposing: bool):
    """The ATTACH verification points with each die's held code as a param.

    ``codes[die.name]`` is put on every point of that die. With ``opposing``,
    the (3.0 V, 1.32 V) and (3.6 V, 1.08 V) crossings are added at every
    temperature through an LV-rail override on an alias corner of each die,
    so their artifact ids stay distinct from the paired-rail points.
    """
    grid = build_grid(dies, temps, supplies)
    points = list(grid)
    params = {point.corner_id: {"rpu_code": codes[point.corner.name]} for point in grid}
    for vdd33, vdd_lv in OPPOSING_RAILS if opposing else ():
        if vdd33 not in supplies:
            continue
        for die in dies:
            alias = sg_corners.opposing_rail_corner(die, vdd_lv)
            for temp in temps:
                point = PvtPoint(alias, temp, vdd33)
                points.append(point)
                params[point.corner_id] = {"rpu_code": codes[die.name], "vdd_lv_ovr": vdd_lv}
    return points, params


def codes_from_record(record_id: str) -> dict[str, int]:
    """Per-die trim codes read back from a recorded calibration's retained
    sweeps, so the grid can be run or re-run without simulating the
    calibration again."""
    bundle = SIM_DIR / ATTACH_CAL_EXPERIMENT / EVIDENCE_DIR / record_id
    units = sorted(path for path in bundle.glob("*/cal.txt*") if path.parent.name != "_batch")
    if not units:
        raise CampaignError(f"{record_id}: no retained calibration sweeps under {bundle}")
    return {path.parent.name.rsplit("_", 2)[0]: int(extract_rpu_cal(path.parent)["cal_code"]) for path in units}


def calibration_notes(codes: dict[str, int]) -> object:
    """A record hook that writes the selected code of every die into the
    calibration record."""
    def hook(record, results) -> None:
        table = ", ".join(f"{name}={code}" for name, code in sorted(codes.items()))
        record["evidence"]["notes"].append(f"Selected trim code by die: {table}")
        record["_evidence_lines"].append(f"- **Note**: Selected trim code by die: {table}")
    return hook


def attach(
    experiment: str = "rpu-attach",
    *,
    backend: str,
    no_write: bool = False,
    corner_names: list[str] | None = None,
    temps: list[float] | None = None,
    supplies: list[float] | None = None,
    fixed_code: int | None = None,
    codes_from: str = "",
    opposing: bool = True,
    allow_toolchain_drift: bool = False,
) -> int:
    """ATTACH qualification: calibrate each die once, hold its code, then
    grade every operating point.

    Without ``fixed_code`` every die is first calibrated at the declared
    condition (25 C, VDD33 3.3 V, D+ at 0 V) by the ``rpu-cal`` bench and the
    selected code is held through the die's points. ``fixed_code`` skips the
    calibration and forces one code on every die: the negative control. The
    paired-rail grid is one record (the 45-point matrix at each of the three
    resistor sections, 135 points); the
    opposing rail extremes are a second, separate record. A die passes only
    if every one of its points passes.
    """
    sg_corners.register_corners()
    dies = resolve_corners(corner_names if corner_names is not None else [die.name for die in sg_corners.dies()])
    tb = load(SIM_DIR / experiment)
    temps = temps if temps else list(tb.temperatures_c)
    supplies = supplies if supplies else supply_points(tb.nominal_supply_v, tb.supply_tolerance)
    if fixed_code is None and codes_from:
        codes = codes_from_record(codes_from)
        missing = [die.name for die in dies if die.name not in codes]
        if missing:
            raise CampaignError(f"calibration record {codes_from} has no code for: {', '.join(missing)}")
        codes = {die.name: codes[die.name] for die in dies}
        provenance = (f"Codes selected once per die by {ATTACH_CAL_EXPERIMENT} at {CAL_TEMP_C:g} C, VDD33 {CAL_VDD33_V:g} V, "
                      f"D+ 0 V (nearest 3.3 V / 1500 ohm = 2.2 mA, tie to the lower code) and held through every point; "
                      f"calibration record {codes_from}")
    elif fixed_code is None:
        cal_points = [PvtPoint(die, CAL_TEMP_C, CAL_VDD33_V) for die in dies]
        rc, cal_record, cal_results = execute(
            ATTACH_CAL_EXPERIMENT, backend=backend, no_write=no_write, points=cal_points,
            subset_reason=(f"ATTACH calibration: one point per die at the declared condition "
                           f"({CAL_TEMP_C:g} C, VDD33 {CAL_VDD33_V:g} V / VDD "
                           f"{sg_corners.lv_rail_v(CAL_VDD33_V):g} V, D+ at 0 V); the PVT grid follows in rpu-attach"),
            allow_toolchain_drift=allow_toolchain_drift, record_hook=calibration_notes(
                {result.point.corner.name: int(result.measurements["cal_code"]) for result in cal_results
                 if result.status == "ok" and "cal_code" in result.measurements}),
        )
        codes, failed = {}, []
        for result in cal_results:
            if result.status != "ok" or "cal_code" not in result.measurements:
                failed.append(result.point.corner_id)
            else:
                codes[result.point.corner.name] = int(result.measurements["cal_code"])
        if failed or rc:
            raise CampaignError(f"calibration did not complete for: {', '.join(failed) or 'no die'}")
        provenance = (f"Codes selected once per die by {ATTACH_CAL_EXPERIMENT} at {CAL_TEMP_C:g} C, VDD33 {CAL_VDD33_V:g} V, "
                      f"D+ 0 V (nearest 3.3 V / 1500 ohm = 2.2 mA, tie to the lower code) and held through every point"
                      + (f"; calibration record {cal_record['record_id']}" if cal_record else ""))
    else:
        if not 0 <= int(fixed_code) <= CODE_MAX:
            raise CampaignError(f"--fixed-code must be 0..{CODE_MAX}")
        codes = {die.name: int(fixed_code) for die in dies}
        provenance = f"NEGATIVE CONTROL: no calibration, every die forced to code {int(fixed_code)}"
    table = ", ".join(f"{die.name}={codes[die.name]}" for die in dies)
    grid, params = attach_points(dies, temps, supplies, codes, opposing=False)
    rc, record, results = execute(
        experiment, backend=backend, no_write=no_write, points=grid, point_params=params,
        subset_reason=(f"Negative control for row ATTACH: the same bench with the trim fixed at code "
                       f"{int(fixed_code)} on every die, no calibration; it must fail at the resistor corners"
                       if fixed_code is not None else ""),
        notes=[provenance, f"Trim code by die: {table}"], allow_toolchain_drift=allow_toolchain_drift,
        record_hook=attach_notes,
    )
    for item in die_verdicts(results):
        print(f"{'pass' if item['pass'] else 'FAIL'} die {item['die']}: worst margin "
              f"{item['worst_margin'] * 100:.3f} % at {item['worst_point']}")
    if opposing:
        points, params = attach_points(dies, temps, supplies, codes, opposing=True)
        extra = [point for point in points if point not in grid]
        if extra:
            params = {point.corner_id: params[point.corner_id] for point in extra}
            rc_op, _, _ = execute(
                experiment, backend=backend, no_write=no_write, points=extra, point_params=params,
                subset_reason=("Opposing rail extremes (VDD33, VDD) = (3.0 V, 1.32 V) and (3.6 V, 1.08 V) at every "
                               "temperature: additional to the 45-point grid, listed separately"),
                notes=[provenance, f"Trim code by die: {table}"], allow_toolchain_drift=allow_toolchain_drift,
                record_hook=attach_notes,
            )
            rc |= rc_op
    return rc


def die_verdicts(results) -> list[dict]:
    """Per-die ATTACH verdicts from point results: worst envelope margin,
    the point it occurs at, and whether every point of the die passed."""
    dies: dict[str, list] = {}
    for result in results:
        dies.setdefault(result.point.corner.name, []).append(result)
    verdicts = []
    for name, rows in dies.items():
        margins = [(row.point.corner_id, row.measurements.get("env_margin_min")) for row in rows]
        finite = [(cid, value) for cid, value in margins if value is not None and math.isfinite(value)]
        worst = min(finite, key=lambda pair: pair[1]) if finite else ("", math.nan)
        passed = all(row.status == "ok" for row in rows) and len(finite) == len(rows) and die_verdict([v for _, v in finite])
        verdicts.append({"die": name, "points": len(rows), "pass": passed, "worst_margin": worst[1], "worst_point": worst[0]})
    return verdicts


def attach_notes(record: dict, results) -> None:
    """Add the per-die verdict lines to a record before it is written."""
    verdicts = die_verdicts(results)
    if not verdicts:
        return
    passed = sum(1 for item in verdicts if item["pass"])
    lines = [f"Die verdict (a die passes only if every one of its points is inside the envelope): "
             f"{passed} of {len(verdicts)} dies pass"]
    lines += [f"{item['die']}: {'pass' if item['pass'] else 'FAIL'}, {item['points']} points, "
              f"worst envelope margin {item['worst_margin'] * 100:.3f} % of the nominal current at {item['worst_point']}"
              for item in verdicts]
    record["evidence"]["notes"].extend(lines)
    record["_evidence_lines"].extend(f"- **Note**: {line}" for line in lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.campaign", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run", help="one experiment's PVT grid through klt sim")
    p_run.add_argument("experiment")
    p_run.add_argument("--backend", default="batch", choices=("batch", "local"))
    p_run.add_argument("--corners", default=None)
    p_run.add_argument("--temps", default=None)
    p_run.add_argument("--supplies", default=None)
    p_run.add_argument("--no-write", action="store_true")
    p_run.add_argument("--subset-reason", default="")
    p_run.add_argument("--supersedes", default="")
    p_run.add_argument("--allow-toolchain-drift", action="store_true")
    p_run.set_defaults(func=lambda a: run(
        a.experiment, backend=a.backend, corner_names=parse_corner_list(a.corners) if a.corners else None,
        temps=_floats(a.temps), supplies=_floats(a.supplies), no_write=a.no_write,
        subset_reason=a.subset_reason, supersedes=a.supersedes, allow_toolchain_drift=a.allow_toolchain_drift,
    ))
    p_mc = sub.add_parser("mismatch", help="seeded mismatch populations")
    p_mc.add_argument("experiment")
    p_mc.add_argument("--config", required=True)
    p_mc.add_argument("--backend", default="batch", choices=("batch", "local"))
    p_mc.add_argument("--no-write", action="store_true")
    p_mc.add_argument("--scale", type=float, default=1.0, help="negative control: multiplies the series termination")
    p_mc.add_argument("--label", default="", help="run only the population with this label")
    p_mc.add_argument("--binding-grid", type=Path, help="completed tx-line-drive corners/<record-id> bundle")
    p_mc.set_defaults(func=lambda a: mismatch(a.experiment, Path(a.config), backend=a.backend, no_write=a.no_write, scale=a.scale, label=a.label, binding_grid=a.binding_grid))
    p_at = sub.add_parser("attach", help="ATTACH: calibrate each die once, hold the code, grade every point")
    p_at.add_argument("experiment", nargs="?", default="rpu-attach")
    p_at.add_argument("--backend", default="batch", choices=("batch", "local"))
    p_at.add_argument("--corners", default=None, help="dies to qualify (default: all fifteen MOS x resistor corners)")
    p_at.add_argument("--temps", default=None)
    p_at.add_argument("--supplies", default=None)
    p_at.add_argument("--no-write", action="store_true")
    p_at.add_argument("--fixed-code", type=int, default=None, help="negative control: skip calibration and force this code")
    p_at.add_argument("--codes-from", default="", help="skip calibration and read the codes from this rpu-cal record")
    p_at.add_argument("--no-opposing", action="store_true", help="skip the opposing rail extremes")
    p_at.add_argument("--allow-toolchain-drift", action="store_true")
    p_at.set_defaults(func=lambda a: attach(
        a.experiment, backend=a.backend, no_write=a.no_write,
        corner_names=parse_corner_list(a.corners) if a.corners else None,
        temps=_floats(a.temps), supplies=_floats(a.supplies), fixed_code=a.fixed_code, codes_from=a.codes_from,
        opposing=not a.no_opposing, allow_toolchain_drift=a.allow_toolchain_drift))
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (CampaignError, PdkNotFound, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

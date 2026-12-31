"""Run one experiment's decks through ``klt sim`` and mint the harness record.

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
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from harness import toolchain as toolchain_mod
from harness.corners import (
    CORNERS,
    Corner,
    PvtPoint,
    build_grid,
    check_unique_artifact_ids,
    parse_corner_list,
    resolve_corners,
    select_corner_names,
    supply_points,
)
from harness.pdk import PdkNotFound
from harness.report import (
    EVIDENCE_DIR,
    analyze_results,
    build_record,
    finalize_bundle,
    git_provenance,
    matrix_conformance,
    reserve_record_id,
    write_netlist_snapshot,
    write_record,
)
from harness.runner import PointResult, _ERROR_RE, ngspice_version, parse_measurements
from harness.testbench import LIMIT_KEYS, Testbench, freeze
from sg13g2 import corners as sg_corners
from sg13g2.benches import (EXTRACTORS, OUTPUTS, RX_DELAY_METRICS, evaluate, extract_rpu_cal)
from sg13g2.deck import (LV_RAIL_DEFAULT, LV_RAIL_PARAM, RESISTOR_CENTRING_PDK_VERSION, RX_DIFF_DUT,
                         compose_deck, dut_path, load, require_resistor_centring_release, resistor_instances,
                         scale_param, uses_resistor_mismatch)
from sg13g2.pdk import find_sg13g2_pdk
from sg13g2.rpu import CAL_TEMP_C, CAL_VDD33_V, CODE_MAX

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent


#: Manifest parameter of a bench whose fragment takes VDD from ``vdd_lv``.
LV_VALUE_PARAM = "vdd_lv"


def lv_rail_override(tb, points, lv_rail: float | None = None,
                     lv_rails: dict[float, float] | None = None) -> dict:
    """Per-point LV-rail parameters for an opposing-rail run.

    The mandated pairs derive VDD from VDD33; a run at (3.0, 1.32) or
    (3.6, 1.08) V passes the independent rail explicitly, either one value for
    every point (``lv_rail``) or one per VDD33 (``lv_rails``). The bench must
    declare the parameter it overrides: otherwise the deck would ignore it and
    the record would claim a rail that was never applied.
    """
    if lv_rail is not None and lv_rails:
        raise CampaignError("give --lv-rail or --lv-rails, not both")
    if lv_rail is not None:
        lv_rails = {point.vdd: lv_rail for point in points}
    if not lv_rails:
        return {}
    if LV_RAIL_PARAM in tb.params:
        name = LV_RAIL_PARAM
    elif LV_VALUE_PARAM in tb.params:
        name = LV_VALUE_PARAM
    else:
        raise CampaignError(f"{tb.experiment}: the manifest declares neither {LV_RAIL_PARAM} nor "
                            f"{LV_VALUE_PARAM}, so an LV-rail override would not reach the deck")
    unknown = sorted(set(lv_rails) - {point.vdd for point in points})
    if unknown:
        raise CampaignError("LV rail override names a VDD33 the run does not sweep: "
                            + ", ".join(f"{v:g}" for v in unknown))
    return {point.corner_id: {name: repr(float(lv_rails[point.vdd]))}
            for point in points if point.vdd in lv_rails}


KLT = "klt"
UNIT_TIMEOUT_S = 900
MAX_WORKERS = 8
CAPACITY_WAIT_S = 600
MAX_CONCURRENT_JOBS = 5
#: Points above which a bundle keeps ``report.json`` gzipped.
MAX_REPORT_POINTS = 1000


class CampaignError(RuntimeError):
    """The run cannot start; nothing was written to the evidence tree."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resistor_model_note(pdk) -> str:
    """The sheet resistances the decks load, for a record to state.

    Read from the installed PDK's ``cornerRES.lib``: the PDK's copies
    disagree on ``rhigh``, so a resistor-dependent row names its source.
    """
    library = sg_corners.FAMILY_LIBS["res"]
    try:
        sheets = sg_corners.resistor_sheets(pdk)
        path = Path(pdk.path) / sg_corners.MODELS_DIR / library
    except (OSError, ValueError) as exc:
        return f"not read from the installed PDK: {exc}"
    rows = ", ".join(f"`{device}` {' / '.join(f'{sheets[section][device]:g}' for section in sg_corners.RES_SECTIONS)}"
                     for device in ("rppd", "rhigh"))
    return (f"{rows} ohm/sq at {' / '.join(sg_corners.RES_SECTIONS)}, read from {library} of "
            f"{pdk.variant} {pdk.version} (sha256 {_sha256(path)})")


def units_by_id(entries: list[dict]) -> dict[str, dict]:
    """Index a deck-list request or report without losing duplicate or absent IDs."""
    if not isinstance(entries, list) or not entries:
        raise CampaignError("expected a nonempty deck list")
    units = {}
    for entry in entries:
        cid = entry.get("id") if isinstance(entry, dict) else None
        if not isinstance(cid, str) or not cid or cid in units:
            raise CampaignError(f"missing or duplicate deck-list unit ID: {cid!r}")
        units[cid] = entry
    return units


def _batch_jobs(remote: dict, returned: set[str]) -> list[tuple[dict, set[str]]]:
    """Bind each returned unit to exactly one job in the klt report."""
    if not any(key in remote for key in ("shards", "shard_count", "shard_map")) and not remote.get("split"):
        return [({"remote": remote}, returned)]

    shards = remote.get("shards")
    count = remote.get("shard_count")
    if (not isinstance(shards, list) or not shards
            or ("shard_count" in remote and (type(count) is not int or count != len(shards)))):
        raise CampaignError("DR-0006 cannot verify batch worker PDKs from an incomplete shard report")
    jobs = []
    indices, job_ids, covered = set(), set(), set()
    for shard in shards:
        if not isinstance(shard, dict):
            raise CampaignError("DR-0006: missing shard identity")
        index, job_id, ids = shard.get("index"), shard.get("job_id"), shard.get("unit_ids")
        job_remote = shard.get("remote")
        if (type(index) is not int or index not in range(len(shards)) or index in indices
                or not isinstance(job_id, str) or not job_id.strip() or job_id in job_ids
                or ("remote" in shard and (not isinstance(job_remote, dict) or job_remote.get("job_id") != job_id))):
            raise CampaignError("DR-0006: missing, duplicate or inconsistent shard identity")
        if (not isinstance(ids, list) or not ids or not all(isinstance(cid, str) for cid in ids)
                or len(set(ids)) != len(ids) or covered.intersection(ids)):
            raise CampaignError(f"DR-0006: missing or overlapping unit IDs on batch job {job_id}")
        indices.add(index)
        job_ids.add(job_id)
        covered.update(ids)
        jobs.append((shard, set(ids)))
    if covered != returned:
        raise CampaignError("DR-0006: shard unit IDs do not cover exactly the returned units")
    return jobs


def verify_batch_resistor_release(report: dict, variant: str, requested: set[str] | None = None, *,
                                  selected: set[str] | None = None) -> str:
    """Verify the executed PDK on every job contributing a unit to the comparison."""
    version = RESISTOR_CENTRING_PDK_VERSION
    expected = hashlib.sha256(version.encode()).hexdigest()
    returned = set(units_by_id(report.get("units")))
    if "unit_count" in report and report["unit_count"] != len(returned):
        raise CampaignError("DR-0006: reported unit count differs from the returned units")
    if requested is not None and requested != returned:
        raise CampaignError("DR-0006: returned unit IDs differ from the requested units")
    if selected is not None and (not selected or not selected <= returned):
        raise CampaignError("DR-0006: selected unit is absent from the report")
    environment = report.get("environment")
    remote = environment.get("remote") if isinstance(environment, dict) else None
    jobs = _batch_jobs(remote if isinstance(remote, dict) else {}, returned)
    for number, (job, ids) in enumerate(jobs, 1):
        if selected is not None and selected.isdisjoint(ids):
            continue
        # Older split reports carry the same observed stamp directly on the shard.
        job_remote = job.get("remote")
        worker = job_remote.get("worker_environment") if isinstance(job_remote, dict) else None
        stamp = job.get("worker_pdk") if "remote" not in job else None
        if isinstance(worker, dict) and worker.get("capture") == "ok":
            stamp = worker.get("pdk")
        stamp = stamp if isinstance(stamp, dict) else {}
        job_id = job.get("job_id") if job_remote is None else job_remote.get("job_id")
        if not (stamp.get("variant") == variant
                and stamp.get("stamp_scope") == "executed"
                and stamp.get("models_staged") is False
                and stamp.get("stamp_scheme") == "store-version-sha256"
                and stamp.get("stamp_text") == f"store:{version}"
                and stamp.get("stamp_sha256") == expected):
            observed = {key: stamp.get(key) for key in ("variant", "stamp_text", "stamp_scope", "stamp_scheme",
                                                       "stamp_sha256")}
            raise CampaignError(
                f"DR-0006 requires verified {variant} {version} on batch job {number} ({job_id}). "
                f"Observed worker PDK stamp: {json.dumps(observed)}. No record written. "
                "Use a fleet with the pinned PDK and worker PDK capture, or run a local debug deck."
            )
        if not isinstance(job_id, str) or not job_id.strip():
            raise CampaignError("DR-0006: the executed PDK stamp has no batch job ID")
    scope = "each batch worker" if selected is None else "the selected units' batch workers"
    return f"{variant} {version} (executed PDK release verified on {scope})"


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
    tb, pdk, points, deck_dir: Path, *, style: str, point_params=None, seeds=None, num_threads: int = 1,
    design=None, prelude: tuple[str, ...] = (),
) -> list[dict]:
    """Compose every deck and return the request's ``decks[]`` entries.

    ``design`` is the DUT netlist to stage beside the decks; it defaults to
    the one the manifest names.
    """
    deck_dir.mkdir(parents=True, exist_ok=True)
    design = design if design is not None else dut_path(tb)
    staged_dut = deck_dir / design.name
    shutil.copyfile(design, staged_dut)
    shutil.copyfile(tb.include_path, deck_dir / tb.netlist.name)
    point_params = point_params or {}
    seeds = seeds or {}
    entries = []
    for point in points:
        cid = point.corner_id
        deck = compose_deck(
            tb, pdk, point, style=style, point_params=point_params.get(cid),
            seed=seeds.get(cid), design_path=staged_dut, num_threads=num_threads, prelude=prelude,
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


def lost_units(units: list[dict]) -> list[str]:
    """``id: code`` of the units the fleet lost (a refused, interrupted or
    killed job), as opposed to units whose simulation ran and failed."""
    lost = []
    for unit in units:
        codes = [str(d.get("code")) for d in unit.get("diagnostics") or []]
        code = next((c for c in codes if c.startswith("batch_") or c == "lost_shard"), None)
        if code and unit.get("status") != "pass":
            lost.append(f"{unit.get('id')}: {code}")
    return lost


def graded_names(checks: dict) -> list[str]:
    """Measurements with a numeric bound in the captured manifest, in declaration order."""
    return [name for name, spec in checks.items() if any(key in spec for key in LIMIT_KEYS)]


def collect(tb, points, units: list[dict], outdir: Path, bundle: Path | None,
            derived: tuple[str, ...] = ()) -> list[PointResult]:
    """Turn klt units into harness point results, deriving waveform metrics."""
    experiment = tb.experiment
    extractor = EXTRACTORS[experiment]
    # Named stress and rail-current prints in the analysis block are also
    # evidence, even when the manifest assigns them no numerical limit.
    required = set(tb.measure)
    optional_delays = set(RX_DELAY_METRICS).difference(graded_names(tb.checks))
    for command in tb.analyses:
        tokens = command.lower().split()
        if tokens[:1] == ["print"]:
            required.update(name[2:] for name in tokens[1:] if name.startswith("m_") and name.isidentifier())
    # ``derived`` metrics are not read from one unit: the caller's ``annotate``
    # adds them once every unit is in.
    required -= set(derived)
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
        notes = []
        if measurements.get("tpd_unanswered", 0.0) > 0:
            # The output never changed state after a +-200 mV step, so no
            # delay exists for that direction. Only a report-only delay may
            # be absent. The level the step left is still graded.
            excused = [name for name in missing if name in optional_delays]
            missing = [name for name in missing if name not in optional_delays]
            if excused:
                notes.append("no delay derived for " + ", ".join(excused))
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
            deck=deck_ref, log=log_ref, message="; ".join([*problems, *notes]),
        ))
    return results


#: The graded columns ``metrics.csv`` writes first, in the order every
#: retained header of the TX line-drive benches carries them. Those manifests
#: list the same checks in another order; every other bench's manifest order
#: is its retained order.
LINE_DRIVE_GRADED_COLUMNS: tuple[str, ...] = (
    "voh_p", "voh_m", "voh_p_note", "voh_m_note",
    "vol_p", "vol_m", "vol_p_note", "vol_m_note",
    "z_hi_p", "z_hi_m", "z_lo_p", "z_lo_m",
    "rf_ratio_p_min", "rf_ratio_p_max", "rf_ratio_m_min", "rf_ratio_m_max",
    "xc_jk", "xc_kj", "xc_jk2", "reversal_frac_max",
    "state_high_min", "state_low_max", "iv_hi_p_excess", "iv_hi_m_excess",
    "iv_lo_p_excess", "iv_lo_m_excess", "t_p_kj", "t_p_se0j",
    "t_m_jk", "t_m_jk2", "t_m_se0k", "t_p_jk",
    "t_p_jse0", "t_p_jk2", "t_m_kj", "t_m_kse0",
)
GRADED_COLUMN_ORDER: dict[str, tuple[str, ...]] = {
    experiment: LINE_DRIVE_GRADED_COLUMNS for experiment in ("tx-line-drive", "tx-mismatch", "tx-param-check")
}


def graded_columns(experiment: str, checks: dict) -> list[str]:
    """The graded metric names of a bench in its CSV column order: the
    retained order first, then any check added to the manifest since."""
    recorded = GRADED_COLUMN_ORDER.get(experiment, ())
    graded = graded_names(checks)
    return [name for name in recorded if name in graded] + [name for name in graded if name not in recorded]


def export_metrics(bundle: Path, tb, results, *, optional_metrics: tuple[str, ...] = (),
                   bind_decks: bool = False) -> Path:
    """Write every point's metrics to ``metrics.csv`` beside the record's
    bundle, so a large population's per-trial values survive without its
    waveforms.

    The columns and the limits come from ``tb``, the testbench the run froze:
    a manifest edited while its decks ran cannot drop or add a column here,
    nor move the limit a verdict was graded against. RX mismatch rows carry
    the digest of the deck that produced them for population replay.
    """
    graded = graded_columns(tb.experiment, tb.checks)
    # The graded metrics first, then every other measurement of the bench:
    # a report-only value (leakage, stress, capacitance) must survive here
    # too when the bundle drops its per-point files.
    names = graded + [name for name in tb.measure if name not in graded]
    path = bundle / "metrics.csv"
    with path.open("w", newline="") as handle:
        fields = ["corner_id", "status", "verdict", *names]
        if bind_decks:
            fields.append("deck_sha256")
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for result in results:
            row = {"corner_id": result.point.corner_id, "status": result.status, "verdict": "error"}
            if result.status == "ok":
                failures = evaluate(tb.checks, result.measurements, optional_metrics=optional_metrics)
                row["verdict"] = "fail" if failures else "pass"
                row.update({name: result.measurements[name] for name in names if name in result.measurements})
            if bind_decks:
                row["deck_sha256"] = _sha256(bundle / result.deck)
            writer.writerow(row)
    return path


#: Points above which a bundle keeps its per-point decks, logs and waveform
#: files in ``points.tar.gz`` instead of file by file.
MAX_INLINE_POINTS = 100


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


def gzip_report(path: Path) -> None:
    """Keep a very large ``klt sim`` report compressed."""
    if path.is_file():
        path.with_name(path.name + ".gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
        path.unlink()


def _fleet_summary(remote: dict) -> str:
    """The record's ``Fleet`` line. A split run has one block per job; the
    record keeps each job's identity and the report keeps the rest."""
    jobs = remote.get("fleet")
    if not jobs:
        return json.dumps(remote, sort_keys=True)
    keep = ("job_id", "instance_type", "state", "exit_code", "elapsed_seconds", "runner_klt_version")
    return json.dumps({"jobs": [{key: job.get(key) for key in keep} for job in jobs]}, sort_keys=True)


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
    experiment: str | Testbench,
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
    lv_rail: float | None = None,
    seeds=None,
    lv_rails: dict[float, float] | None = None,
    extra=None,
    notes=None,
    allow_toolchain_drift: bool = False,
    result_notes=None,
    max_units_per_job: int | None = None,
    derived: tuple[str, ...] = (),
    optional_metrics: tuple[str, ...] = (),
    annotate=None,
    bundle_hook=None,
    prelude: tuple[str, ...] = (),
    require_fleet_results: bool = False,
) -> tuple[int, dict | None, list[PointResult]]:
    """Run one experiment's points and return ``(exit status, record, results)``.

    A loaded testbench supplies its captured manifest and fragment bytes.
    Passing a name captures the fixture at run entry.
    The exit status is what :func:`run` returns; ``record`` is the record
    dict of a recorded run (``None`` for ``--no-write``) and ``results`` the
    per-point results, so a caller such as the ATTACH calibration can read a
    measurement back before it composes the next run. Both callbacks receive
    an independent view of the captured testbench first. ``result_notes(tb,
    results)`` turns the results into extra record notes (the per-die
    ATTACH verdict) and ``annotate(tb,
    results)`` adds the ``derived`` metrics that need more than one unit.
    ``optional_metrics`` names measurements a control does not make, such
    as calibration metrics at a fixed code. Their CSV cells remain blank.
    ``max_units_per_job`` splits a large batch request into several jobs;
    ``bundle_hook(bundle, results)`` writes extra evidence.
    ``prelude`` are control lines every deck runs before its analyses.
    ``require_fleet_results`` writes no record when the fleet lost any unit,
    so a population never counts an infrastructure loss as a failed seed.
    """
    tb = experiment.captured_copy() if isinstance(experiment, Testbench) else load(SIM_DIR / experiment)
    experiment = tb.experiment
    if experiment not in EXTRACTORS:
        raise CampaignError(f"{experiment}: no bench extractor registered")
    design = dut_path(tb)
    if LV_RAIL_PARAM in tb.params and tb.params[LV_RAIL_PARAM] != LV_RAIL_DEFAULT:
        raise CampaignError(f"{experiment}: manifest 'params' must leave {LV_RAIL_PARAM} at {LV_RAIL_DEFAULT}")
    sg_corners.register_corners()
    points = points if points is not None else build_points(tb, corner_names, temps, supplies)
    # Before anything is reserved or written: points sharing an id would
    # overwrite each other's deck and log. ``collect`` only sees duplicate
    # *results*, after the run.
    check_unique_artifact_ids(points)
    overrides = lv_rail_override(tb, points, lv_rail, lv_rails)
    if overrides:
        point_params = {**(point_params or {})}
        for cid, params in overrides.items():
            point_params[cid] = {**point_params.get(cid, {}), **params}
    if lv_rails:
        notes = [*(notes or []), "Opposing rail extremes: VDD is forced to "
                 + ", ".join(f"{vdd33:g} V -> {vdd:g} V" for vdd33, vdd in sorted(lv_rails.items()))
                 + " instead of the mandated pairing; listed separately from the 45-point grid."]
    pdk = find_sg13g2_pdk()
    ngspice = ngspice_version()
    pins = toolchain_mod.load_pins(SIM_DIR)
    pdk_version = pdk.version
    drifts = toolchain_mod.check(pdk_version, ngspice, sys.version.split()[0], pins)
    if drifts and not allow_toolchain_drift:
        raise CampaignError("toolchain drift (pass --allow-toolchain-drift to override):\n  " + "\n  ".join(map(str, drifts)))
    resistor_mismatch = any(uses_resistor_mismatch(point) for point in points)
    if resistor_mismatch:
        require_resistor_centring_release(pdk_version)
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
    entries = write_decks(tb, pdk, points, deck_dir, style="klt", point_params=point_params, seeds=seeds,
                          prelude=prelude)
    resistor_count = 0
    resistor_evidence = {}
    if resistor_mismatch:
        resistor_count = len(resistor_instances(
            (deck_dir / design.name).read_text(), (deck_dir / tb.netlist.name).read_text()))
        resistor_evidence["Resistor centring"] = (
            f"local-mismatch counts re-centred (drawn - 1) on {resistor_count} resistor instance(s), DR-0006"
        )
    # ``threads_per_worker`` is deliberately absent: every deck pins
    # ``set num_threads=1`` itself, and the fleet runner image (klt 0.10.0)
    # refuses a request that carries the option (batch_runner_feature_unsupported).
    request = {
        "backend": backend,
        "models": {"pdk": pdk.variant},
        "decks": entries,
        "options": {"max_workers": MAX_WORKERS, "timeout_s": UNIT_TIMEOUT_S},
        "batch": {"capacity_wait_s": CAPACITY_WAIT_S,
                  **({"max_units_per_job": max_units_per_job, "max_concurrent_jobs": MAX_CONCURRENT_JOBS}
                     if max_units_per_job and len(entries) > max_units_per_job else {})},
    }
    request_path = work_root / "request.json"
    request_path.write_text(json.dumps(request, indent=2))
    transcript_path = work_root / "transcript.log"
    print(f"submitting {len(entries)} deck(s) to {backend}; decks in {deck_dir}", flush=True)
    with transcript_path.open("w") as transcript:
        report = run_klt(request_path, backend, outdir, work_root / "report.json", transcript.write, pdk=pdk)
    units = report.get("units") or []
    lost = lost_units(units) if require_fleet_results else []
    if lost:
        raise CampaignError(f"the fleet returned no result for {len(lost)} of {len(points)} unit(s) "
                            f"({lost[0]}); no record written, run again")
    if backend == "batch" and resistor_count:
        resistor_evidence["Resistor centring PDK"] = verify_batch_resistor_release(
            report, pdk.variant, {point.corner_id for point in points})
    results = collect(tb, points, units, outdir, bundle, derived + optional_metrics)
    if annotate is not None:
        annotate(deepcopy(tb), results)
    if bundle is not None and bundle_hook is not None:
        bundle_hook(bundle, results)
    if bundle is not None and (matrix["full"] or len(points) > MAX_INLINE_POINTS):
        export_metrics(bundle, tb, results, optional_metrics=optional_metrics,
                       bind_decks=experiment == "rx-mismatch" and bool(resistor_count))
    if record_id is None:
        return report_disposable(tb, points, results), None, results

    # Archive and hash the staged input that the decks included. The live
    # design may have changed since submission.
    archived_dut = bundle / design.name
    shutil.copyfile(deck_dir / design.name, archived_dut)
    remote = report.get("environment") or {}
    extra = {
        **tb.evidence.extra,
        "klt sim status": report.get("status"),
        "Fleet": _fleet_summary(remote.get("remote") or {}),
        "Engine version": str(remote.get("engine_version")),
        "klt version": str(remote.get("klt_version")),
        "Resistor model": resistor_model_note(pdk),
        **resistor_evidence,
        "DUT netlist": f"design/{design.name} sha256 {_sha256(archived_dut)}",
        "Deck list request": f"{EVIDENCE_DIR}/{record_id}/_batch/request.json",
        **(extra or {}),
    }
    if lv_rail is not None:
        extra["VDD override"] = (f"{float(lv_rail):g} V on every point (opposing rail extreme); "
                                 f"the deck header names the actual rail")
    evidence_notes = [*tb.evidence.notes, *(notes or [])]
    if result_notes:
        evidence_notes.extend(result_notes(deepcopy(tb), results))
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
    if len(points) > MAX_REPORT_POINTS:
        gzip_report(work_root / "report.json")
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


BINDING_GROUPS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "TX-DC": (("voh_", "vol_"), ("min", "max")),
    "TX-Z": (("z_", "iv_"), ("min", "max")),
    "TX-EDGE lower": (("t_", "xc_", "rf_ratio_", "reversal_"), ("min",)),
    "TX-EDGE upper": (("t_", "xc_", "rf_ratio_", "reversal_"), ("max",)),
    # RX-DIFF binds on the trip-point magnitude: the common mode and corner
    # that need the most differential to make either decision.
    "RX-DIFF": (("trip_hi_mv_max", "trip_lo_mv_max"), ("max",)),
    # RX-SE: trip voltages in volts, output levels as a fraction of VDD.
    "RX-SE": (("vt_", "rxlo_", "rxhi_", "rxse0_"), ("min", "max")),
}


def binding_margin(group, metrics, checks):
    """Smallest signed clearance to a limit, with its metric and bound."""
    prefixes, bounds = BINDING_GROUPS[group]
    margins = []
    for name, spec in checks.items():
        if not name.startswith(prefixes):
            continue
        for bound in bounds:
            if bound in spec:
                limit = spec[bound]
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
    if not margins:
        raise CampaignError(f"binding group {group!r} names no metric of this bench")
    return min(margins)


def resolve_bindings(populations, bundle: Path, experiment: str = "tx-line-drive"):
    """Pin each binding population to the least margin on a corrected full grid.

    ``bundle`` is a PVT record bundle, ``sim/<experiment>/corners/<record-id>``.
    A mismatch bench's manifest differs from the PVT bench whose fixture it
    shares, so the PVT experiment is read from the bundle's path;
    ``experiment`` is only the fallback for a bundle outside that layout.
    """
    bundle = Path(bundle)
    grid = bundle.parent.parent.name if bundle.parent.name == EVIDENCE_DIR else ""
    source = grid if grid in EXTRACTORS else experiment
    tb = load(SIM_DIR / source)
    design = dut_path(tb)
    frozen = bundle / "_batch/frozen"
    for path, expected in ((frozen / "tb.json", tb.captured_manifest()),
                           (frozen / tb.netlist.name, tb.captured_netlist()),
                           (bundle / design.name, design.read_bytes())):
        if path.read_bytes() != expected:
            raise CampaignError(f"{path} differs from the current {source} fixture or DUT")
    checks = tb.checks
    points = build_points(tb, None, None, None)
    with (bundle / "metrics.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_id = {row["corner_id"]: row for row in rows}
    if (len(rows) != len(points) or any(row["status"] != "ok" for row in rows)
            or set(by_id) != {p.corner_id for p in points}):
        raise CampaignError("binding selection requires a completed full PVT grid")
    graded = graded_names(checks)
    measured = []
    for point in points:
        row = by_id[point.corner_id]
        metrics = {}
        for name in graded:
            try:
                value = float(row[name])
            except (KeyError, TypeError, ValueError) as exc:
                raise CampaignError(f"{point.corner_id}: binding grid needs a numeric {name}") from exc
            if not math.isfinite(value):
                raise CampaignError(f"{point.corner_id}: binding grid has a nonfinite measurement for {name}")
            metrics[name] = value
        measured.append((point, metrics))
    for pop in populations:
        group = pop.get("binding")
        if group:
            margin, point = min(((binding_margin(group, m, checks), p) for p, m in measured),
                                key=lambda pair: pair[0])
            gap, name, bound = margin
            pop.update(corner=point.corner.name, temp_c=point.temp_c, vdd33=point.vdd,
                       source=f"{bundle.name}: {point.corner_id}, {name} {bound}, margin {gap:.6g}")


def negative_control(experiment: str, scale: float = 1.0, offset_mv: float = 0.0) -> dict[str, str]:
    """The DUT instance parameters of a negative control.

    The differential receiver adds an input-referred offset ``offset_mv`` in
    series with D- (known to move the trip point past 200 mV). Every other
    leaf multiplies its own control parameter by ``scale`` (series
    termination, input NMOS width). The controlled population must come back
    ``fail``.
    """
    tb = load(SIM_DIR / experiment)
    if dut_path(tb) == RX_DIFF_DUT:
        return {"vos_mv": repr(float(offset_mv))}
    if offset_mv:
        raise CampaignError(f"{experiment}: --offset-mv applies to the differential receiver only")
    return {scale_param(tb): repr(scale)}


def mismatch(
    experiment: str, config_path: Path, *, backend: str, no_write: bool = False, scale: float = 1.0,
    offset_mv: float = 0.0, label: str = "", binding_grid: Path | None = None,
    supersedes: str = "", supersede_reason: str = "",
) -> int:
    """Monte-Carlo populations of ``config_path`` through the same gate.

    ``experiment`` is a bench directory whose fragment and manifest match a
    PVT experiment (``EXTRACTORS`` maps it to the same extractor); its
    ``campaign.json`` lists populations as ``label``, ``corner`` (the PVT
    corner whose mismatch twin is used), ``temp_c``, ``vdd33``, ``count``,
    ``first_seed`` and optional ``mm_en`` (0 forces nominal instances for the
    parameter check). ``scale`` multiplies the leaf's negative-control
    parameter (:func:`sg13g2.deck.scale_param`): the negative control runs a
    population with a scale known to violate a row limit and must come back
    ``fail``.
    """
    sg_corners.register_corners()
    config = json.loads(config_path.read_text())
    populations = [p for p in config["populations"] if not label or p["label"] == label]
    if not populations:
        raise CampaignError(f"unknown population label {label!r}")
    if supersedes and (len(populations) != 1 or not supersede_reason.strip()):
        raise CampaignError("--supersedes replaces one record: select one population with --label and give --supersede-reason")
    if binding_grid is not None and any("binding" in p for p in populations):
        resolve_bindings(populations, binding_grid, experiment)
    if any("corner" not in p for p in populations):
        raise CampaignError("supply --binding-grid with the corrected 45-point grid of this bench")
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
            params[point.corner_id] = {"mc_seed": seed, "mm_en": mm_en, **negative_control(experiment, scale, offset_mv)}
            seeds[point.corner_id] = seed
        tag = population["label"]
        control = negative_control(experiment, scale, offset_mv)
        rc |= run(
            experiment, backend=backend, no_write=no_write, points=points, point_params=params, seeds=seeds,
            subset_reason=f"Monte-Carlo population {tag}: {count} seeds at one PVT point, not a PVT grid"
            + (f"; supersedes {supersedes}: {supersede_reason.strip()}" if supersedes else ""),
            supersedes=supersedes,
            notes=[f"Population {tag}: corner {corner.name}, {temp:g} C, VDD33 {rail} V, VDD {sg_corners.lv_rail_v(rail)} V, "
                   f"seeds {first}..{first + count - 1}, mm_en {mm_en}, "
                   + ", ".join(f"{k} {v}" for k, v in control.items())],
            extra={**({"Binding grid": population["source"]} if "source" in population else {}),
                   "Mismatch sections": " ".join(mm.sections), "Seeds": f"{first}..{first + count - 1}",
                   "Sample count": str(count), "mm_en": str(mm_en), **control},
        )
    return rc


ATTACH_CAL_EXPERIMENT = "rpu-cal"
ATTACH_GRID_EXPERIMENT = "rpu-attach"


def attach_points(dies, temps, supplies, codes: dict[str, int]) -> tuple[list[PvtPoint], dict]:
    """The ATTACH points of ``dies`` with each die's trim code as a parameter.

    ``codes[die.name]`` goes on every point of that die, so a code is a
    parameter of the deck, never an edit of the netlist.
    """
    points = list(build_grid(dies, temps, supplies))
    return points, {point.corner_id: {"rpu_code": codes[point.corner.name]} for point in points}


def codes_from_record(record_id: str) -> dict[str, int]:
    """Per-die trim codes read back from a recorded calibration's retained
    sweeps, so the grid can be run or re-run without simulating the
    calibration again."""
    bundle = SIM_DIR / ATTACH_CAL_EXPERIMENT / EVIDENCE_DIR / record_id
    units = sorted(path for path in bundle.glob("*/cal.txt*") if path.parent.name != "_batch")
    if not units:
        raise CampaignError(f"{record_id}: no retained calibration sweeps under {bundle}")
    return {path.parent.name.rsplit("_", 2)[0]: int(extract_rpu_cal(path.parent)["cal_code"]) for path in units}


def calibration_notes(tb, results) -> list[str]:
    """The selected code of every die, for the calibration record."""
    table = ", ".join(f"{result.point.corner.name}={int(result.measurements['cal_code'])}" for result in results
                      if result.status == "ok" and "cal_code" in result.measurements)
    return [f"Selected trim code by die: {table}"] if table else []


def attach_codes(dies, *, backend, no_write, fixed_code, codes_from, allow_toolchain_drift) -> tuple[dict[str, int], str]:
    """Each die's trim code and the provenance line that says where it came from.

    Fixed trim, calibrated once. Without ``fixed_code`` every die is
    calibrated at the declared condition (25 C, VDD33 3.3 V, D+ at 0 V) by
    the ``rpu-cal`` bench, or read back from a recorded calibration
    (``codes_from``), and that one code is then held through every supply,
    temperature and D+ voltage point of the die. ``fixed_code`` forces one
    code on every die with no calibration: the negative control.
    """
    selection = (f"Codes selected once per die by {ATTACH_CAL_EXPERIMENT} at {CAL_TEMP_C:g} C, "
                 f"VDD33 {CAL_VDD33_V:g} V, D+ 0 V (nearest 3.3 V / 1500 ohm = 2.2 mA, tie to the lower code) "
                 "and held through every point")
    if fixed_code is not None:
        if not 0 <= int(fixed_code) <= CODE_MAX:
            raise CampaignError(f"--fixed-code must be 0..{CODE_MAX}")
        return ({die.name: int(fixed_code) for die in dies},
                f"NEGATIVE CONTROL: no calibration, every die forced to code {int(fixed_code)}")
    if codes_from:
        recorded = codes_from_record(codes_from)
        missing = [die.name for die in dies if die.name not in recorded]
        if missing:
            raise CampaignError(f"calibration record {codes_from} has no code for: {', '.join(missing)}")
        return ({die.name: recorded[die.name] for die in dies}, f"{selection}; calibration record {codes_from}")
    rc, cal_record, cal_results = execute(
        ATTACH_CAL_EXPERIMENT, backend=backend, no_write=no_write,
        points=[PvtPoint(die, CAL_TEMP_C, CAL_VDD33_V) for die in dies],
        subset_reason=(f"ATTACH calibration: one point per die at the declared condition "
                       f"({CAL_TEMP_C:g} C, VDD33 {CAL_VDD33_V:g} V / VDD "
                       f"{sg_corners.lv_rail_v(CAL_VDD33_V):g} V, D+ at 0 V); the PVT grid follows in rpu-attach"),
        allow_toolchain_drift=allow_toolchain_drift, result_notes=calibration_notes,
    )
    codes, failed = {}, []
    for result in cal_results:
        if result.status == "ok" and "cal_code" in result.measurements:
            codes[result.point.corner.name] = int(result.measurements["cal_code"])
        else:
            failed.append(result.point.corner_id)
    if failed:
        raise CampaignError(f"calibration did not complete for: {', '.join(failed)}")
    if rc:
        if cal_record:
            raise CampaignError(f"calibration record {cal_record['record_id']} is {cal_record['status']}")
        raise CampaignError("a die failed its calibration checks")
    # A --no-write calibration leaves no record to cite.
    return codes, f"{selection}" + (f"; calibration record {cal_record['record_id']}" if cal_record else "")


def die_verdicts(results, checks: dict) -> list[dict]:
    """Per-die ATTACH verdicts from point results: the point count, the worst
    envelope margin, the point it occurs at, and whether the die passes.

    A die passes only if every one of its points completed and sits inside
    every limit of ``checks``, the captured checks of the bench: the
    envelope margin and the attach time. A missing or nonfinite margin fails the die.
    """
    dies: dict[str, list] = {}
    for result in results:
        dies.setdefault(result.point.corner.name, []).append(result)
    verdicts = []
    for name, rows in dies.items():
        # Paired by position, not by id: an opposing-rail point shares its
        # id with the paired-rail point of the same VDD33.
        margins = [(row.point.corner_id, row.measurements.get("env_margin_min")) for row in rows]
        graded = [(cid, value) for cid, value in margins if value is not None and math.isfinite(value)]
        worst_id, worst = min(graded, key=lambda pair: pair[1]) if graded else ("", math.nan)
        passed = (len(graded) == len(rows)
                  and all(row.status == "ok" and not evaluate(checks, row.measurements) for row in rows))
        verdicts.append({"die": name, "points": len(rows), "pass": passed, "worst_margin": worst, "worst_point": worst_id})
    return verdicts


def attach_notes(verdicts) -> list[str]:
    """The per-die verdict of one ATTACH run, as record notes."""
    if not verdicts:
        return []
    passed = sum(1 for item in verdicts if item["pass"])
    return [f"Die verdict (a die passes only if every one of its points is inside the envelope and meets "
            f"the attach time): {passed} of {len(verdicts)} dies pass"] + [
        f"{item['die']}: {'pass' if item['pass'] else 'FAIL'}, {item['points']} points, worst envelope margin "
        f"{item['worst_margin'] * 100:.3f} % of the nominal current at {item['worst_point']}"
        for item in verdicts]


def attach(
    experiment: str = ATTACH_GRID_EXPERIMENT,
    *,
    backend: str,
    no_write: bool = False,
    corner_names: list[str] | None = None,
    temps: list[float] | None = None,
    supplies: list[float] | None = None,
    fixed_code: int | None = None,
    codes_from: str = "",
    opposing: bool = True,
    supersedes: str = "",
    allow_toolchain_drift: bool = False,
) -> int:
    """ATTACH qualification: calibrate each die once, hold its code, grade
    every operating point, and fail unless every die passes everywhere.

    The paired-rail grid is one record: the 45-point matrix at each of the
    three resistor sections (135 points). Each opposing rail extreme,
    (3.0 V, 1.32 V) and (3.6 V, 1.08 V), is a record of its own, labelled a
    subset. ``supersedes`` names the paired-rail record this run replaces.
    """
    sg_corners.register_corners()
    dies = resolve_corners(corner_names if corner_names is not None else [die.name for die in sg_corners.dies()])
    codes, provenance = attach_codes(dies, backend=backend, no_write=no_write, fixed_code=fixed_code,
                                     codes_from=codes_from, allow_toolchain_drift=allow_toolchain_drift)
    tb = load(SIM_DIR / experiment)
    temps = temps if temps else list(tb.temperatures_c)
    supplies = supplies if supplies else supply_points(tb.nominal_supply_v, tb.supply_tolerance)
    table = ", ".join(f"{die.name}={codes[die.name]}" for die in dies)
    notes = [provenance, f"Trim code by die: {table}"]
    passing_dies = {die.name for die in dies}

    def run_grid(bench, rails, where, **kwargs):
        points, params = attach_points(dies, temps, rails, codes)
        verdicts = []

        def grade(captured, results):
            verdicts.extend(die_verdicts(results, captured.checks))

        rc, _, _ = execute(bench, backend=backend, no_write=no_write, points=points, point_params=params,
                           notes=notes, allow_toolchain_drift=allow_toolchain_drift, annotate=grade,
                           result_notes=lambda _tb, _results: attach_notes(verdicts), **kwargs)
        passing_dies.intersection_update(item["die"] for item in verdicts if item["pass"])
        for item in verdicts:
            print(f"{'pass' if item['pass'] else 'FAIL'} die {item['die']} ({where}): {item['points']} points, "
                  f"worst margin {item['worst_margin'] * 100:.3f} % at {item['worst_point']}")
        return rc

    control = fixed_code is not None
    rc = run_grid(tb, supplies, f"negative control, code {fixed_code}" if control else "paired rails",
                  subset_reason=(f"Negative control for row ATTACH: the same bench with the trim fixed at code "
                                 f"{fixed_code} on every die, no calibration; it must fail at the resistor corners"
                                 if control else ""), supersedes=supersedes)
    if opposing and not control:
        for vdd33, vdd_lv in sg_corners.OPPOSING_RAILS_V:
            if vdd33 in supplies:
                rc |= run_grid(load(SIM_DIR / experiment), [vdd33], f"VDD33 {vdd33:g} V, VDD {vdd_lv:g} V",
                               lv_rail=vdd_lv, subset_reason=(
                                   f"Opposing rail extreme (VDD33, VDD) = ({vdd33:g} V, {vdd_lv:g} V) at every "
                                   "temperature: additional to the 45-point grid, listed separately"))
    print(f"ATTACH: {len(passing_dies)} of {len(dies)} dies pass every one of their points")
    return rc or int(len(passing_dies) != len(dies))


def _lv_rails(text: str | None) -> dict[float, float] | None:
    """``"3.0:1.32,3.6:1.08"`` -> ``{3.0: 1.32, 3.6: 1.08}``."""
    if not text:
        return None
    rails = {}
    for part in text.split(","):
        vdd33, _, vdd = part.partition(":")
        if not vdd:
            raise CampaignError(f"--lv-rails wants VDD33:VDD pairs, got {part!r}")
        rails[float(vdd33)] = float(vdd)
    return rails


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.campaign", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run", help="one experiment's PVT grid through klt sim")
    p_run.add_argument("experiment")
    p_run.add_argument("--backend", default="batch", choices=("batch", "local"))
    p_run.add_argument("--corners", default=None)
    p_run.add_argument("--temps", default=None)
    p_run.add_argument("--supplies", default=None)
    p_run.add_argument("--lv-rails", default=None,
                       help="opposing rail extremes: VDD33:VDD pairs, e.g. 3.0:1.32,3.6:1.08 (overrides the paired VDD)")
    p_run.add_argument("--no-write", action="store_true")
    p_run.add_argument("--subset-reason", default="")
    p_run.add_argument("--supersedes", default="")
    p_run.add_argument("--allow-toolchain-drift", action="store_true")
    p_run.add_argument("--lv-rail", type=float, default=None,
                       help="VDD in volts for every point (opposing rail extreme); default derives it from VDD33")
    p_run.set_defaults(func=lambda a: run(
        a.experiment, backend=a.backend, corner_names=parse_corner_list(a.corners) if a.corners else None,
        temps=_floats(a.temps), supplies=_floats(a.supplies), no_write=a.no_write,
        subset_reason=a.subset_reason, supersedes=a.supersedes, allow_toolchain_drift=a.allow_toolchain_drift,
        lv_rail=a.lv_rail, lv_rails=_lv_rails(a.lv_rails),
    ))
    p_mc = sub.add_parser("mismatch", help="seeded mismatch populations")
    p_mc.add_argument("experiment")
    p_mc.add_argument("--config", required=True)
    p_mc.add_argument("--backend", default="batch", choices=("batch", "local"))
    p_mc.add_argument("--no-write", action="store_true")
    p_mc.add_argument("--scale", type=float, default=1.0,
                      help="negative control: multiplies the leaf's control parameter (series termination, input NMOS width)")
    p_mc.add_argument("--offset-mv", type=float, default=0.0, help="negative control (rx-diff): input-referred offset in mV in series with D-")
    p_mc.add_argument("--label", default="", help="run only the population with this label")
    p_mc.add_argument("--binding-grid", type=Path, help="completed corners/<record-id> bundle of this bench's 45-point grid")
    p_mc.add_argument("--supersedes", default="", help="record id this population replaces (needs --label)")
    p_mc.add_argument("--supersede-reason", default="")
    p_mc.set_defaults(func=lambda a: mismatch(a.experiment, Path(a.config), backend=a.backend, no_write=a.no_write, scale=a.scale, offset_mv=a.offset_mv, label=a.label, binding_grid=a.binding_grid, supersedes=a.supersedes, supersede_reason=a.supersede_reason))
    p_at = sub.add_parser("attach", help="ATTACH: calibrate each die once, hold the code, grade every point")
    p_at.add_argument("experiment", nargs="?", default=ATTACH_GRID_EXPERIMENT)
    p_at.add_argument("--backend", default="batch", choices=("batch", "local"))
    p_at.add_argument("--corners", default=None, help="dies to qualify (default: all fifteen MOS x resistor corners)")
    p_at.add_argument("--temps", default=None)
    p_at.add_argument("--supplies", default=None)
    p_at.add_argument("--no-write", action="store_true")
    p_at.add_argument("--fixed-code", type=int, default=None, help="negative control: skip calibration and force this code")
    p_at.add_argument("--codes-from", default="", help="skip calibration and read the codes from this rpu-cal record")
    p_at.add_argument("--no-opposing", action="store_true", help="skip the opposing rail extremes")
    p_at.add_argument("--supersedes", default="", help="the paired-rail record this run replaces")
    p_at.add_argument("--allow-toolchain-drift", action="store_true")
    p_at.set_defaults(func=lambda a: attach(
        a.experiment, backend=a.backend, no_write=a.no_write,
        corner_names=parse_corner_list(a.corners) if a.corners else None,
        temps=_floats(a.temps), supplies=_floats(a.supplies), fixed_code=a.fixed_code, codes_from=a.codes_from,
        opposing=not a.no_opposing, supersedes=a.supersedes, allow_toolchain_drift=a.allow_toolchain_drift))
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (CampaignError, PdkNotFound, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

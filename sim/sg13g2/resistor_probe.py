"""Recorded probe of the PDK resistor mismatch centring (DR-0006).

Every resistor geometry the designs instantiate (and one ``rsil``, which no
design uses yet) is biased at 0.1 V, standalone, on each resistor section:

``plain``    the ``res_*`` section, the reference;
``off``      ``res_*_mismatch``, ``mm_ok = 0``, re-centred: must equal plain;
``shipped``  the same without re-centring: must *not* equal plain, which shows
             that ``off`` would fail if the one-sigma offset remained;
``draws``    ``res_typ_mismatch``, ``mm_ok = 1``, re-centred, one deck that
             loops ``setseed`` / ``reset`` over the seeds: the counts in
             effect must be centred on zero with unit spread, differ between
             seeds and repeat for the same seed.

The re-centring lines are the ones ``compose_deck`` writes into the benches'
decks. Run from ``sim/``: ``python3 -m sg13g2.resistor_probe``.
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import re
import statistics
import tarfile
from pathlib import Path

from harness.report import finalize_bundle, git_provenance, reserve_record_id
from harness.runner import ngspice_version
from sg13g2.campaign import CAPACITY_WAIT_S, MAX_WORKERS, SIM_DIR, run_klt
from sg13g2.corners import MODELS_DIR, OSDI_LIBS, RES_SECTIONS, osdi_lines
from sg13g2.deck import REPO_ROOT, resistor_centring_lines, resistor_instances
from sg13g2.pdk import find_sg13g2_pdk

EXPERIMENT_DIR = SIM_DIR / "res-centring"
DESIGNS = ("usb2_fs_tx", "usb2_fs_rx", "usb2_fs_rpu")
FIXTURE = SIM_DIR / "tx-param-check/testbench/tb_param_check.spice"
BIAS_V = 0.1
SEEDS = 100
COUNTS = ("rsh", "w", "l")
#: ``off`` against ``plain``, relative. ``shipped`` must miss by far more.
MATCH_TOLERANCE = 1e-8
CONTROL_FLOOR = 1e-4


def geometries() -> list[tuple[str, str, str, str]]:
    """``(used by, cell, w, l)`` per distinct resistor the designs and the TX
    reference divider instantiate, at unit ``rser_scale`` / ``ramp_scale``."""
    found: dict[tuple[str, str, str], list[str]] = {}
    sources = [(f"design/{name}.spice", ((REPO_ROOT / "design" / f"{name}.spice").read_text(), f"Xtop {name}"))
               for name in DESIGNS]
    sources.append((FIXTURE.relative_to(REPO_ROOT).as_posix(), (FIXTURE.read_text(),)))
    for source, netlists in sources:
        for device, card in resistor_instances(*netlists):
            card = re.sub(r"\{([^{}*]+)\*\w+_scale\}", r"\1", card)
            values = dict(re.findall(r"\b([wl])=(\S+)", card))
            cell = next(t for t in card.split() if t in ("rsil", "rhigh", "rppd"))
            name = device.split(".")[-2]
            found.setdefault((cell, values["w"], values["l"]), []).append(f"{source} {name.upper()}")
    found[("rsil", "1u", "10u")] = ["no design (representative)"]
    return [("; ".join(users), *key) for key, users in found.items()]


def deck(pdk, devices, section: str, *, mm_ok: int, centre: bool, seeds: tuple[int, ...] = ()) -> str:
    """One deck: a single operating point, or with ``seeds`` one per seed,
    each announced by a ``seed <n>`` line."""
    cards = [f"Xr{i} a{i} 0 0 {cell} w={w} l={l} m=1 mm_ok={mm_ok}\nV{i} a{i} 0 {BIAS_V}"
             for i, (_, cell, w, l) in enumerate(devices)]
    lines = [f"* resistor centring probe, {section}, mm_ok={mm_ok}, centred={centre} -- GENERATED",
             f'.lib "$PDK_ROOT/{pdk.variant}/{MODELS_DIR}/cornerRES.lib" {section}',
             *cards, ".temp 25", ".control", "set numdgt=12", "set noaskquit", *osdi_lines(variant=pdk.variant)]
    point = resistor_centring_lines("\n".join(cards)) if centre else []
    point.append("op")
    for i in range(len(devices)):
        point.append(f"print i(v{i})")
        if section.endswith("_mismatch"):
            point += [f"print @n.xr{i}.nr1[nsmm_{what}]" for what in COUNTS]
    for seed in seeds:
        lines += [f"echo seed {seed}", f"setseed {seed}", "reset", *point]
    if not seeds:
        lines += point
    return "\n".join([*lines, ".endc", ".end", ""])


def seed_blocks(stdout: str) -> list[tuple[int, str]]:
    """``(seed, output)`` per ``seed <n>`` announcement, in run order."""
    parts = re.split(r"^seed (\d+)\s*$", stdout, flags=re.M)
    return [(int(seed), text) for seed, text in zip(parts[1::2], parts[2::2])]


def parse(stdout: str, n: int, *, counts: bool) -> tuple[list[float], list[tuple[float, ...]]]:
    """Ohms and ``(rsh, w, l)`` counts per device; a missing print is an error."""
    values = {name.lower(): float(value) for name, value in
              re.findall(r"^(i\(v\d+\)|@n\.xr\d+\.nr1\[nsmm_\w+\])\s*=\s*(\S+)", stdout, re.M)}
    ohms = [-BIAS_V / values[f"i(v{i})"] for i in range(n)]
    drawn = [tuple(values[f"@n.xr{i}.nr1[nsmm_{what}]"] for what in COUNTS) for i in range(n)] if counts else []
    return ohms, drawn


def grade(ohms: dict[str, list[float]], counts: dict[str, list[tuple[float, ...]]]) -> tuple[list[str], dict]:
    """Failures and statistics of the parsed units, keyed by unit id."""
    failures = []
    for section in RES_SECTIONS:
        for i, (plain, off, shipped) in enumerate(zip(*(ohms[f"{section}_{arm}"] for arm in ("plain", "off", "shipped")))):
            if abs(off / plain - 1) > MATCH_TOLERANCE:
                failures.append(f"{section} device {i}: mismatch-disabled {off:.9g} ohm differs from plain {plain:.9g}")
            if abs(shipped / plain - 1) < CONTROL_FLOOR:
                failures.append(f"{section} device {i}: uncentred control does not differ from plain")
    seeds = [f"seed{s}" for s in range(1, SEEDS + 1)]
    flat = [value for seed in seeds for device in counts[seed] for value in device]
    mean, spread = statistics.fmean(flat), statistics.stdev(flat)
    per_count = [statistics.fmean(counts[seed][i][k] for seed in seeds)
                 for i in range(len(counts[seeds[0]])) for k in range(len(COUNTS))]
    if abs(mean) > 4 / len(flat) ** 0.5:
        failures.append(f"mean of {len(flat)} counts is {mean:.4f}, not zero")
    if not 0.9 <= spread <= 1.1:
        failures.append(f"standard deviation of the counts is {spread:.4f}, not one")
    if max(map(abs, per_count)) > 0.5:
        failures.append(f"a single device count has mean {max(per_count, key=abs):.3f} over {SEEDS} seeds")
    for i in range(len(ohms[seeds[0]])):
        if len({ohms[seed][i] for seed in seeds}) != SEEDS:
            failures.append(f"device {i}: seeds do not all differ")
    if ohms["repeat1"] != ohms["seed1"] or counts["repeat1"] != counts["seed1"]:
        failures.append("seed 1 did not repeat")
    return failures, {"n": len(flat), "mean": mean, "stdev": spread, "worst_device_mean": max(per_count, key=abs)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.resistor_probe", description=__doc__)
    parser.add_argument("--backend", choices=("batch", "local"), default="batch")
    args = parser.parse_args(argv)
    pdk = find_sg13g2_pdk()
    devices = geometries()
    units = {}
    for section in RES_SECTIONS:
        units[f"{section}_plain"] = deck(pdk, devices, section, mm_ok=1, centre=False)
        units[f"{section}_off"] = deck(pdk, devices, f"{section}_mismatch", mm_ok=0, centre=True)
        units[f"{section}_shipped"] = deck(pdk, devices, f"{section}_mismatch", mm_ok=0, centre=False)
    # Seed 1 runs again at the end to show that a seed repeats its draws.
    drawn_seeds = (*range(1, SEEDS + 1), 1)
    units["draws"] = deck(pdk, devices, "res_typ_mismatch", mm_ok=1, centre=True, seeds=drawn_seeds)

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(REPO_ROOT)
    record_id, bundle = reserve_record_id(REPO_ROOT, EXPERIMENT_DIR, started, git)
    work = bundle / "_batch"
    (work / "decks").mkdir(parents=True)
    for name, text in units.items():
        (work / "decks" / f"{name}.spice").write_text(text)
    request = {"backend": args.backend, "models": {"pdk": pdk.variant},
               "decks": [{"id": name, "deck": f"decks/{name}.spice", "outputs": [], "timeout_s": 300}
                         for name in units],
               "options": {"max_workers": MAX_WORKERS, "timeout_s": 300, "threads_per_worker": 1},
               "batch": {"capacity_wait_s": CAPACITY_WAIT_S}}
    (work / "request.json").write_text(json.dumps(request, indent=2))
    with (work / "transcript.log").open("w") as transcript:
        report = run_klt(work / "request.json", args.backend, work / "units", work / "report.json",
                         transcript.write, pdk=pdk)
    ohms, counts = {}, {}
    status = {unit["id"]: unit.get("status") for unit in report.get("units") or []}
    for name, text in units.items():
        if status.get(name) != "pass":
            raise SystemExit(f"unit {name} status {status.get(name)!r}; no record written")
        stdout = (work / "units" / name / "stdout.bin").read_text(errors="replace")
        if name != "draws":
            ohms[name], counts[name] = parse(stdout, len(devices), counts="_mismatch" in text)
            continue
        blocks = seed_blocks(stdout)
        if tuple(seed for seed, _ in blocks) != drawn_seeds:
            raise SystemExit("the draws deck did not run every seed; no record written")
        for index, (seed, block) in enumerate(blocks):
            key = "repeat1" if index == SEEDS else f"seed{seed}"
            ohms[key], counts[key] = parse(block, len(devices), counts=True)
    failures, stats = grade(ohms, counts)

    with (bundle / "values.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["unit", "device", "cell", "w", "l", "ohm", *(f"nsmm_{what}" for what in COUNTS)])
        for name in ohms:
            for i, (_, cell, w, l) in enumerate(devices):
                writer.writerow([name, i, cell, w, l, repr(ohms[name][i]),
                                 *(map(repr, counts[name][i]) if counts[name] else ("", "", ""))])
    with tarfile.open(bundle / "points.tar.gz", "w:gz") as tar:
        for name in units:
            tar.add(work / "decks" / f"{name}.spice", arcname=f"{name}.spice")
            tar.add(work / "units" / name / "stdout.bin", arcname=f"{name}.log")
    remote = report.get("environment") or {}
    table = [f"| {cell} {w} x {l} | {section} | {ohms[section + '_plain'][i]:.9g} | {ohms[section + '_off'][i]:.9g} | "
             f"{ohms[section + '_shipped'][i]:.9g} | {100 * (ohms[section + '_shipped'][i] / ohms[section + '_plain'][i] - 1):+.3f} % |"
             for i, (_, cell, w, l) in enumerate(devices) for section in RES_SECTIONS]
    text = "\n".join([
        f"# res-centring {record_id}", "",
        f"**Status**: {'fail' if failures else 'pass'}", "",
        "Claim: DR-0006. On the PDK resistor mismatch sections, re-centred decks reproduce the plain section "
        "with mismatch disabled and draw counts centred on zero with it enabled.", "",
        "## Environment", "",
        f"- git: {json.dumps(git, sort_keys=True)}",
        f"- PDK: {pdk.variant} {pdk.version}",
        f"- submitting host ngspice: {ngspice_version()}",
        f"- engine: {remote.get('engine_version')}; klt {remote.get('klt_version')}",
        f"- fleet: {json.dumps(remote.get('remote') or {}, sort_keys=True)}",
        f"- request and report: corners/{record_id}/_batch/; every deck and its raw stdout: "
        f"corners/{record_id}/points.tar.gz", "",
        "## Mismatch disabled, 25 C, 0.1 V (ohm)", "",
        "`off` is re-centred and graded against `plain` to 1e-8; `shipped` is the uncentred control.", "",
        "| device | section | plain | off | shipped | shipped shift |", "|---|---|---|---|---|---|", *table, "",
        "## Devices", "",
        *(f"- {cell} {w} x {l}: {users}" for users, cell, w, l in devices), "",
        f"## Enabled draws, res_typ_mismatch, seeds 1..{SEEDS}", "",
        f"- {stats['n']} counts (rsh, w, l of {len(devices)} devices): mean {stats['mean']:+.4f}, "
        f"standard deviation {stats['stdev']:.4f}",
        f"- largest mean of any one device count over the seeds: {stats['worst_device_mean']:+.3f}",
        "- every device differs between all seeds; seed 1 run twice is identical"
        if not failures else "- see failures", "",
        *(["## Failures", "", *(f"- {line}" for line in failures), ""] if failures else []),
        f"All {len(units)} decks' values, one row per deck or seed: corners/{record_id}/values.csv. OSDI: {', '.join(OSDI_LIBS)}.",
        "Replay: `python3 -m sg13g2.resistor_probe` from `sim/`.", "",
    ])
    records = EXPERIMENT_DIR / "records"
    records.mkdir(parents=True, exist_ok=True)
    path = records / f"{record_id}.md"
    with path.open("x") as handle:
        handle.write(text)
    finalize_bundle(bundle)
    print("FAIL" if failures else "PASS", path)
    for line in failures:
        print(line)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

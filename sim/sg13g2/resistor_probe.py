"""Recorded probe of the PDK resistor mismatch centring (DR-0006).

One deck, one operating point on ``res_typ_mismatch`` at 25 C. Every resistor
geometry the designs instantiate (and one ``rsil``, which no design uses) is
biased at 0.1 V four times:

``plain``    ``sw_mman`` altered to 0: the plain ``res_*`` model. The record
             checks that the two installed libraries differ in nothing but the
             ``sw_mman`` and ``nsmm_*`` lines;
``off``      ``mm_ok = 0``, re-centred: must equal ``plain``;
``shipped``  ``mm_ok = 0``, as the PDK ships it: must *not* equal ``plain``,
             which shows that ``off`` would fail if the offset remained;
``draws``    ``mm_ok = 1``, re-centred, over a ``setseed`` / ``reset`` loop:
             the counts must be centred on zero with unit spread, differ
             between seeds and repeat for the same seed.

The re-centring lines are the ones ``compose_deck`` writes into the benches'
deck. Run from ``sim/``: ``python3 -m sg13g2.resistor_probe``.
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import math
import shutil
import re
import statistics
from pathlib import Path

from harness.report import finalize_bundle, git_provenance, reserve_record_id
from harness.runner import ngspice_version
from sg13g2.campaign import CAPACITY_WAIT_S, SIM_DIR, CampaignError, run_klt, verify_batch_resistor_release
from sg13g2.corners import MODELS_DIR, OSDI_LIBS, osdi_lines
from sg13g2.deck import REPO_ROOT, require_resistor_centring_release, resistor_centring_lines, resistor_instances
from sg13g2.pdk import find_sg13g2_pdk

EXPERIMENT_DIR = SIM_DIR / "res-centring"
DESIGNS = ("usb2_fs_tx", "usb2_fs_rx", "usb2_fs_rpu")
FIXTURE = SIM_DIR / "tx-param-check/testbench/tb_param_check.spice"
BIAS_V = 0.1
SEEDS = 100
SECTION = "res_typ"
ARMS = ("plain", "off", "shipped", "draws")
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


def deck(pdk, devices) -> str:
    """The probe deck. Each seed is announced by a ``seed <n>`` line; seed 1
    runs again at the end to show that a seed repeats its draws."""
    require_resistor_centring_release(pdk.version)
    cards = {arm: [f"X{arm}{i} {arm}{i} 0 0 {cell} w={w} l={l} m=1 mm_ok={int(arm == 'draws')}"
                   for i, (_, cell, w, l) in enumerate(devices)] for arm in ARMS}
    names = [f"{arm}{i}" for arm in ARMS for i in range(len(devices))]
    point = [f"alter n.xplain{i}.nr1 sw_mman = 0" for i in range(len(devices))]
    point += resistor_centring_lines("\n".join(cards["off"] + cards["draws"]))
    point.append("op")
    for name in names:
        point.append(f"print i(v{name})")
        point += [f"print @n.x{name}.nr1[nsmm_{what}]" for what in COUNTS]
    lines = [f"* resistor centring probe, {SECTION}_mismatch -- GENERATED",
             f'.lib "$PDK_ROOT/{pdk.variant}/{MODELS_DIR}/cornerRES.lib" {SECTION}_mismatch',
             *(card for arm in ARMS for card in cards[arm]),
             *(f"V{name} {name} 0 {BIAS_V}" for name in names),
             ".temp 25", ".control", "set num_threads=1", "set numdgt=12", "set noaskquit",
             *osdi_lines(variant=pdk.variant)]
    for seed in drawn_seeds():
        lines += [f"echo seed {seed}", f"setseed {seed}", "reset", *point]
    return "\n".join([*lines, ".endc", ".end", ""])


def drawn_seeds() -> tuple[int, ...]:
    return (*range(1, SEEDS + 1), 1)


def parse(stdout: str, n: int) -> tuple[dict, dict]:
    """``(ohms, counts)`` keyed by the unit ids :func:`grade` reads; a missing
    seed or print, or a reading that is not finite, is an error."""
    parts = re.split(r"^seed (\d+)\s*$", stdout, flags=re.M)
    if tuple(map(int, parts[1::2])) != drawn_seeds():
        raise ValueError("the deck did not run every seed")
    ohms, counts = {}, {}
    for index, block in enumerate(parts[2::2]):
        values = {name.lower(): float(value) for name, value in
                  re.findall(r"^(i\(v\w+\)|@n\.x\w+\.nr1\[nsmm_\w+\])\s*=\s*(\S+)", block, re.M)}
        invalid = sorted(name for name, value in values.items() if not math.isfinite(value))
        if invalid:
            raise ValueError(f"non-finite reading in seed block {index + 1}: {', '.join(invalid)}")
        key = "repeat1" if index == SEEDS else f"seed{index + 1}"
        ohms[key] = [-BIAS_V / values[f"i(vdraws{i})"] for i in range(n)]
        counts[key] = [tuple(values[f"@n.xdraws{i}.nr1[nsmm_{what}]"] for what in COUNTS) for i in range(n)]
        if index == 0:
            for arm in ARMS[:3]:
                ohms[f"{SECTION}_{arm}"] = [-BIAS_V / values[f"i(v{arm}{i})"] for i in range(n)]
    return ohms, counts


def library_differences(pdk) -> list[str]:
    """Statements by which the two installed resistor libraries differ, other
    than the ``sw_mman`` and ``nsmm_*`` settings."""
    def statements(name: str) -> list[str]:
        text = (Path(pdk.path) / MODELS_DIR / name).read_text()
        lines = (line.split(";")[0].strip() for line in text.splitlines())
        return [line for line in lines if line and not line.startswith("*")
                and not re.match(r"\+\s*(sw_mman|nsmm_\w+)=", line)]
    plain, mismatch = statements("resistors_mod.lib"), statements("resistors_mod_mismatch.lib")
    return [] if plain == mismatch else sorted(set(plain) ^ set(mismatch)) or ["statement order or count"]


def grade(ohms: dict[str, list[float]], counts: dict[str, list[tuple[float, ...]]]) -> tuple[list[str], dict]:
    """Failures and statistics of the parsed units, keyed by unit id."""
    failures = []
    for i, (plain, off, shipped) in enumerate(zip(*(ohms[f"{SECTION}_{arm}"] for arm in ARMS[:3]))):
        if abs(off / plain - 1) > MATCH_TOLERANCE:
            failures.append(f"device {i}: mismatch-disabled {off:.9g} ohm differs from plain {plain:.9g}")
        if abs(shipped / plain - 1) < CONTROL_FLOOR:
            failures.append(f"device {i}: uncentred control does not differ from plain")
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
    parser.add_argument("--backend", choices=("batch", "local"), default="local",
                        help="one deck, so this host by default")
    args = parser.parse_args(argv)
    pdk = find_sg13g2_pdk()
    devices = geometries()
    try:
        probe = deck(pdk, devices)
    except ValueError as exc:
        parser.error(str(exc))

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(REPO_ROOT)
    record_id, bundle = reserve_record_id(REPO_ROOT, EXPERIMENT_DIR, started, git)
    work = bundle / "_batch"
    work.mkdir()
    (bundle / "probe.spice").write_text(probe)
    request = {"backend": args.backend, "models": {"pdk": pdk.variant},
               "decks": [{"id": "probe", "deck": "../probe.spice", "outputs": [], "timeout_s": 300}],
               "options": {"max_workers": 1, "timeout_s": 300},
               "batch": {"capacity_wait_s": CAPACITY_WAIT_S}}
    (work / "request.json").write_text(json.dumps(request, indent=2))
    with (work / "transcript.log").open("w") as transcript:
        report = run_klt(work / "request.json", args.backend, work / "units", work / "report.json",
                         transcript.write, pdk=pdk)
    status = [unit.get("status") for unit in report.get("units") or []]
    if status != ["pass"]:
        raise SystemExit(f"probe unit status {status}; no record written")
    try:
        executed_pdk = (verify_batch_resistor_release(report, pdk.variant, {"probe"}) if args.backend == "batch"
                        else f"{pdk.variant} {pdk.version} (local install)")
    except CampaignError as exc:
        parser.error(str(exc))
    shutil.copyfile(work / "units" / "probe" / "stdout.bin", bundle / "probe.log")
    ohms, counts = parse((bundle / "probe.log").read_text(errors="replace"), len(devices))
    failures, stats = grade(ohms, counts)
    failures += [f"resistor libraries also differ in: {line}" for line in library_differences(pdk)]

    with (bundle / "values.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["unit", "device", "cell", "w", "l", "ohm", *(f"nsmm_{what}" for what in COUNTS)])
        for name in ohms:
            for i, (_, cell, w, l) in enumerate(devices):
                writer.writerow([name, i, cell, w, l, repr(ohms[name][i]),
                                 *(map(repr, counts[name][i]) if name in counts else ("", "", ""))])
    remote = report.get("environment") or {}
    table = []
    for i, (_, cell, w, l) in enumerate(devices):
        plain, off, shipped = (ohms[f"{SECTION}_{arm}"][i] for arm in ARMS[:3])
        table.append(f"| {cell} {w} x {l} | {plain:.9g} | {off:.9g} | {shipped:.9g} | {100 * (shipped / plain - 1):+.3f} % |")
    text = "\n".join([
        f"# res-centring {record_id}", "",
        f"**Status**: {'fail' if failures else 'pass'}", "",
        "Claim: DR-0006. Re-centred PDK mismatch resistors equal the plain resistor model with mismatch "
        "disabled and draw counts centred on zero with it enabled.", "",
        "## Environment", "",
        f"- git: {json.dumps(git, sort_keys=True)}",
        f"- PDK: {executed_pdk}",
        f"- submitting host ngspice: {ngspice_version()}",
        f"- engine: {remote.get('engine_version')}; klt {remote.get('klt_version')}",
        f"- backend: {args.backend} (one deck, one operating point)",
        f"- deck, raw stdout and values: corners/{record_id}/probe.spice, probe.log, values.csv", "",
        f"## Mismatch disabled, {SECTION}_mismatch, 25 C, 0.1 V (ohm)", "",
        "`plain` is the same subcircuit with `sw_mman = 0`; `resistors_mod.lib` and "
        "`resistors_mod_mismatch.lib` in the submitting installation differ only in the "
        "`sw_mman` / `nsmm_*` lines (checked by this run). "
        "`off` is re-centred and graded to 1e-8; `shipped` is the uncentred control. "
        "The counts do not depend on the resistor section; `res_bcs` and `res_wcs` were not probed.", "",
        "| device | plain | off | shipped | shipped shift |", "|---|---|---|---|---|", *table, "",
        "## Devices", "",
        *(f"- {cell} {w} x {l}: {users}" for users, cell, w, l in devices), "",
        f"## Enabled draws, seeds 1..{SEEDS}", "",
        f"- {stats['n']} counts (rsh, w, l of {len(devices)} devices): mean {stats['mean']:+.4f}, "
        f"standard deviation {stats['stdev']:.4f}",
        f"- largest mean of any one device count over the seeds: {stats['worst_device_mean']:+.3f}",
        "- every device differs between all seeds; seed 1 run twice is identical"
        if not failures else "- see failures", "",
        *(["## Failures", "", *(f"- {line}" for line in failures), ""] if failures else []),
        f"OSDI: {', '.join(OSDI_LIBS)}.",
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

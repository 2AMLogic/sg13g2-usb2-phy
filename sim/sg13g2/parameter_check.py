"""Parameter check of the mismatch sections against their PVT point.

The spec's "Mismatch" paragraph requires the selected mismatch section, run
with mismatch disabled, to reproduce the PVT binding point before its
population is accepted, and to confirm the resistor parameters in effect.
This extracts the TX-row metrics from a `tx-param-check` unit (mismatch
sections, ``mm_en = 0``) and from the `tx-line-drive` unit of the same
corner, temperature and supply, compares every graded metric, and reads the
`rppd` sheet resistance the mismatch deck measured through its reference
divider (one square of `rppd` against an ideal 260 ohm).
The RX-DIFF form verifies the recorded setup and compares the receiver's
graded electrical metrics.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import sys
import tarfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.runner import parse_measurements
from harness.testbench import directive_kind
from sg13g2.benches import LINE_DRIVE_OUTPUTS, edge_metrics, extract_line_drive
from sg13g2.campaign import CampaignError, units_by_id, verify_batch_resistor_release
from sg13g2.corners import FAMILY_LIBS, RES_SECTIONS
from sg13g2.deck import (DUT_NETLIST, RX_DIFF_DUT, require_resistor_centring_release,
                         resistor_centring_lines, strip_resistor_centring)
from sg13g2.extract import level, read_wrdata, slope_ohms
from sg13g2.rx import RX_DIFF_OUTPUTS, extract_rx_diff, unit_stdout

SHEET_SECTIONS_V: dict[str, float] = {"res_typ": 260.0, "res_bcs": 234.0, "res_wcs": 286.0}
#: rppd temperature coefficients and the end resistance the PDK subcircuit
#: adds, from `resistors_mod.lib`: the reference divider reads the sheet
#: resistance at the binding point's temperature, not at 27 C.
RPPD_TC1 = 170e-6
RPPD_TC2 = 0.4e-6
RPPD_END_OHM = 7.0
REFERENCE_TOLERANCE = 0.02

#: Per-metric agreement required of the mismatch-disabled deck: a relative
#: tolerance, an absolute tolerance and a floor for the relative term.
#: Voltage levels use the absolute tolerance alone.
AGREEMENT: dict[str, tuple[float, float, float]] = {
    # RX-DIFF: trip points and delays, rail currents, logic fractions.
    "trip_": (0.05, 0.2, 1.0), "hyst_": (0.05, 0.2, 1.0), "tpd_": (0.05, 0.2, 1.0),
    "i33_act": (0.05, 1e-6, 1e-5), "ivdd_act": (0.05, 1e-7, 1e-6),
    "i_susp": (0.5, 1e-9, 0.0), "bias_cut": (0.5, 1e-3, 0.0),
    "v_hi_frac": (0, 0.01, 0), "v_lo_frac": (0, 0.01, 0), "ep_": (0, 0.01, 0), "rx_susp": (0, 0.01, 0),
    "vol_": (0, 0.005, 0), "voh_": (0, 0.005, 0), "state_": (0, 0.005, 0),
    "z_": (0.03, 0.5, 30.0),
    "t_": (0.03, 0.1, 5.0), "rf_ratio": (0.03, 0.01, 1.0), "xc_": (0.05, 0.1, 1.0),
}


def _tolerances(name: str) -> tuple[float, float, float]:
    for prefix, limits in AGREEMENT.items():
        if name.startswith(prefix):
            return limits
    return (0.05, 0.1, 1.0)


def compare(pvt: dict, check: dict, names) -> list[tuple[str, float, float, float]]:
    """``(metric, pvt, check, allowed gap)`` for every metric of ``names``
    that disagrees; the TX replay takes them from the frozen fixture."""
    rows = []
    for name in names:
        if name not in pvt or name not in check:
            rows.append((name, float("nan"), float("nan"), 0.0))
            continue
        relative, absolute, floor = _tolerances(name)
        allowed = max(absolute, relative * max(abs(pvt[name]), floor))
        if not pvt[name] - allowed <= check[name] <= pvt[name] + allowed:
            rows.append((name, pvt[name], check[name], allowed))
    return rows


def spice_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("*")]


def verify_outputs(unit: Path, record: dict, names) -> None:
    """Verify the uncompressed bytes read by the replay against the unit metadata."""
    for name in names:
        path = unit / name
        if path.exists():
            content = path.read_bytes()
        else:
            with gzip.open(path.with_name(path.name + ".gz"), "rb") as handle:
                content = handle.read()
        if (name not in record["key"]["outputs"]
                or hashlib.sha256(content).hexdigest() != record["output_sha256"].get(name)):
            raise ValueError(f"{unit}: output SHA-256 mismatch for {name}")


def recorded_deck(unit: Path, frozen: Path,
                  names: Callable[[list[str]], tuple[str, str]]) -> tuple[dict, str, list[str], bytes, dict[str, str]]:
    """Bind the replay to the successful unit's deck and included netlists.

    Returns the record, the decoded deck, the ``.include`` names in deck
    order, the frozen fixture's bytes and the digests of both includes.
    ``names`` applies the caller's filename policy to the include names and
    returns the DUT and the fixture; it runs before either file is read.
    """
    record = json.loads((unit / "unit.json").read_text())
    key = record["key"]
    deck_file = unit.parent / (unit.name + ".spice")
    deck_bytes = deck_file.read_bytes()
    if (record["result"]["id"] != unit.name or record["result"]["status"] != "pass"
            or key["deck"] != deck_file.name or key["deck_sha256"] != hashlib.sha256(deck_bytes).hexdigest()):
        raise ValueError(f"{unit}: expected a successful unit with its recorded deck")
    deck = deck_bytes.decode()
    includes = re.findall(r'^\.include "([^"]+)"$', deck, re.MULTILINE)
    if len(includes) != sum(directive_kind(line.split()[0]) == ".include" for line in spice_lines(deck)):
        raise ValueError(f"{unit}: malformed generated include")
    dut_name, fixture_name = names(includes)
    fixture_bytes = (frozen / fixture_name).read_bytes()
    hashes = {fixture_name: hashlib.sha256(fixture_bytes).hexdigest(),
              dut_name: hashlib.sha256((unit.parent / dut_name).read_bytes()).hexdigest()}
    if hashes != key["includes"]:
        raise ValueError(f"{unit}: frozen DUT or stimulus differs from the recorded include")
    return record, deck, includes, fixture_bytes, hashes


def archived_run(bundle: Path, pdk: str, *, uncentred: bool,
                 selected: set[str] | None = None) -> tuple[str, dict[str, dict]]:
    """Read the run that executed these units, including its actual batch workers."""
    batch = bundle / "_batch"
    request = json.loads((batch / "request.json").read_bytes())
    path = batch / "report.json"
    if path.is_file():
        report = json.loads(path.read_bytes())
    else:
        with gzip.open(batch / "report.json.gz", "rb") as handle:
            report = json.load(handle)
    backend = request["backend"]
    variant, _, version = pdk.rpartition("@")
    environment = report.get("environment", {})
    if backend == "local" and (environment.get("remote") or environment.get("engine_host", "local") != "local"):
        raise ValueError(f"{bundle}: local request has worker execution metadata")
    if (backend not in ("batch", "local") or report["backend"] != backend
            or request["models"]["pdk"] != variant):
        raise ValueError(f"{bundle}: request, report and recorded PDK disagree")
    requested = set(units_by_id(request["decks"]))
    units = units_by_id(report["units"])
    if units.keys() != requested or (selected is not None and not selected <= requested):
        raise ValueError(f"{bundle}: requested and reported unit IDs do not match the comparison")
    if not uncentred:
        require_resistor_centring_release(version)
        if backend == "batch":
            verify_batch_resistor_release(report, variant, requested, selected=selected)
    return report["engine"], units


def require_reported_deck(unit_id: str, result: dict, version: str, digest: str, includes: dict) -> None:
    """Bind the deck and its inputs to the successful unit in the execution report."""
    if (result["status"] != "pass" or result["deck"] != f"{unit_id}.spice"
            or result["deck_sha256"] != digest or result["engine_version"] != version
            or (result.get("include_sha256") is not None and result["include_sha256"] != includes)):
        raise ValueError(f"{unit_id}: deck, inputs or engine differ from the successful reported unit")


@dataclass
class RecordedSetup:
    unit_id: str
    common: dict
    commands: list[str]
    includes: dict[str, str]
    seed: int | None

    def enabled_commands(self, seed: int) -> list[str]:
        """The verified executable deck with mismatch enabled at the given seed."""
        changes = {".param mm_en=0": ".param mm_en=1",
                   f".param mc_seed={self.seed}": f".param mc_seed={seed}",
                   f"setseed {self.seed}": f"setseed {seed}"}
        return [changes.get(line, line) for line in self.commands]


def recorded_checks(manifest: dict) -> dict:
    return {name: {k: v for k, v in limits.items() if k != "description"}
            for name, limits in manifest["checks"].items()}


def recorded_setup(unit: Path, role: str, temp_c: float | None, resistor: str | None,
                   uncentred: bool = False, *, receiver: bool = False) -> RecordedSetup:
    """Compare generated campaign decks, including their frozen DUT and stimulus."""
    frozen = unit.parent / "_batch/frozen"
    manifest = json.loads((frozen / "tb.json").read_text())
    if receiver:
        benches = {"PVT": ("rx-diff",), "baseline": ("rx-mismatch",), "draw": ("rx-mismatch",)}
        dut_name = RX_DIFF_DUT.name
    else:
        benches = {"PVT": ("tx-line-drive",), "baseline": ("tx-param-check",),
                   "draw": ("tx-param-check", "tx-mismatch")}
        dut_name = DUT_NETLIST
    bench = manifest["name"]
    if bench not in benches[role]:
        raise ValueError(f"{unit}: {role} requires {' or '.join(benches[role])}, got {bench}")

    if receiver:
        outputs = RX_DIFF_OUTPUTS
    elif role == "draw":
        outputs = ("wave_main.txt",)
    elif "wrdata wave_note.txt v(padp) v(padm)" in manifest["analyses"]:
        outputs = ("wave_main.txt", "wave_note.txt", "z_hi_p.txt", "z_hi_m.txt", "z_lo_p.txt", "z_lo_m.txt")
    else:
        outputs = LINE_DRIVE_OUTPUTS
    fixture_name = manifest["netlist"]

    def include_names(includes):
        if includes != [dut_name, fixture_name] or Path(fixture_name).name != fixture_name:
            raise ValueError(f"{unit}: generated deck and frozen inputs disagree")
        return dut_name, fixture_name

    record, deck, _, fixture_bytes, hashes = recorded_deck(unit, frozen, include_names)
    verify_outputs(unit, record, outputs)
    stdout_sha = record["result"].get("stdout_sha256")
    if receiver and stdout_sha is not None:
        stdout = unit_stdout(unit)
        if stdout is None or hashlib.sha256(stdout.read_bytes()).hexdigest() != stdout_sha:
            raise ValueError(f"{unit}: recorded stdout is missing or has a different SHA-256")

    fixture = spice_lines(fixture_bytes.decode())
    lines = spice_lines(deck)
    kinds = [directive_kind(line.split()[0]) for line in lines]
    params = dict(re.findall(r"^\.param (\w+)=(.+)$", deck, re.MULTILINE))
    if len(params) != kinds.count(".param"):
        raise ValueError(f"{unit}: malformed or duplicate generated parameter")
    dut_params = {"vdd_lv", "vos_mv"} if receiver else {"rser_scale", "ramp_scale"}
    if not {"vdd_nom", "vdd_val", "temp_c", "mm_en", *dut_params} <= params.keys():
        raise ValueError(f"{unit}: missing rail or DUT parameters")
    seeds = re.findall(r"^setseed (\d+)$", deck, re.MULTILINE)
    parameter_seed = params.pop("mc_seed", None)
    if ((role == "PVT" and (seeds or parameter_seed is not None))
            or (role != "PVT" and (parameter_seed is None or seeds != [parameter_seed]))
            or params.pop("mm_en") != ("0" if role == "baseline" else "1")):
        raise ValueError(f"{unit}: invalid seed or mm_en for {role}")
    seed = int(seeds[0]) if seeds else None
    if kinds.count(".temp") != 1 or f".temp {params['temp_c']}" not in lines:
        raise ValueError(f"{unit}: deck .temp does not match its temperature parameter")
    if temp_c is not None and float(params["temp_c"]) != temp_c:
        raise ValueError(f"{unit}: deck temperature differs from {temp_c:g} C")

    sections = {}
    for lib, section in re.findall(r'^\.lib "([^"]+)" (\w+)$', deck, re.MULTILINE):
        if section.endswith("_mismatch") != (role != "PVT"):
            raise ValueError(f"{unit}: wrong model section {section} for {role}")
        sections[lib] = section.removesuffix("_mismatch")
    by_family = {Path(lib).name: section for lib, section in sections.items()}
    res_section = by_family.get(FAMILY_LIBS["res"])
    if (len(by_family) != kinds.count(".lib") or by_family.keys() != set(FAMILY_LIBS.values())
            or res_section not in RES_SECTIONS or (resistor is not None and res_section != resistor)):
        raise ValueError(f"{unit}: unexpected model libraries or resistor section")

    release = re.search(r" pdk=(\S+)", deck)
    if not release:
        raise ValueError(f"{unit}: missing PDK release")
    # Preserve every executable statement except the explicit role differences.
    # The reference divider and its readout occur only on the parameter bench.
    controls = [line for line, kind in zip(lines, kinds) if kind not in (".lib", ".param", ".include")]
    try:
        corrections = []
        if seed is not None and not uncentred:
            require_resistor_centring_release(release[1].rpartition("@")[2])
            corrections = resistor_centring_lines((unit.parent / dut_name).read_text(), fixture_bytes.decode())
        controls = strip_resistor_centring(controls, corrections, seed)
    except ValueError as exc:
        raise ValueError(f"{unit}: {exc}") from None
    if bench == "tx-param-check":
        fixture = [line for line in fixture if line.split()[0].upper() not in ("XREF", "RREF")]
        controls = [line for line in controls
                    if not line.startswith(("let m_ref_rppd_ohm =", "print m_ref_rppd_ohm"))]
    # SPICE accepts 1 and 1.0 for the same parameter.
    for name, value in params.items():
        try:
            params[name] = float(value)
        except ValueError:
            pass
    common = {
        "model sections": sections,
        "PDK release": release[1],
        "engine": (record["key"]["engine"], record["key"]["engine_version"]),
        "rails and DUT parameters": params,
        "DUT": hashes[dut_name],
        "stimulus circuit": hashes[fixture_name] if receiver else fixture,
        "analysis commands": controls,
        "checks": recorded_checks(manifest),
    }
    if not uncentred:
        engine, results = archived_run(unit.parent, release[1], uncentred=False, selected={unit.name})
        if engine != common["engine"][0]:
            raise ValueError(f"{unit}: report engine differs from the recorded unit")
        result = results[unit.name]
        require_reported_deck(unit.name, result, record["key"]["engine_version"], record["key"]["deck_sha256"], hashes)
        # Older workers reported duration and deck identity but no output digests.
        # Compare every available digest with the metadata used to verify the replay.
        if result.get("duration_s") != record["result"].get("duration_s"):
            raise ValueError(f"{unit}: recorded execution duration differs from the reported unit")
        if result.get("stdout_sha256") and result["stdout_sha256"] != record["result"].get("stdout_sha256"):
            raise ValueError(f"{unit}: missing recorded stdout SHA-256 or mismatch with the execution report")
        for name, digest in (result.get("output_sha256") or {}).items():
            if digest is not None and digest != record["output_sha256"].get(name):
                raise ValueError(f"{unit}: output SHA-256 differs from the execution report for {name}")
    return RecordedSetup(unit.name, common, lines, hashes, seed)


#: Which resistor setup a replayed comparison was made on.
CENTRING_NOTE = {False: "resistor centring: re-centred (DR-0006)",
                 True: "resistor centring: as shipped (recorded before DR-0006)"}


def tx_reference(unit: Path, legacy_log: Path | None, *, uncentred: bool) -> tuple[float | None, str]:
    """Read the reference from the exact stdout bytes verified for this unit."""
    record = json.loads((unit / "unit.json").read_text())
    digest = record["result"].get("stdout_sha256")
    if digest is not None:
        stdout = unit_stdout(unit)
        content = stdout.read_bytes() if stdout is not None else None
        if content is None or hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"{unit}: recorded stdout is missing or has a different SHA-256")
        source = "stdout verified against the unit SHA-256"
    elif uncentred and not (unit / "stdout.bin").exists():
        content = (unit.parent / (unit.name + ".log")).read_bytes()
        if legacy_log is not None and legacy_log.read_bytes() != content:
            raise ValueError("supply the stdout log from the mismatch-disabled baseline")
        source = "historical log with no recorded stdout SHA-256"
    else:
        raise ValueError(f"{unit}: missing recorded stdout SHA-256")
    return parse_measurements(content.decode(errors="replace")).get("ref_rppd_ohm"), source


def validate_recorded_setups(pvt: Path, baseline: Path, draws, temp_c: float | None, resistor: str | None,
                             uncentred: bool, *, receiver: bool) -> RecordedSetup:
    reference = recorded_setup(pvt, "PVT", temp_c, resistor, uncentred, receiver=receiver)

    def match_pvt(unit, role):
        setup = recorded_setup(unit, role, temp_c, resistor, uncentred, receiver=receiver)
        differences = [name for name in reference.common if setup.common[name] != reference.common[name]]
        if differences:
            raise ValueError(f"{unit}: {', '.join(differences)} differ from the PVT unit")
        return setup

    disabled = match_pvt(baseline, "baseline")
    if draws:
        first, second = [match_pvt(unit, "draw") for unit in draws]
        if (first.seed == second.seed or first.includes != second.includes
                or first.enabled_commands(second.seed) != second.commands):
            raise ValueError("enabled draws must use identical fixtures and differ only by seed")
    return disabled


def recorded_metrics(unit: Path):
    """Replay the measurements named by this record's frozen fixture."""
    manifest = json.loads((unit.parent / "_batch/frozen/tb.json").read_text())
    names = manifest["checks"].keys()
    if "wrdata wave_note.txt v(padp) v(padm)" not in manifest["analyses"]:
        return names, extract_line_drive(unit)

    # Historical mixed-load fixtures remain replayable for PVT-to-mismatch
    # comparison. Their loaded DC levels and slopes cannot qualify TX-DC/Z.
    metrics = {}
    for filename, suffix in (("wave_main.txt", ""), ("wave_note.txt", "_note")):
        t, (p, m) = read_wrdata(unit / filename, 1e9)
        if not suffix:
            metrics.update(edge_metrics(t, p, m))
        for name, pad, center in (("voh_p", p, 130), ("vol_m", m, 130),
                                  ("voh_m", m, 280), ("vol_p", p, 280)):
            metrics[name + suffix] = level(t, pad, center)
    for name in ("z_hi_p", "z_hi_m", "z_lo_p", "z_lo_m"):
        current, (volts,) = read_wrdata(unit / (name + ".txt"))
        metrics[name] = -slope_ohms(current, volts)
    return names, metrics


def sample(x, y, at: float) -> float:
    """``y`` interpolated at ``at`` on the strictly increasing ``x``."""
    lo, hi = 0, len(x) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if x[mid] <= at:
            lo = mid
        else:
            hi = mid
    if x[hi] == x[lo]:
        return y[lo]
    frac = (at - x[lo]) / (x[hi] - x[lo])
    return y[lo] + frac * (y[hi] - y[lo])


#: Smallest pad-voltage change (on the common time grid) that shows two
#: seeds produced different devices.
PERTURBATION_FLOOR_V = 1e-3


def perturbation(a: Path, b: Path, name: str = "wave_main.txt") -> float:
    """Largest pad-voltage gap between two units' waveforms, ``b``
    interpolated onto ``a``'s time grid (the runs use different time steps)."""
    xa, ya = read_wrdata(a / name)
    xb, yb = read_wrdata(b / name)
    worst = 0.0
    for index, column in enumerate(ya):
        for x, y in zip(xa, column):
            worst = max(worst, abs(y - sample(xb, yb[index], x)))
    return worst


#: RX-DIFF metrics the parameter check compares: the graded electrical
#: behaviour. The terminal stress is structural and reported only.
RX_CHECK_METRICS = ("trip_hi_mv_max", "trip_lo_mv_max", "v_hi_frac_min", "v_lo_frac_max", "hyst_mv_max",
                    "ep_08_dp_hi", "ep_08_dm_hi", "ep_25_dp_hi", "ep_25_dm_hi",
                    "i33_act", "ivdd_act", "i_susp_sum", "bias_cut_ratio", "rx_susp_max_frac",
                    "tpd_rise_ns", "tpd_fall_ns")
#: Smallest trip-point difference (mV) that shows two seeds drew different devices.
RX_PERTURBATION_FLOOR_MV = 1e-4


def rx_metrics(unit: Path) -> dict[str, float]:
    """The RX-DIFF metrics of one unit: printed operating points plus files."""
    unit = Path(unit)
    stdout = unit_stdout(unit)
    if stdout is None:
        raise FileNotFoundError(f"{unit}: no stdout.bin or {unit.name}.log")
    metrics = extract_rx_diff(unit)
    metrics.update(parse_measurements(stdout.read_text(errors="replace")))
    return {name: metrics[name] for name in RX_CHECK_METRICS if name in metrics}


def population_decks(bundle: Path, ids: set[str]) -> Iterator[tuple[str, bytes]]:
    """Read retained deck bytes in one pass, including campaigns packed by archive_points."""
    archive = bundle / "points.tar.gz"
    if not archive.is_file():
        for cid in ids:
            yield cid, (bundle / f"{cid}.spice").read_bytes()
        return
    pending = {f"{cid}.spice": cid for cid in ids}
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if not member.name.endswith(".spice"):
                continue
            cid = pending.pop(member.name, None)
            if cid is None or not member.isfile():
                raise ValueError(f"{archive}: unexpected or duplicate deck {member.name}")
            yield cid, tar.extractfile(member).read()
    if pending:
        raise ValueError(f"{archive}: missing deck {next(iter(pending))}")


def population_spread(bundle: Path, disabled: RecordedSetup, *, uncentred: bool) -> dict[str, float]:
    """Compare each enabled seed with the verified disabled RX deck before using its CSV row."""
    common = disabled.common
    frozen = bundle / "_batch/frozen"
    manifest = json.loads((frozen / "tb.json").read_bytes())
    fixture = manifest["netlist"]
    if manifest["name"] != "rx-mismatch" or {fixture, RX_DIFF_DUT.name} != disabled.includes.keys():
        raise ValueError(f"{bundle}: expected the same rx-mismatch bench and fixture")
    for path in (bundle / RX_DIFF_DUT.name, frozen / fixture):
        if hashlib.sha256(path.read_bytes()).hexdigest() != disabled.includes[path.name]:
            raise ValueError(f"{bundle}: frozen DUT or stimulus differs from the disabled unit")
    if recorded_checks(manifest) != common["checks"]:
        raise ValueError(f"{bundle}: population checks differ from the disabled unit")

    engine, units = archived_run(bundle, common["PDK release"], uncentred=uncentred)
    if engine != common["engine"][0]:
        raise ValueError(f"{bundle}: population engine differs from the disabled unit")
    with (bundle / "metrics.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_id = {row["corner_id"]: row for row in rows}
    if len(rows) != len(by_id) or by_id.keys() != units.keys():
        raise ValueError(f"{bundle}: population CSV must have one row per reported seed")

    corner, separator, conditions = disabled.unit_id.partition(f"_s{disabled.seed}_")
    if not separator:
        raise ValueError(f"{disabled.unit_id}: expected a seeded disabled unit ID")
    same_point = re.compile(re.escape(corner) + r"_s([0-9]+)_" + re.escape(conditions))
    seed_ids = {}
    for cid in by_id:
        match = same_point.fullmatch(cid)
        if not match:
            raise ValueError(f"{cid}: expected a seed at the disabled unit's PVT point")
        seed_ids[cid] = int(match[1])
    if len(set(seed_ids.values())) != len(seed_ids):
        raise ValueError(f"{bundle}: duplicate population seed")
    values = {"trip_hi_mv_max": [], "trip_lo_mv_max": []}
    for cid, content in population_decks(bundle, set(by_id)):
        row = by_id[cid]
        if row["status"] == "failed":
            continue
        if row["status"] != "ok":
            raise ValueError(f"{cid}: unknown population row status")
        digest = hashlib.sha256(content).hexdigest()
        require_reported_deck(cid, units[cid], common["engine"][1], digest, disabled.includes)
        deck = content.decode()
        release = re.search(r" pdk=(\S+)", deck)
        if (not release or release[1] != common["PDK release"]
                or spice_lines(deck) != disabled.enabled_commands(seed_ids[cid])):
            raise ValueError(f"{cid}: enabled deck differs from the disabled unit's setup")
        # Re-runs can use the same seed IDs as the retired population. Bind the
        # measured row to this deck even when both CSVs have identical IDs.
        if (not uncentred or "deck_sha256" in row) and row.get("deck_sha256") != digest:
            raise ValueError(f"{cid}: population CSV lacks the matching deck SHA-256")
        for name, samples in values.items():
            if not row.get(name):
                raise ValueError(f"{cid}: missing {name}")
            value = float(row[name])
            if not math.isfinite(value):
                raise ValueError(f"{cid}: nonfinite {name}")
            samples.append(value)
    if len(values["trip_hi_mv_max"]) < 2:
        raise ValueError(f"{bundle}: population needs at least two successful distinct enabled seeds")
    return {name: max(samples) - min(samples) for name, samples in values.items()}


def rx_parameter_check(pvt_unit: Path, check_unit: Path, draws, population: Path | None = None, *,
                       uncentred: bool = False, temp_c: float | None = None,
                       resistor: str | None = None) -> tuple[bool, list[str]]:
    """Mismatch-disabled RX unit against its PVT unit; ``draws`` are two
    enabled seeds that must differ.

    Returns ``(ok, report)``. Any condition that cannot be judged -- a
    missing or truncated unit, a metric one side does not carry -- is a
    failure whose report keeps the diagnostic, so the gate never passes on
    an unreadable input.
    """
    lines: list[str] = []
    ok = False
    try:
        disabled = validate_recorded_setups(pvt_unit, check_unit, draws, temp_c, resistor, uncentred, receiver=True)
        pvt, check = rx_metrics(pvt_unit), rx_metrics(check_unit)
        lines.append(f"{'metric':18s} {'pvt':>14s} {'mismatch-disabled':>18s}")
        lines += [f"{name:18s} {pvt.get(name, float('nan')):14.6g} {check.get(name, float('nan')):18.6g}"
                  for name in RX_CHECK_METRICS]
        disagreements = compare(pvt, check, RX_CHECK_METRICS)
        if draws:
            first, second = (rx_metrics(unit) for unit in draws)
            gaps = {name: abs(first[name] - second[name]) for name in first if name.startswith("trip_")
                    and name in second}
            lines.append("Enabled draws: largest trip-point gap "
                         + (f"{max(gaps.values()):.3e} mV" if gaps else "none (trip points missing)"))
            if not gaps or max(gaps.values()) <= RX_PERTURBATION_FLOOR_MV:
                disagreements.append(("seed_perturbation", RX_PERTURBATION_FLOOR_MV,
                                      max(gaps.values()) if gaps else float("nan"), 0.0))
        if population is not None:
            spread = population_spread(population, disabled, uncentred=uncentred)
            lines.append("Population " + Path(population).name + " trip-point spread: "
                         + ", ".join(f"{name} {gap:.3g} mV" for name, gap in spread.items()))
            gap = max(spread.values())
            if gap <= RX_PERTURBATION_FLOOR_MV:
                disagreements.append(("population_spread", RX_PERTURBATION_FLOOR_MV, gap, 0.0))
        lines += [f"FAIL: {name}: PVT {reference:.5g} vs mismatch-disabled {value:.5g} (allowed gap {allowed:.3g})"
                  for name, reference, value, allowed in disagreements]
        lines.append(CENTRING_NOTE[uncentred])
        ok = not disagreements
    except (OSError, EOFError, KeyError, ValueError, CampaignError, tarfile.TarError) as exc:
        lines.append(f"FAIL: cannot judge the units: {exc}")
    lines.append("PARAMETER CHECK: " + ("PASS" if ok else "FAIL"))
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.parameter_check", description=__doc__)
    parser.add_argument("pvt_unit", type=Path, help="tx-line-drive unit directory (waveform files)")
    parser.add_argument("check_unit", type=Path, help="tx-param-check unit directory")
    parser.add_argument("check_log", type=Path, nargs="?", help="optional log for legacy TX units without a stdout digest")
    parser.add_argument("--resistor-section", choices=SHEET_SECTIONS_V, help="expected resistor section (TX default: res_typ)")
    parser.add_argument("--temp-c", type=float, help="the binding point's temperature (TX form: required)")
    parser.add_argument("--draws", nargs=2, type=Path, metavar=("FIRST", "SECOND"),
                        help="unit directories of two enabled mismatch seeds")
    parser.add_argument("--out", type=Path, help="also append this report to a file")
    parser.add_argument("--uncentred", action="store_true",
                        help="the mismatch units predate DR-0006 and keep the PDK's shipped "
                             "resistor offsets (their decks must carry no re-centring)")
    parser.add_argument("--population", type=Path,
                        help="with --rx: a recorded mismatch population at the disabled unit's PVT point, "
                             "with matching enabled decks and measurable trip-point spread")
    parser.add_argument("--rx", action="store_true",
                        help="RX-DIFF form: PVT_UNIT CHECK_UNIT are rx-diff / rx-mismatch unit directories, "
                             "--draws are two enabled seeds")
    args = parser.parse_args(argv)
    if args.temp_c is None and not args.rx:
        parser.error("--temp-c is required")
    if args.rx:
        # The verdict, not the report text, sets the exit code and decides
        # whether anything enters the append-only evidence tree.
        ok, report = rx_parameter_check(args.pvt_unit, args.check_unit, args.draws, args.population,
                                        uncentred=args.uncentred, temp_c=args.temp_c, resistor=args.resistor_section)
        print("\n".join(report))
        if ok and args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("a") as handle:
                handle.write("\n".join(report) + "\n")
        return 0 if ok else 1
    report: list[str] = []

    def say(text: str) -> None:
        print(text)
        report.append(text)
    resistor = args.resistor_section or "res_typ"
    try:
        validate_recorded_setups(args.pvt_unit, args.check_unit, args.draws,
                                 args.temp_c, resistor, args.uncentred, receiver=False)
        measured, reference_source = tx_reference(args.check_unit, args.check_log, uncentred=args.uncentred)
    except (OSError, EOFError, KeyError, ValueError, CampaignError) as exc:
        parser.error(str(exc))
    say(CENTRING_NOTE[args.uncentred])
    names, pvt = recorded_metrics(args.pvt_unit)
    _, check = recorded_metrics(args.check_unit)
    disagreements = compare(pvt, check, names)
    for name in names:
        if name in pvt and name in check:
            say(f"{name:18s} pvt {pvt[name]:10.5g}  mismatch-disabled {check[name]:10.5g}")
    delta_t = args.temp_c - 27.0
    nominal = SHEET_SECTIONS_V[resistor]
    expected = nominal * (1.0 + RPPD_TC1 * delta_t + RPPD_TC2 * delta_t ** 2) + RPPD_END_OHM
    say(f"rppd reference: {measured} ohm; expected {expected:.1f} ohm ({resistor} "
          f"{nominal:g} ohm/sq at 27 C, temperature coefficients to {args.temp_c:g} C, plus {RPPD_END_OHM:g} ohm ends)")
    say(f"rppd reference source: {reference_source}")
    if measured is None or abs(measured - expected) / expected > REFERENCE_TOLERANCE:
        disagreements.append(("ref_rppd_ohm", expected, measured or float("nan"), expected * REFERENCE_TOLERANCE))
    if args.draws:
        say(f"Enabled draws: {args.draws[0]} and {args.draws[1]}")
        gap = perturbation(*args.draws)
        say(f"largest pad-voltage gap between the two seeds: {gap:.3e} V (must exceed {PERTURBATION_FLOOR_V:g})")
        if gap <= PERTURBATION_FLOOR_V:
            disagreements.append(("seed_perturbation", PERTURBATION_FLOOR_V, gap, 0.0))
    for name, reference, value, allowed in disagreements:
        say(f"FAIL: {name}: PVT {reference:.5g} vs mismatch-disabled {value:.5g} (allowed gap {allowed:.3g})")
    say("PARAMETER CHECK: " + ("FAIL" if disagreements else "PASS"))
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("a") as handle:
            handle.write("\n".join(report) + "\n")
    return 1 if disagreements else 0


if __name__ == "__main__":
    raise SystemExit(main())

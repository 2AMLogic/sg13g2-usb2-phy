"""Parameter check of the mismatch sections against their PVT point.

The spec's "Mismatch" paragraph requires the selected mismatch section, run
with mismatch disabled, to reproduce the PVT binding point before its
population is accepted, and to confirm the resistor parameters in effect.
This extracts the TX-row metrics from a `tx-param-check` unit (mismatch
sections, ``mm_en = 0``) and from the `tx-line-drive` unit of the same
corner, temperature and supply, compares every graded metric, and reads the
`rppd` sheet resistance the mismatch deck measured through its reference
divider (one square of `rppd` against an ideal 260 ohm).
"""

from __future__ import annotations

import argparse
import filecmp
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sg13g2.benches import LINE_DRIVE_LIMITS, LINE_DRIVE_OUTPUTS, edge_metrics, extract_line_drive
from sg13g2.corners import FAMILY_LIBS
from sg13g2.deck import DUT_NETLIST
from sg13g2.extract import level, read_wrdata, slope_ohms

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
    "vol_": (0, 0.005, 0), "voh_": (0, 0.005, 0), "state_": (0, 0.005, 0),
    "z_": (0.03, 0.5, 30.0),
    "t_": (0.03, 0.1, 5.0), "rf_ratio": (0.03, 0.01, 1.0), "xc_": (0.05, 0.1, 1.0),
}


def _tolerances(name: str) -> tuple[float, float, float]:
    for prefix, limits in AGREEMENT.items():
        if name.startswith(prefix):
            return limits
    return (0.05, 0.1, 1.0)


def compare(pvt: dict, check: dict, names=LINE_DRIVE_LIMITS) -> list[tuple[str, float, float, float]]:
    """``(metric, pvt, check, allowed gap)`` for every metric that disagrees."""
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


def recorded_circuit(unit: Path, frozen: Path, fixture_name: str, outputs):
    """Bind the replay to the successful unit's deck and included netlists."""
    record = json.loads((unit / "unit.json").read_text())
    key = record["key"]
    deck_file = unit.parent / (unit.name + ".spice")
    deck_bytes = deck_file.read_bytes()
    if (record["result"]["id"] != unit.name or record["result"]["status"] != "pass"
            or key["deck"] != deck_file.name or key["deck_sha256"] != hashlib.sha256(deck_bytes).hexdigest()):
        raise ValueError(f"{unit}: expected a successful unit with its recorded deck")
    deck = deck_bytes.decode()
    includes = re.findall(r'^\.include "([^"]+)"$', deck, re.MULTILINE)
    if includes != [DUT_NETLIST, fixture_name] or Path(fixture_name).name != fixture_name:
        raise ValueError(f"{unit}: generated deck and frozen inputs disagree")
    fixture_bytes = (frozen / fixture_name).read_bytes()
    hashes = {fixture_name: hashlib.sha256(fixture_bytes).hexdigest(),
              DUT_NETLIST: hashlib.sha256((unit.parent / DUT_NETLIST).read_bytes()).hexdigest()}
    if hashes != key["includes"]:
        raise ValueError(f"{unit}: frozen DUT or stimulus differs from the recorded include")
    verify_outputs(unit, record, outputs)
    return deck, spice_lines(fixture_bytes.decode()), hashes, (key["engine"], key["engine_version"])


def recorded_setup(unit: Path, role: str, temp_c: float, resistor: str):
    """Compare generated campaign decks, including their frozen DUT and stimulus."""
    frozen = unit.parent / "_batch/frozen"
    manifest = json.loads((frozen / "tb.json").read_text())
    benches = {"PVT": ("tx-line-drive",), "baseline": ("tx-param-check",),
               "draw": ("tx-param-check", "tx-mismatch")}
    bench = manifest["name"]
    if bench not in benches[role]:
        raise ValueError(f"{unit}: {role} requires {' or '.join(benches[role])}, got {bench}")

    if role == "draw":
        outputs = ("wave_main.txt",)
    elif "wrdata wave_note.txt v(padp) v(padm)" in manifest["analyses"]:
        outputs = ("wave_main.txt", "wave_note.txt", "z_hi_p.txt", "z_hi_m.txt", "z_lo_p.txt", "z_lo_m.txt")
    else:
        outputs = LINE_DRIVE_OUTPUTS
    deck, fixture, hashes, engine = recorded_circuit(unit, frozen, manifest["netlist"], outputs)
    lines = spice_lines(deck)
    params = dict(re.findall(r"^\.param (\w+)=(.+)$", deck, re.MULTILINE))
    if len(params) != sum(line.startswith(".param ") for line in lines):
        raise ValueError(f"{unit}: malformed or duplicate generated parameter")
    if not {"vdd_nom", "vdd_val", "rser_scale", "ramp_scale"} <= params.keys():
        raise ValueError(f"{unit}: missing rail or DUT parameters")
    seeds = re.findall(r"^setseed (\d+)$", deck, re.MULTILINE)
    expected_seeds = [] if role == "PVT" else [params.pop("mc_seed")]
    if seeds != expected_seeds or params.pop("mm_en") != ("0" if role == "baseline" else "1"):
        raise ValueError(f"{unit}: invalid seed or mm_en for {role}")
    seed = int(seeds[0]) if seeds else None
    if float(params["temp_c"]) != temp_c or f".temp {params['temp_c']}" not in lines:
        raise ValueError(f"{unit}: deck temperature differs from {temp_c:g} C")

    sections = {}
    for lib, section in re.findall(r'^\.lib "([^"]+)" (\w+)$', deck, re.MULTILINE):
        if section.endswith("_mismatch") != (role != "PVT"):
            raise ValueError(f"{unit}: wrong model section {section} for {role}")
        sections[lib] = section.removesuffix("_mismatch")
    by_family = {Path(lib).name: section for lib, section in sections.items()}
    if (len(by_family) != sum(line.startswith(".lib ") for line in lines)
            or by_family.keys() != set(FAMILY_LIBS.values()) or by_family[FAMILY_LIBS["res"]] != resistor):
        raise ValueError(f"{unit}: unexpected model libraries or resistor section")

    # Preserve every executable statement except the explicit role differences.
    # The reference divider and its readout occur only on the parameter bench.
    tx_fixture = [line for line in fixture if bench != "tx-param-check"
                  or line.split()[0].upper() not in ("XREF", "RREF")]
    controls = [line for line in lines if not line.startswith((".lib ", ".param ", ".include "))]
    if seed is not None:
        i = controls.index(f"setseed {seed}")
        if controls[i + 1:i + 2] != ["reset"]:
            raise ValueError(f"{unit}: missing reset after setseed")
        del controls[i:i + 2]
    tx_controls = [line for line in controls if bench != "tx-param-check"
                   or not line.startswith(("let m_ref_rppd_ohm =", "print m_ref_rppd_ohm"))]
    # SPICE accepts 1 and 1.0 for the same parameter.
    for name, value in params.items():
        try:
            params[name] = float(value)
        except ValueError:
            pass
    release = re.search(r" pdk=(\S+)", deck)
    if not release:
        raise ValueError(f"{unit}: missing PDK release")
    common = {
        "model sections": sections,
        "PDK release": release[1],
        "engine": engine,
        "rails and DUT parameters": params,
        "DUT": hashes[DUT_NETLIST],
        "stimulus circuit": tx_fixture,
        "analysis commands": tx_controls,
        "checks": {name: {k: v for k, v in limits.items() if k != "description"}
                   for name, limits in manifest["checks"].items()},
    }
    # For enabled draws even the reference divider and its readout must match.
    draw_deck = [line for line in lines if not line.startswith(("setseed ", ".param mc_seed="))]
    return common, (draw_deck, hashes), seed


def validate_inputs(pvt: Path, baseline: Path, log: Path, draws, temp_c: float, resistor: str):
    if not filecmp.cmp(log, baseline.parent / (baseline.name + ".log"), shallow=False):
        raise ValueError("supply the stdout log from the mismatch-disabled baseline")
    reference, _, _ = recorded_setup(pvt, "PVT", temp_c, resistor)

    def match_pvt(unit, role):
        settings, draw_setup, seed = recorded_setup(unit, role, temp_c, resistor)
        differences = [name for name in reference if settings[name] != reference[name]]
        if differences:
            raise ValueError(f"{unit}: {', '.join(differences)} differ from the PVT unit")
        return draw_setup, seed

    match_pvt(baseline, "baseline")
    if draws:
        (first, seed_a), (second, seed_b) = [match_pvt(unit, "draw") for unit in draws]
        if seed_a == seed_b or first != second:
            raise ValueError("enabled draws must use identical fixtures and differ only by seed")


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


def sheet_resistance(log: Path) -> float | None:
    match = re.search(r"^m_ref_rppd_ohm\s*=\s*([-+0-9.eE]+)", log.read_text(), re.MULTILINE)
    return float(match.group(1)) if match else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.parameter_check", description=__doc__)
    parser.add_argument("pvt_unit", type=Path, help="tx-line-drive unit directory (waveform files)")
    parser.add_argument("check_unit", type=Path, help="tx-param-check unit directory")
    parser.add_argument("check_log", type=Path, help="tx-param-check unit stdout log")
    parser.add_argument("--resistor-section", choices=SHEET_SECTIONS_V, default="res_typ")
    parser.add_argument("--temp-c", type=float, required=True, help="the binding point's temperature")
    parser.add_argument("--draws", nargs=2, type=Path, metavar=("FIRST", "SECOND"),
                        help="unit directories of two enabled mismatch seeds")
    parser.add_argument("--out", type=Path, help="also append this report to a file")
    args = parser.parse_args(argv)
    report: list[str] = []

    def say(text: str) -> None:
        print(text)
        report.append(text)
    try:
        validate_inputs(args.pvt_unit, args.check_unit, args.check_log, args.draws,
                        args.temp_c, args.resistor_section)
    except (OSError, EOFError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    names, pvt = recorded_metrics(args.pvt_unit)
    _, check = recorded_metrics(args.check_unit)
    disagreements = compare(pvt, check, names)
    for name in names:
        if name in pvt and name in check:
            say(f"{name:18s} pvt {pvt[name]:10.5g}  mismatch-disabled {check[name]:10.5g}")
    measured = sheet_resistance(args.check_log)
    delta_t = args.temp_c - 27.0
    nominal = SHEET_SECTIONS_V[args.resistor_section]
    expected = nominal * (1.0 + RPPD_TC1 * delta_t + RPPD_TC2 * delta_t ** 2) + RPPD_END_OHM
    say(f"rppd reference: {measured} ohm; expected {expected:.1f} ohm ({args.resistor_section} "
          f"{nominal:g} ohm/sq at 27 C, temperature coefficients to {args.temp_c:g} C, plus {RPPD_END_OHM:g} ohm ends)")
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

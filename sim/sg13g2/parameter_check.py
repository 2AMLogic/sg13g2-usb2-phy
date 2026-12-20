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
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sg13g2.benches import LINE_DRIVE_LIMITS, edge_metrics, extract_line_drive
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
#: tolerance, an absolute tolerance and a floor below which the relative
#: test uses the floor instead of the value (so a 0.09 V level is not
#: judged by a 2 % band).
AGREEMENT: dict[str, tuple[float, float, float]] = {
    "vol": (0.03, 5e-3, 1.0), "voh": (0.03, 5e-3, 1.0), "z_": (0.03, 0.5, 30.0),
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
        gap = abs(check[name] - pvt[name])
        allowed = max(absolute, relative * max(abs(pvt[name]), floor))
        if gap > allowed:
            rows.append((name, pvt[name], check[name], allowed))
    return rows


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
    parser.add_argument("--resistor-section", default="res_typ")
    parser.add_argument("--temp-c", type=float, required=True, help="the binding point's temperature")
    parser.add_argument("--draws", nargs=2, type=Path, metavar=("FIRST", "SECOND"),
                        help="unit directories of two enabled mismatch seeds")
    parser.add_argument("--out", type=Path, help="also append this report to a file")
    args = parser.parse_args(argv)
    report: list[str] = []

    def say(text: str) -> None:
        print(text)
        report.append(text)
    baseline_deck = (args.check_unit.parent / (args.check_unit.name + ".spice")).read_text()
    if not re.search(r"^\.param mm_en=0$", baseline_deck, re.MULTILINE):
        parser.error("the parameter-check baseline must have mismatch disabled")
    names, pvt = recorded_metrics(args.pvt_unit)
    check_names, check = recorded_metrics(args.check_unit)
    if names != check_names:
        parser.error("PVT and mismatch-disabled units must use matching fixture checks")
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
        seeds = []
        for unit in args.draws:
            deck = (unit.parent / (unit.name + ".spice")).read_text()
            seed = re.search(r"^setseed (\d+)$", deck, re.MULTILINE)
            if not seed or not re.search(r"^\.param mm_en=1$", deck, re.MULTILINE):
                parser.error(f"{unit.name} must be an enabled, seeded mismatch draw")
            seeds.append(seed[1])
        if seeds[0] == seeds[1]:
            parser.error("the two enabled draws must use distinct seeds")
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

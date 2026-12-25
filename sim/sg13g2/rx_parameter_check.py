"""Mismatch parameter check for the single-ended receiver benches.

The spec's "Mismatch" paragraph requires the selected mismatch section, run
with mismatch disabled, to reproduce the PVT binding point before its
population is accepted, and asks to confirm that the model perturbs the
intended instances. This takes the ``rx-se`` unit of the binding corner,
temperature and supply from the 45-point grid, the ``rx-se`` unit run on the
corner-matched mismatch sections with ``mm_en = 0``, and optionally two
enabled seeds. It checks that the two units share the DUT, the stimulus, the
rails, the temperature and every analysis command and differ only in the
model section and the mismatch switch, then compares every graded metric and
requires the two seeds to produce different transfer curves.

The receiver's transfer is the only mismatch-sensitive quantity worth
comparing; the idle rail currents are leakage at the 1e-10 A level, where a
seed changes nothing measurable, so they are reported and not compared.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sg13g2.benches import EXTRACTORS, LIMITS, OUTPUTS
from sg13g2.deck import strip_resistor_centring
from sg13g2.parameter_check import perturbation, spice_lines, verify_outputs

#: Largest difference accepted between the PVT unit and the mismatch-disabled
#: unit: trip voltages and hysteresis in volts, output levels as a fraction
#: of VDD. Below the ramps' 20 mV DC step: it relies on both units sharing
#: the sweep grid, so a crossing that moves by one sample reads as a mismatch.
TRIP_TOLERANCE_V = 0.01
LEVEL_TOLERANCE = 0.02
#: Smallest output gap (V) between the two enabled seeds' transfer curves
#: that shows the model moved the intended devices.
PERTURBATION_FLOOR_V = 0.1
_COMPARED = ("vt_", "hyst_", "rxlo_", "rxhi_", "rxse0_", "rxse1_", "wake_", "seq_partial_", "seq_p_final", "seq_m_final")
_INCLUDE = re.compile(r'^\.include "([^"]+)"$', re.MULTILINE)
_PARAM = re.compile(r"^\.param (\w+)=(.+)$", re.MULTILINE)
_LIB = re.compile(r'^\.lib "([^"]+)" (\w+)$', re.MULTILINE)
_SEED = re.compile(r"^setseed (\d+)$", re.MULTILINE)


def tolerance(name: str) -> float:
    return TRIP_TOLERANCE_V if name.startswith(("vt_", "hyst_")) else LEVEL_TOLERANCE


def compare(pvt: dict, check: dict, names) -> list[tuple[str, float, float, float]]:
    """``(metric, pvt, check, allowed gap)`` for every compared metric that disagrees."""
    rows = []
    for name in names:
        if not name.startswith(_COMPARED):
            continue
        if name not in pvt or name not in check:
            rows.append((name, float("nan"), float("nan"), 0.0))
            continue
        gap = abs(pvt[name] - check[name])
        if gap > tolerance(name):
            rows.append((name, pvt[name], check[name], tolerance(name)))
    return rows


def unit_setup(unit: Path, role: str) -> dict:
    """Read one unit's recorded deck and verify it against its own metadata.

    ``role`` is ``pvt`` (the plain corner sections, mismatch enabled, no
    seed) or ``check`` (the corner-matched ``*_mismatch`` sections with a
    seed; ``mm_en`` then says whether the draw was enabled).
    """
    unit = Path(unit)
    record = json.loads((unit / "unit.json").read_text())
    key = record["key"]
    deck_file = unit.parent / (unit.name + ".spice")
    deck_bytes = deck_file.read_bytes()
    if (record["result"]["id"] != unit.name or record["result"]["status"] != "pass"
            or key["deck"] != deck_file.name or key["deck_sha256"] != hashlib.sha256(deck_bytes).hexdigest()):
        raise ValueError(f"{unit}: expected a successful unit with its recorded deck")
    deck = deck_bytes.decode()
    includes = _INCLUDE.findall(deck)
    if len(includes) != 2 or any(Path(name).name != name for name in includes):
        raise ValueError(f"{unit}: generated deck must include exactly the DUT and the fixture")
    dut_name, fixture_name = includes
    frozen = unit.parent / "_batch/frozen"
    fixture_bytes = (frozen / fixture_name).read_bytes()
    hashes = {fixture_name: hashlib.sha256(fixture_bytes).hexdigest(),
              dut_name: hashlib.sha256((unit.parent / dut_name).read_bytes()).hexdigest()}
    if hashes != key["includes"]:
        raise ValueError(f"{unit}: frozen DUT or stimulus differs from the recorded include")
    manifest = json.loads((frozen / "tb.json").read_text())
    verify_outputs(unit, record, OUTPUTS[manifest["name"]])
    params = dict(_PARAM.findall(deck))
    if len(params) != sum(line.startswith(".param ") for line in spice_lines(deck)):
        raise ValueError(f"{unit}: malformed or duplicate generated parameter")
    # SPICE accepts 1 and 1.0 for the same parameter.
    for name, value in params.items():
        try:
            params[name] = float(value)
        except ValueError:
            pass
    seeds = _SEED.findall(deck)
    mismatched = [section.endswith("_mismatch") for _, section in _LIB.findall(deck)]
    mm_en = params["mm_en"]
    if role == "pvt":
        if seeds or mm_en != 1 or "mc_seed" in params or not mismatched or any(mismatched):
            raise ValueError(f"{unit}: a PVT unit has plain sections, mm_en = 1 and no seed")
    elif (len(seeds) != 1 or float(seeds[0]) != params.get("mc_seed") or not mismatched
          or not all(mismatched) or mm_en not in (0, 1)):
        raise ValueError(f"{unit}: a mismatch unit has *_mismatch sections, one seed and mc_seed")
    lines = spice_lines(deck)
    controls = [line for line in lines if not line.startswith((".lib ", ".param ", ".include "))]
    if seeds:
        i = controls.index(f"setseed {seeds[0]}")
        if controls[i + 1:i + 2] != ["reset"]:
            raise ValueError(f"{unit}: missing reset after setseed")
        del controls[i:i + 2]
    return {
        "experiment": manifest["name"], "unit": unit, "dut": dut_name, "fixture": fixture_name,
        "fixture_lines": spice_lines(fixture_bytes.decode()), "hashes": hashes,
        # mm_en and mc_seed are the intended differences, checked by role.
        "params": {k: v for k, v in params.items() if k not in ("mc_seed", "mm_en")},
        "seed": int(seeds[0]) if seeds else None, "mm_en": int(mm_en),
        "sections": [section.removesuffix("_mismatch") for _, section in _LIB.findall(deck)],
        "limits": list(manifest["checks"]),
    }


def validate_inputs(pvt: Path, check: Path) -> tuple[dict, dict, dict]:
    reference, disabled = unit_setup(pvt, "pvt"), unit_setup(check, "check")
    if disabled["mm_en"] != 0:
        raise ValueError(f"{check}: the parameter check needs the mismatch-disabled unit (mm_en = 0)")
    shared = ("experiment", "dut", "fixture", "fixture_lines", "hashes", "params", "sections", "limits")
    differences = [name for name in shared if disabled[name] != reference[name]]
    if differences:
        raise ValueError(f"{check}: {', '.join(differences)} differ from the PVT unit")
    controls = [line for line in strip_resistor_centring(spice_lines((check.parent / (check.name + ".spice")).read_text()))
                if not line.startswith((".lib ", ".param ", ".include ", "setseed ", "reset"))]
    if controls != [line for line in spice_lines((pvt.parent / (pvt.name + ".spice")).read_text())
                    if not line.startswith((".lib ", ".param ", ".include ", "setseed ", "reset"))]:
        raise ValueError(f"{check}: analysis commands differ from the PVT unit")
    return reference, disabled, EXTRACTORS[reference["experiment"]]


def extremes(bundle: Path, metric: str = "vt_p_rise_o0") -> tuple[Path, Path]:
    """The two seed units of ``bundle`` whose ``metric`` is lowest and highest."""
    with (bundle / "metrics.csv").open(newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["status"] == "ok" and row[metric]]
    low, high = min(rows, key=lambda r: float(r[metric])), max(rows, key=lambda r: float(r[metric]))
    return bundle / low["corner_id"], bundle / high["corner_id"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sg13g2.rx_parameter_check", description=__doc__)
    parser.add_argument("pvt_unit", type=Path, help="rx-se unit of the binding corner (45-point grid)")
    parser.add_argument("check_unit", type=Path, help="rx-se unit on the mismatch sections with mm_en = 0")
    parser.add_argument("--draws", nargs=2, type=Path, metavar=("LOW", "HIGH"),
                        help="enabled seed units whose transfer curves must differ (see extremes())")
    parser.add_argument("--out", type=Path, help="also append this report to a file")
    args = parser.parse_args(argv)
    report: list[str] = []

    def say(text: str) -> None:
        print(text)
        report.append(text)

    try:
        reference, disabled, extractor = validate_inputs(args.pvt_unit, args.check_unit)
        draws = [unit_setup(unit, "check") for unit in args.draws] if args.draws else []
        for draw in draws:
            if draw["mm_en"] != 1 or draw["unit"] == args.check_unit:
                raise ValueError(f"{draw['unit']}: a draw needs an enabled seed distinct from the disabled unit")
            differences = [name for name in ("experiment", "dut", "fixture", "fixture_lines", "hashes", "params", "sections", "limits")
                           if draw[name] != reference[name]]
            if differences:
                raise ValueError(f"{draw['unit']}: {', '.join(differences)} differ from the PVT unit")
        if draws and (draws[0]["seed"] == draws[1]["seed"]):
            raise ValueError("the two enabled draws must differ in seed")
    except (OSError, EOFError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    names = reference["limits"]
    pvt, check = extractor(args.pvt_unit), extractor(args.check_unit)
    disagreements = compare(pvt, check, names)
    for name in names:
        if name in pvt and name in check and name.startswith(_COMPARED):
            say(f"{name:28s} pvt {pvt[name]:10.5g}  mismatch-disabled {check[name]:10.5g}")
    for name in ("i33_j", "i33_k", "i33_se0", "ivdd_j", "ivdd_k", "ivdd_se0"):
        say(f"{name:28s} pvt {pvt[name]:10.3g}  mismatch-disabled {check[name]:10.3g}  (leakage, reported)")
    say(f"model sections: {' '.join(reference['sections'])} (pvt) and their *_mismatch twins (check), "
        f"mm_en {reference['mm_en']} / {disabled['mm_en']}")
    if draws:
        gap = perturbation(draws[0]["unit"], draws[1]["unit"], "p_up_o0.txt")
        trips = [extractor(draw["unit"])["vt_p_rise_o0"] for draw in draws]
        say(f"Enabled draws: seeds {draws[0]['seed']} and {draws[1]['seed']}: rising trip {trips[0]:.3f} V vs {trips[1]:.3f} V; "
            f"largest transfer-curve gap {gap:.3f} V (must exceed {PERTURBATION_FLOOR_V:g})")
        if gap <= PERTURBATION_FLOOR_V:
            disagreements.append(("seed_perturbation", PERTURBATION_FLOOR_V, gap, 0.0))
    for name, reference_value, value, allowed in disagreements:
        say(f"FAIL: {name}: PVT {reference_value:.5g} vs mismatch-disabled {value:.5g} (allowed gap {allowed:.3g})")
    say("PARAMETER CHECK: " + ("FAIL" if disagreements else "PASS"))
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("a") as handle:
            handle.write("\n".join(report) + "\n")
    return 1 if disagreements else 0


if __name__ == "__main__":
    raise SystemExit(main())

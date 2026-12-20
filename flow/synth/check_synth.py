#!/usr/bin/env python3
"""
check_synth.py -- gate and summary of the flow/synth standard-cell mapping check.

    python3 flow/synth/check_synth.py --top sg13g2_usb_utmi_phy \
        --liberty <deck.lib> --library sg13g2_stdcell --delay-ps 20833 \
        --stat <stat.json> --netlist <netlist.v> --out <summary.json> <rtl files>

Reads what Yosys wrote for flow/synth/synth.ys and exits 1 unless the design is
mapped completely to the pinned library:

  - a latch, as an internal Yosys latch cell or as a latch cell of the library;
  - an unresolved design: the census holds more than the top, or the top still
    instantiates submodules or still holds processes or memories;
  - an unmapped cell: any cell of the census or of the netlist that the pinned
    Liberty file does not define, an internal Yosys cell included.

The exit of Yosys itself is the first gate: hierarchy -check, a latch check
right after proc, and check -assert -nolatches -mapped on the mapped design.
This is the second, read from the artifacts, so it also rejects a netlist
mapped to some other library.

The cell census (stat -json) is the authority on what the design contains:
write_verilog prints an internal latch or flip-flop cell as an `always` block,
not as an instance, so a netlist scan alone cannot see those. The netlist is
scanned as well: every instance must be a cell of the pinned library, and the
per-type instance counts must equal the census.

The summary is written on every run, pass or fail. It names the top, the clock
target, the library with its corner and SHA-256, the Yosys version, the hashed
sources and the cell counts.

Exit 0 clean, 1 on any violation, 2 on usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

LIBRARY_RE = re.compile(r'^\s*library\s*\(\s*"?([^"\s()]+)"?\s*\)')
CELL_RE = re.compile(r'^\s*cell\s*\(\s*"?([^"\s()]+)"?\s*\)')
FF_RE = re.compile(r"^\s*ff\s*\(")
LATCH_RE = re.compile(r"^\s*latch\s*\(")
NOMINAL = {
    "process": re.compile(r"^\s*nom_process\s*:\s*([^;]+);"),
    "voltage_v": re.compile(r"^\s*nom_voltage\s*:\s*([^;]+);"),
    "temperature_c": re.compile(r"^\s*nom_temperature\s*:\s*([^;]+);"),
}
# An instance as write_verilog lays it out: `TYPE NAME (` alone on its line.
INSTANCE_RE = re.compile(r"^\s*([^\s()]+)\s+([^\s()]+)\s*\(\s*$")
VERILOG_KEYWORDS = frozenset({
    "module", "macromodule", "input", "output", "inout", "wire", "reg", "logic", "assign",
    "always", "initial", "function", "task", "genvar", "integer", "real", "time",
    "parameter", "localparam", "supply0", "supply1", "tri", "triand", "trior", "trireg",
    "wand", "wor", "specify", "primitive",
})


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def display(path: Path) -> str:
    """Repo-relative inside the repository, absolute elsewhere."""
    path = path.resolve()
    if path.is_relative_to(REPO_ROOT):
        return str(path.relative_to(REPO_ROOT))
    return str(path)


def read_liberty(path: Path) -> dict:
    """Library name, nominal corner and cells of a Liberty file.

    Only the group structure is read, by brace depth: a cell is a flip-flop or
    a latch when it carries an `ff` or a `latch` group of its own.
    """
    name = None
    corner: dict[str, float] = {}
    cells: dict[str, str | None] = {}
    depth = 0
    cell = None
    for line in path.read_text(errors="replace").splitlines():
        match = LIBRARY_RE.match(line)
        if match and depth == 0:
            name = match.group(1)
        match = CELL_RE.match(line)
        if match and depth == 1:
            cell = match.group(1)
            cells[cell] = None
        elif depth == 1:
            cell = None
            for key, pattern in NOMINAL.items():
                match = pattern.match(line)
                if match:
                    corner[key] = float(match.group(1))
        elif cell is not None and depth == 2:
            if FF_RE.match(line):
                cells[cell] = "flip_flop"
            elif LATCH_RE.match(line):
                cells[cell] = "latch"
        depth += line.count("{") - line.count("}")
    return {"name": name, "corner": corner, "cells": cells}


def is_latch(cell_type: str) -> bool:
    """Yosys' latch cells: $latch, $adlatch, $dlatch, $dlatchsr, $sr and their gates."""
    name = cell_type.removeprefix("\\").lower()
    return "latch" in name or name == "$sr" or name.startswith("$_sr_")


def netlist_instances(text: str) -> list[tuple[int, str]]:
    """(line, cell type) of every instance in a netlist written by Yosys."""
    found = []
    for lineno, line in enumerate(text.splitlines(), 1):
        match = INSTANCE_RE.match(line)
        if match and match.group(1) not in VERILOG_KEYWORDS:
            found.append((lineno, match.group(1).removeprefix("\\")))
    return found


def check(args: argparse.Namespace) -> dict:
    errors: list[str] = []
    liberty = read_liberty(args.liberty)
    known = liberty["cells"]
    library = liberty["name"] or args.liberty.name
    if liberty["name"] is None:
        errors.append(f"{args.liberty}: no library name found")
    elif not liberty["name"].startswith(args.library):
        errors.append(f"Liberty library is {liberty['name']!r}, not of the {args.library} family")

    try:
        census = json.loads(args.stat.read_text())
    except (OSError, ValueError) as exc:
        errors.append(f"census {display(args.stat)} cannot be read ({exc}); Yosys wrote none")
        census = {}
    top = "\\" + args.top
    modules = census.get("modules") or {}
    for other in sorted(set(modules) - {top}):
        errors.append(f"census also holds module {other}, expected only {top}")
    module = modules.get(top, {})
    if top not in modules:
        errors.append(f"census holds no module {top}")
    for counter, defect in (
        ("num_submodules", "still instantiates submodules"),
        ("num_processes", "still holds processes"),
        ("num_memories", "still holds memories"),
    ):
        if module.get(counter):
            errors.append(f"unresolved design: {top} {defect} ({module[counter]})")

    by_type: dict[str, int] = (module.get("num_cells_by_type") or {}) if top in modules else {}
    for cell_type, count in sorted(by_type.items()):
        if cell_type in known:
            if known[cell_type] == "latch":
                errors.append(f"inferred latch: {count} x {cell_type}")
        elif is_latch(cell_type):
            errors.append(f"inferred latch: {count} x {cell_type}")
        else:
            errors.append(f"unmapped cell: {count} x {cell_type} is not a cell of {library}")
    total = sum(by_type.values())
    if top in modules:
        if not total:
            errors.append("census is empty: no cell was mapped")
        elif module.get("num_cells") != total:
            errors.append(f"census lists {module['num_cells']} cells, which sum to {total} by type")

    try:
        instances = netlist_instances(args.netlist.read_text())
    except OSError as exc:
        errors.append(f"netlist {display(args.netlist)} cannot be read ({exc}); Yosys wrote none")
        instances = None
    in_netlist = Counter(cell_type for _, cell_type in instances or [])
    for cell_type, count in sorted(in_netlist.items()):
        if cell_type not in known:
            first = next(lineno for lineno, t in instances if t == cell_type)
            errors.append(f"unmapped cell in netlist: {count} x {cell_type}, first at line {first}")
    if instances is not None and top in modules and in_netlist != Counter(by_type):
        differs = sorted(
            t for t in set(in_netlist) | set(by_type) if in_netlist[t] != by_type.get(t, 0)
        )
        detail = ", ".join(
            f"{t}: {in_netlist[t]} in netlist, {by_type.get(t, 0)} in census" for t in differs
        )
        errors.append(f"netlist and census disagree ({detail})")

    return {
        "schema": 1,
        "status": "pass" if not errors else "fail",
        "violations": errors,
        "top": args.top,
        "clock_target": {
            "period_ns": args.delay_ps / 1000,
            "frequency_mhz": round(10**6 / args.delay_ps, 1),
            "abc_delay_target": args.delay_ps,
            "abc_delay_target_unit": "ps",
        },
        "library": {
            "name": liberty["name"],
            "family": args.library,
            "file": str(args.liberty),
            "sha256": sha256_file(args.liberty),
            "corner": liberty["corner"],
            "cells": len(known),
        },
        "yosys": census.get("creator"),
        "sources": [{"path": display(p), "sha256": sha256_file(p)} for p in args.rtl],
        "cells": {
            "count": total,
            "types": len(by_type),
            "flip_flops": sum(n for t, n in by_type.items() if known.get(t) == "flip_flop"),
            "latches": sum(n for t, n in by_type.items() if known.get(t) == "latch" or is_latch(t)),
            "by_type": dict(sorted(by_type.items())),
        },
        "netlist": {
            "path": display(args.netlist),
            "sha256": sha256_file(args.netlist) if args.netlist.is_file() else None,
        },
        "scope": (
            "Mapping to the library at the clock target. Not a timing, power or physical "
            "result; timing signoff is a separate result."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gate and summarize the flow/synth Yosys mapping check."
    )
    parser.add_argument("--top", required=True, help="the design's top module")
    parser.add_argument("--liberty", required=True, type=Path, help="the pinned Liberty deck")
    parser.add_argument(
        "--library", default="sg13g2_stdcell", help="the library family the deck must belong to"
    )
    parser.add_argument(
        "--delay-ps", required=True, type=int, help="the picoseconds passed to abc -D"
    )
    parser.add_argument(
        "--stat", required=True, type=Path, help="stat -json output of the mapped design"
    )
    parser.add_argument("--netlist", required=True, type=Path, help="the mapped netlist")
    parser.add_argument("--out", required=True, type=Path, help="where to write the summary")
    parser.add_argument("rtl", nargs="+", type=Path, help="the Verilog sources Yosys read")
    args = parser.parse_args(argv)
    if args.delay_ps <= 0:
        parser.error("--delay-ps must be positive")
    try:
        summary = check(args)
    except OSError as exc:
        print(f"check_synth: {exc}", file=sys.stderr)
        return 2

    args.out.write_text(json.dumps(summary, indent=2) + "\n")
    cells = summary["cells"]
    print(
        f"flow/synth: {args.top} -> {summary['library']['name']} at a {args.delay_ps} ps target: "
        f"{cells['count']} cells, {cells['flip_flops']} flip-flops, {cells['types']} types; "
        f"{summary['status']}; summary in {display(args.out)}"
    )
    for error in summary["violations"]:
        print(f"ERROR: {error}", file=sys.stderr)
    return 1 if summary["violations"] else 0


if __name__ == "__main__":
    sys.exit(main())

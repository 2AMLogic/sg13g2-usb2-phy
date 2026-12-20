#!/usr/bin/env python3
"""
selftest.py -- the negative controls of the flow/synth mapping check.

    make -C flow/synth selftest

Runs the check on throwaway copies under flow/build/synth/selftest/ and requires
each copy to be rejected for the defect injected into it:

  latch     In sg13g2_usb_utmi_phy.v the reset synchronizer loses its clock
            edge and its else branch, so it holds level-sensitively and Yosys
            infers a latch for rst_sync. The check has to refuse it at
            inference: left to the optimizer, this latch folds into constants
            that hold every flip-flop in reset, and the design maps to nothing,
            which the final gate would report only as an empty census.
  missing   usb_linestate.v is removed from the copy, so the top instantiates
            a module the file set no longer defines.
  unmapped  In a copy of the passing run's netlist and census, one inverter is
            relabelled with Yosys' internal $_NOT_ cell, which no Liberty file
            defines. Only the summary checker runs on this copy.

A control passes only when the run fails and its output names the injected
defect: a run that fails for another reason (a typo in the copy, a missing PDK)
proves nothing about the check, and a run that passes is a hole in it.

Exit 0 when every control is rejected as required, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP_FILE = Path("sg13g2_usb_utmi_phy.v")
MISSING_FILE = Path("common/usb_linestate.v")
# The latch control rewrites the reset synchronizer of the top:
#   always @(posedge clk_48m or negedge rst_n) begin
#       if (!rst_n) rst_sync <= 2'b00;
#       else        rst_sync <= {rst_sync[0], 1'b1};
#   end
CLOCKED = "always @(posedge clk_48m or negedge rst_n) begin"
HOLDING = "always @(*) begin"
ELSE = re.compile(r"^\s*else\s+rst_sync\s*<=\s*\{rst_sync\[0\],\s*1'b1\};\s*$")
# What the rejected run must print, as a case-insensitive regular expression.
EXPECTED = {
    "latch": r"is a latch of type",
    "missing": r"is not part of the design",
    "unmapped": r"unmapped cell",
}


def fail(message: str) -> None:
    print(f"selftest: FAIL - {message}", file=sys.stderr)
    sys.exit(1)


def copy_rtl(rtl_root: Path, work: Path) -> Path:
    rtl = work / "rtl"
    shutil.copytree(rtl_root, rtl)
    return rtl


def make_latch(rtl: Path) -> None:
    path = rtl / TOP_FILE
    lines = path.read_text().splitlines(keepends=True)
    clocked = [n for n, line in enumerate(lines) if line.strip() == CLOCKED]
    branches = [n for n, line in enumerate(lines) if ELSE.match(line)]
    if len(clocked) != 1 or branches != [clocked[0] + 2]:
        fail(f"the latch control no longer applies to {TOP_FILE}: the reset synchronizer moved")
    lines[clocked[0]] = lines[clocked[0]].replace(CLOCKED, HOLDING)
    del lines[branches[0]]
    path.write_text("".join(lines))


def make_missing(rtl: Path) -> None:
    victim = rtl / MISSING_FILE
    if not victim.is_file():
        fail(f"the missing-module control no longer applies: {MISSING_FILE} is not in rtl/")
    victim.unlink()


def make_unmapped(build: Path, out: Path, top: str) -> None:
    lines = (build / "netlist.v").read_text().splitlines(keepends=True)
    inverters = [n for n, line in enumerate(lines) if line.startswith("  sg13g2_inv_1 ")]
    if not inverters:
        fail("the passing netlist has no sg13g2_inv_1 instance for the unmapped control to relabel")
    lines[inverters[0]] = lines[inverters[0]].replace("sg13g2_inv_1 ", "$_NOT_ ", 1)
    (out / "netlist.v").write_text("".join(lines))
    census = json.loads((build / "stat.json").read_text())
    module = census["modules"]["\\" + top]
    module["num_cells_by_type"]["$_NOT_"] = 1
    module["num_cells_by_type"]["sg13g2_inv_1"] -= 1
    (out / "stat.json").write_text(json.dumps(census, indent=3) + "\n")


def run(make: str, target: str, variables: list[str], log: Path) -> tuple[int, str]:
    command = [make, "--no-print-directory", *variables, target]
    result = subprocess.run(command, cwd=HERE, capture_output=True, text=True, check=False)
    output = result.stdout + result.stderr
    log.write_text(output)
    return result.returncode, output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Negative controls for the flow/synth mapping check."
    )
    parser.add_argument("--make", default="make", help="the make that runs the check")
    parser.add_argument("--rtl-root", required=True, type=Path)
    parser.add_argument("--top", required=True)
    parser.add_argument("--build", required=True, type=Path, help="outputs of the passing check")
    args = parser.parse_args(argv)
    # Absolute: the copies are made from this process's directory, the check
    # itself from flow/synth.
    rtl_root, build = args.rtl_root.resolve(), args.build.resolve()

    selftest = build / "selftest"
    shutil.rmtree(selftest, ignore_errors=True)
    for name in EXPECTED:
        (selftest / name / "out").mkdir(parents=True)
    make_latch(copy_rtl(rtl_root, selftest / "latch"))
    make_missing(copy_rtl(rtl_root, selftest / "missing"))
    make_unmapped(build, selftest / "unmapped" / "out", args.top)

    failed = False
    for name, expected in EXPECTED.items():
        work = selftest / name
        if name == "unmapped":
            # This control edits artifacts, so only the checker runs on it.
            target, variables = "summarize", [f"BUILD={work / 'out'}"]
        else:
            target, variables = "check", [f"RTL_ROOT={work / 'rtl'}", f"BUILD={work / 'out'}"]
        code, output = run(args.make, target, variables, work / f"{name}.log")
        evidence = next((line.strip() for line in output.splitlines()
                         if re.search(expected, line, re.IGNORECASE)), None)
        if code == 0:
            print(f"selftest: FAIL - the check accepted the {name} control", file=sys.stderr)
            failed = True
        elif evidence is None:
            print(f"selftest: FAIL - the {name} control failed without naming its defect; "
                  f"see {work / f'{name}.log'}", file=sys.stderr)
            failed = True
        else:
            print(f"selftest: {name} control rejected as required: {evidence}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

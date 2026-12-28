#!/usr/bin/env python3
"""Check the xschem sheets in design/ against the committed TX netlist.

    python3 design/netlist.py --check           # the gate: exit 0 = match
    python3 design/netlist.py --check -v        # also print what was netlisted
    python3 design/netlist.py --export FILE     # write the xschem export for a diff

design/usb2_fs_tx.spice is hand-written and is the source of every TX record
under sim/: the 45-point grid bundle freezes it byte for byte, and
``sg13g2.campaign.resolve_bindings`` refuses a binding grid whose copy differs
from the current file. The netlist is therefore not regenerated from the
sheets. The direction is the other way round: ``design/usb2_fs_tx.sch`` (with
``usb2_fs_lvlshev`` and ``usb2_fs_tx_slewstage`` beneath it) is netlisted
through ``klt netlist`` -- headless, bounded, xschem's electrical rule check
on -- and every ``.subckt`` is compared with the committed file.

What "matches" means, precisely:

* the same set of ``.subckt`` names;
* for each, the same ordered port list and the same subcircuit parameters;
* the same set of instances: name, nets in pin order, model (or value) and
  the instance parameters. Every device card counts, ``X`` or not, so a stray
  resistor or capacitor on a sheet is a difference; a repeated instance name,
  a dot-card other than ``.subckt``/``.ends``/``.end`` and a card outside any
  subcircuit are errors. Comments, blank lines, ``+`` continuation lines and
  the order of instances are not compared.

One xschem limit is handled explicitly. With ``top_is_subckt`` xschem writes
the *top* sheet's ``.subckt`` line without parameters, so the parameters of
``usb2_fs_tx`` are read from its symbol's ``template`` -- the values every
instantiation of the cell receives -- and compared with the committed header.
The two sub-circuits are netlisted as expanded symbols and carry their full
headers, so for them the netlist itself is compared.

The symbol, sheet and port invariants are checked too: ``design/`` holds only
the three cells' sheets and symbols, each ``.sym`` pin list
equals its sheet's pin order and the committed port order, and each symbol's
``format`` passes every template parameter to the argument of the same name.

The PDK is resolved through ``sim/pdk.json`` (``harness.pdk.find_pdk``), the
one resolution every deck under sim/ uses; ``klt`` must be on PATH.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parent
REPO_ROOT = DESIGN_DIR.parent
XSCHEMRC = DESIGN_DIR / "xschemrc"
COMMITTED = DESIGN_DIR / "usb2_fs_tx.spice"

sys.path.insert(0, str(REPO_ROOT / "sim"))
from harness.pdk import Pdk, PdkConfigError, PdkNotFound, find_pdk

TOP_CELL = "usb2_fs_tx"
CELLS = (TOP_CELL, "usb2_fs_lvlshev", "usb2_fs_tx_slewstage")

SUBCKT_RE = re.compile(r"^\.subckt\s+(\S+)\s*(.*)$", re.IGNORECASE)
KEY_VALUE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SYM_PIN_RE = re.compile(r"^B\s+5\s+\S+\s+\S+\s+\S+\s+\S+\s*\{\s*name=(\S+)\s+dir=")
SCH_PIN_RE = re.compile(r"^C\s*\{(i|o|io)pin\.sym\}\s*.*\{name=\S+\s+lab=(\S+)\}")
K_BLOCK_RE = re.compile(r"^K\s*\{(.*?)^\}", re.MULTILINE | re.DOTALL)
ATTRIBUTE_RE = re.compile(r'(\w+)=((?:"[^"]*")|(?:\S+))')


class CheckError(RuntimeError):
    pass


@dataclass(frozen=True)
class Instance:
    name: str
    nets: tuple[str, ...]
    model: str
    params: dict[str, str] = field(hash=False, compare=True)


@dataclass
class Subckt:
    name: str
    ports: list[str]
    params: dict[str, str]
    instances: list[Instance]


def _fold(text: str) -> list[str]:
    """SPICE cards: drop comments and blank lines, join '+' continuations."""
    cards: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+"):
            if not cards:
                raise CheckError("a '+' continuation line starts the netlist")
            cards[-1] += " " + line[1:].strip()
        else:
            cards.append(line)
    return cards


def _split(tokens: list[str]) -> tuple[list[str], dict[str, str]]:
    """Separate positional tokens from ``key=value`` parameters."""
    params = {}
    positional = []
    for token in tokens:
        if KEY_VALUE.match(token):
            key, value = token.split("=", 1)
            params[key] = value
        else:
            positional.append(token)
    return positional, params


def parse_netlist(text: str) -> dict[str, Subckt]:
    """Parse every ``.subckt`` of a SPICE netlist into its canonical form.

    Nothing is skipped: each device card inside a subcircuit, whatever its
    prefix, becomes an instance to be compared, and a card that cannot be one
    (a dot-card, a repeated instance name, anything outside a subcircuit) is
    an error. So is an unbalanced library: the cells are flat, so a nested
    ``.subckt``, an unmatched ``.ends`` or a subcircuit left open at the end
    is rejected, as ngspice would reject it.
    """
    subckts: dict[str, Subckt] = {}
    current: Subckt | None = None
    for card in _fold(text):
        match = SUBCKT_RE.match(card)
        if match:
            if current is not None:
                raise CheckError(f".subckt {match.group(1)} opens inside {current.name}, which has no .ends")
            positional, params = _split(match.group(2).split())
            current = Subckt(match.group(1), positional, params, [])
            if current.name in subckts:
                raise CheckError(f".subckt {current.name} is defined twice")
            subckts[current.name] = current
        elif card.lower().split()[0] == ".ends":
            if current is None:
                raise CheckError(f"{card} closes no open subcircuit")
            named = card.split()[1:]
            if named and [n.lower() for n in named] != [current.name.lower()]:
                raise CheckError(f"{card} does not close .subckt {current.name}")
            current = None
        elif current is None:
            if card.lower() != ".end":
                raise CheckError(f"unexpected card outside any subcircuit: {card}")
        elif card.startswith("."):
            raise CheckError(f"{current.name}: unexpected card inside the subcircuit: {card}")
        else:
            tokens = card.split()
            positional, params = _split(tokens[1:])
            if len(positional) < 2:
                raise CheckError(f"{current.name}: {tokens[0]} has no model")
            if any(inst.name.lower() == tokens[0].lower() for inst in current.instances):
                raise CheckError(f"{current.name}: instance {tokens[0]} appears twice")
            current.instances.append(Instance(tokens[0], tuple(positional[:-1]), positional[-1], params))
    if current is not None:
        raise CheckError(f".subckt {current.name} has no .ends")
    return subckts


def _read(path: Path) -> str:
    try:
        return path.read_text()
    except OSError as exc:
        shown = path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path
        raise CheckError(f"{shown} is missing or unreadable: {exc.strerror}") from exc


def symbol_pins(cell: str) -> list[str]:
    """Pin names in order from ``design/<cell>.sym``."""
    return [m.group(1) for m in map(SYM_PIN_RE.match, _read(DESIGN_DIR / f"{cell}.sym").splitlines()) if m]


def schematic_ports(cell: str) -> list[str]:
    """Port names in order from the ipin/opin/iopin instances of ``design/<cell>.sch``."""
    ports = []
    for line in _read(DESIGN_DIR / f"{cell}.sch").splitlines():
        match = SCH_PIN_RE.match(line)
        if match:
            ports.append(match.group(2))
    return ports


def symbol_attributes(cell: str) -> dict[str, str]:
    block = K_BLOCK_RE.search(_read(DESIGN_DIR / f"{cell}.sym"))
    if not block:
        raise CheckError(f"{cell}.sym has no K {{...}} block")
    return {key: value.strip('"') for key, value in ATTRIBUTE_RE.findall(block.group(1))}


def template_params(cell: str) -> dict[str, str]:
    """The parameters an instantiation of ``cell`` receives by default."""
    template = symbol_attributes(cell).get("template", "")
    return {key: value.strip('"') for key, value in ATTRIBUTE_RE.findall(template) if key != "name"}


def compare(committed: dict[str, Subckt], netlisted: dict[str, Subckt], top_params: dict[str, str]) -> list[str]:
    """Structural differences between two parsed netlists, as messages.

    ``top_params`` supplies the parameters of the top-level cell, which
    xschem omits from the top sheet's ``.subckt`` line.
    """
    failures: list[str] = []
    if set(netlisted) - set(committed):
        extra = sorted(set(netlisted) - set(committed))
        failures.append(f"netlist defines subcircuits the committed file lacks: {extra}")
    if set(committed) - set(netlisted):
        failures.append(f"netlist lacks subcircuits of the committed file: {sorted(set(committed) - set(netlisted))}")
    for name, want in committed.items():
        have = netlisted.get(name)
        if have is None:
            continue
        if have.ports != want.ports:
            failures.append(f"{name}: ports differ\n    committed: {' '.join(want.ports)}\n"
                            f"    netlisted: {' '.join(have.ports)}")
        have_params = top_params if name == TOP_CELL else have.params
        if have_params != want.params:
            failures.append(f"{name}: subcircuit parameters differ\n    committed: {want.params}\n"
                            f"    netlisted: {have_params}")
        failures.extend(_compare_instances(name, want.instances, have.instances))
    return failures


def _compare_instances(name: str, want: list[Instance], have: list[Instance]) -> list[str]:
    by_name_want = {inst.name: inst for inst in want}
    by_name_have = {inst.name: inst for inst in have}
    failures = []
    for missing in sorted(set(by_name_want) - set(by_name_have)):
        failures.append(f"{name}: {missing} is in the committed netlist but not in the netlisted sheet")
    for extra in sorted(set(by_name_have) - set(by_name_want)):
        failures.append(f"{name}: {extra} is netlisted from the sheet but not in the committed netlist")
    for inst_name in sorted(set(by_name_want) & set(by_name_have)):
        a, b = by_name_want[inst_name], by_name_have[inst_name]
        if a.nets != b.nets:
            failures.append(f"{name}: {inst_name} nets differ\n    committed: {' '.join(a.nets)}\n"
                            f"    netlisted: {' '.join(b.nets)}")
        if a.model != b.model:
            failures.append(f"{name}: {inst_name} model {a.model} committed, {b.model} netlisted")
        if a.params != b.params:
            failures.append(f"{name}: {inst_name} parameters differ\n    committed: {a.params}\n"
                            f"    netlisted: {b.params}")
    return failures


def check_symbols(committed: dict[str, Subckt]) -> list[str]:
    """Symbol / sheet / committed-port invariants for every cell."""
    failures = []
    for suffix, kind in (("sch", "sheets"), ("sym", "symbols")):
        on_disk = sorted(path.stem for path in DESIGN_DIR.glob(f"*.{suffix}"))
        if on_disk != sorted(CELLS):
            failures.append(f"design/ holds {kind} {on_disk}; this check covers {sorted(CELLS)}")
    for cell in CELLS:
        want = committed[cell].ports if cell in committed else None
        pins = symbol_pins(cell)
        ports = schematic_ports(cell)
        if pins != ports:
            failures.append(f"{cell}: symbol pins and sheet ports disagree.\n    {cell}.sym: {pins}\n"
                            f"    {cell}.sch: {ports}")
        if want is not None and pins != want:
            failures.append(f"{cell}: symbol pin order is not the committed port order.\n"
                            f"    {cell}.sym: {pins}\n    committed: {want}")
        failures.extend(_check_format(cell))
    return failures


def _check_format(cell: str) -> list[str]:
    """The symbol's ``format`` passes each template parameter to its own name.

    The expected card is exactly ``@name @pinlist @symname`` followed by one
    ``key=@key`` per template parameter (in any order), so a crossed, literal,
    repeated or additional argument is a failure.
    """
    tokens = symbol_attributes(cell).get("format", "").split()
    head = ["@name", "@pinlist", "@symname"]
    failures = []
    if tokens[:len(head)] != head:
        failures.append(f"{cell}.sym: the format string does not start with {' '.join(head)}")
    arguments = tokens[len(head):]
    expected = [f"{key}=@{key}" for key in template_params(cell)]
    for want in expected:
        key = want.split("=")[0]
        have = [token for token in arguments if token.split("=")[0] == key]
        if not have:
            failures.append(f"{cell}.sym: template parameter {key} is not forwarded by the format string")
        elif have != [want]:
            failures.append(f"{cell}.sym: the format string passes {' '.join(have)}; expected {want}")
    keys = {want.split("=")[0] for want in expected}
    for token in arguments:
        if token.split("=")[0] not in keys:
            failures.append(f"{cell}.sym: the format string passes {token}, which is no template parameter")
    return failures


def run_klt_netlist(pdk: Pdk, out: Path, verbose: bool = False) -> str:
    """Netlist ``design/<TOP_CELL>.sch`` through ``klt netlist``; return the text."""
    sch = DESIGN_DIR / f"{TOP_CELL}.sch"
    cmd = [
        "klt", "netlist", str(sch), "-o", str(out),
        "--rcfile", str(XSCHEMRC),
        "--pdk", pdk.variant, "--pdk-root", str(pdk.path.parent),
        "--erc", "--no-provenance-header",
    ]
    env = dict(os.environ, PDK_ROOT=str(pdk.path.parent), PDK=pdk.variant)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
    except FileNotFoundError as exc:
        raise CheckError("klt not found on PATH -- install the pinned klayout-tools release") from exc
    if verbose:
        print(proc.stdout.rstrip())
    if proc.returncode != 0 or not out.is_file():
        raise CheckError(f"klt netlist failed (exit {proc.returncode}):\n{proc.stdout}\n{proc.stderr}")
    return out.read_text()


def _refuse_reference(export: Path) -> None:
    """Never let an export overwrite the netlist of record, under any path to it."""
    same = export.resolve() == COMMITTED.resolve() or (
        export.exists() and COMMITTED.exists() and export.samefile(COMMITTED))
    if same:
        raise CheckError(f"--export {export} is the committed netlist of record; choose another file")


def check(pdk: Pdk, verbose: bool = False, export: Path | None = None) -> list[str]:
    if export is not None:
        _refuse_reference(export)
    committed = parse_netlist(_read(COMMITTED))
    with tempfile.TemporaryDirectory(prefix="sg13g2-usb2-phy-netlist-") as tmp:
        text = run_klt_netlist(pdk, Path(tmp) / f"{TOP_CELL}.spice", verbose)
    if export is not None:
        export.write_text(text)
    netlisted = parse_netlist(text)
    if verbose:
        for name, sub in netlisted.items():
            print(f"  {name}: {len(sub.ports)} ports, {len(sub.instances)} instances")
    failures = check_symbols(committed)
    failures += compare(committed, netlisted, template_params(TOP_CELL))
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="netlist the sheets and compare with the committed netlist")
    mode.add_argument("--export", type=Path, metavar="FILE", help="write the xschem export to FILE (also checks)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    try:
        pdk = find_pdk(REPO_ROOT / "sim")
    except (PdkNotFound, PdkConfigError) as exc:
        print(f"design/netlist.py: {exc}", file=sys.stderr)
        return 2
    try:
        failures = check(pdk, verbose=args.verbose, export=args.export)
    except CheckError as exc:
        print(f"design/netlist.py: {exc}", file=sys.stderr)
        return 1
    if failures:
        print("FAIL: the xschem sheets do not reproduce design/usb2_fs_tx.spice:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1
    print(f"OK: {TOP_CELL}.sch and its two sub-sheets netlist (klt netlist, ERC clean) to the "
          f"committed {COMMITTED.relative_to(REPO_ROOT)}: same ports, parameters and instances.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

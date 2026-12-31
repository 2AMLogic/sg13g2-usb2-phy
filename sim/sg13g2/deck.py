"""Deck composition for SG13G2 decks carried by ``klt sim``.

GENERIC MECHANICS come from ``sim/harness``: manifest loading and fragment
discipline (``harness.testbench``), the PVT parameters ``vdd_val`` /
``vdd_nom`` / ``temp_c`` and the reserved-name checks
(``harness.testbench``), measurement parsing
(``harness.runner.parse_measurements``). This module composes the deck,
because three things are specific to
IHP-Open-PDK and to the fleet's deck transport:

- the corner is spread over three per-family libraries (``sg13g2.corners.FAMILY_LIBS``)
  instead of the single ``sim/pdk.json`` ``model_lib``;
- the PSP103 / r3_cmc models are OSDI binaries loaded by ``pre_osdi`` control
  lines (the ``.pre_osdi`` dot command does not exist in ngspice), which the
  fleet runner resolves through ``$PDK_ROOT`` on the executing host;
- a deck shipped off-host must name model files and staged inputs by
  ``$PDK_ROOT`` / relative spelling, never by an absolute path of the
  submitting host (``klt sim`` refuses those before launch).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from harness.corners import PvtPoint
from harness.pdk import Pdk
from harness.runner import absolute_path
from harness.testbench import (
    Testbench,
    directive_kind,
    _reserved_param_message,
    load as _load,
    reserved_param_collisions,
    validate_fragment_param_ownership,
)

from sg13g2.corners import FAMILY_LIBS, MODELS_DIR, lib_sections, osdi_lines

#: The transmitter every bench simulated before a manifest could name its
#: own design; still the default when a manifest carries no ``dut`` key.
DUT_NETLIST = "usb2_fs_tx.spice"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DUT = REPO_ROOT / "design" / DUT_NETLIST
RX_DIFF_DUT = REPO_ROOT / "design" / "usb2_fs_rx.spice"
RPU_DUT = REPO_ROOT / "design" / "usb2_fs_rpu.spice"

#: Manifest key naming the netlist a bench simulates, relative to the
#: repository root (``design/usb2_fs_rx_se.spice``). The generic loader
#: rejects unknown top-level keys, so this is the one key the block layer
#: adds; an absent key selects by experiment name (see :func:`dut_path`).
DUT_KEY = "dut"

#: Instance parameters every bench passes to its DUT, with their defaults, so
#: a per-point override (a Monte-Carlo switch, a negative-control scale or
#: offset) reaches the subcircuit instead of being shadowed by its own
#: defaults. A bench on a manifest-named leaf lists its own in ``params``.
DUT_PARAMS: dict[str, str | float] = {"mm_en": 1, "rser_scale": 1, "ramp_scale": 1}
RX_DUT_PARAMS: dict[str, str | float] = {"mm_en": 1, "vos_mv": 0}


def load(directory: str | Path) -> Testbench:
    """``harness.testbench.load`` plus this block's ``dut`` manifest key."""
    return _load(directory, extra_keys=(DUT_KEY,))


def default_dut(experiment: str) -> Path:
    """The design of a bench whose manifest names none: ``rx-*`` benches
    simulate the differential receiver, ``rpu-*`` benches the switched D+
    pull-up, everything else the transmitter."""
    if experiment.startswith("rx-"):
        return RX_DIFF_DUT
    return RPU_DUT if experiment.startswith("rpu-") else DEFAULT_DUT


def dut_path(tb: Testbench) -> Path:
    """The design netlist ``tb`` simulates.

    Read from the bytes the manifest was parsed from, never a later read of
    the live file, so a bench and its DUT cannot be mismatched by an edit
    between the two reads.
    """
    try:
        manifest = json.loads(tb.captured_manifest())
    except (OSError, ValueError):
        # A hand-built Testbench has no manifest to name a design.
        return default_dut(tb.experiment)
    if DUT_KEY not in manifest:
        return default_dut(tb.experiment)
    declared = manifest[DUT_KEY]
    if not isinstance(declared, str) or not declared.strip():
        raise ValueError(f"{tb.name}: manifest 'dut' must be a non-blank path")
    path = REPO_ROOT / declared
    if not path.is_file():
        raise FileNotFoundError(f"{tb.name}: manifest 'dut' {declared!r} is not a file under {REPO_ROOT}")
    return path


#: The instance parameter a leaf's negative control scales. The transmitter
#: scales its series termination; the single-ended receivers scale the input
#: NMOS of the Schmitt trigger, which moves both trip voltages.
SCALE_PARAMS: dict[str, str] = {DUT_NETLIST: "rser_scale", "usb2_fs_rx_se.spice": "n_scale"}


def scale_param(tb: Testbench) -> str:
    """Name of the DUT parameter the negative-control ``--scale`` multiplies."""
    try:
        return SCALE_PARAMS[dut_path(tb).name]
    except KeyError:
        raise ValueError(f"{tb.name}: design {dut_path(tb).name} declares no negative-control parameter") from None


#: LV-rail override parameter. A deck defines it at -1 (no override) so a
#: fragment can take VDD from the mandated pairing or from a per-point value.
LV_RAIL_PARAM = "vdd_lv_ovr"
LV_RAIL_DEFAULT = -1


def dut_params(tb: Testbench) -> dict[str, str | float]:
    """The DUT instance parameters a deck defines for ``tb``.

    The transmitter and the differential receiver have fixed sets; any other
    bench supplies its own through the manifest ``params``, so a leaf never
    receives a parameter its subcircuits do not declare.
    """
    design = dut_path(tb)
    if design == DEFAULT_DUT:
        return DUT_PARAMS
    return RX_DUT_PARAMS if design == RX_DIFF_DUT else {}


#: IHP resistor subcircuits whose ``*_mismatch`` form draws its deviation
#: counts around 1 (DR-0006); each holds one r3_cmc device, ``nr1``.
RESISTOR_SUBCKTS: tuple[str, ...] = ("rsil", "rhigh", "rppd")
RESISTOR_CENTRING_PDK_VERSION = "0.3.0"
#: Any control line that rewrites a mismatch count.
_COUNT_ALTER = re.compile(r"alter(?:mod|param)?\b.*\bnsmm_", re.IGNORECASE)
_DRAW_COMMAND = re.compile(r"\s*(?:setseed|reset)\b", re.IGNORECASE)
_CONTROL_SETUP = re.compile(r"(?:set (?:numdgt=\d+|noaskquit|num_threads=\d+)|pre_osdi [^\s;]+)")
_CARD_COMMENT = re.compile(r";|//|(?:^|\s)\$")
_CONDITIONAL_CARD = re.compile(r"\.(?:if|elseif|else|endif)\b", re.IGNORECASE)


def require_resistor_centring_release(version: str) -> None:
    """DR-0006 covers the shipped offset in exactly this PDK release."""
    if version != RESISTOR_CENTRING_PDK_VERSION:
        raise ValueError(f"DR-0006 resistor centring requires IHP-Open-PDK "
                         f"{RESISTOR_CENTRING_PDK_VERSION}, found {version}")


def uses_resistor_mismatch(point: PvtPoint) -> bool:
    return any(library == FAMILY_LIBS["res"] and section.endswith("_mismatch")
               for library, section in lib_sections(point.corner))


@dataclass
class _Scope:
    """One subcircuit body: its X cards and the definitions nested in it."""

    cards: list[str] = field(default_factory=list)
    subckts: dict[str, "_Scope"] = field(default_factory=dict)


def _cards(text: str) -> list[str]:
    """Logical cards with comments removed, continuations joined and the
    optional spellings of an instance's parameters (``w = 1u``, ``params:``)
    reduced to ``w=1u``."""
    cards: list[str] = []
    for raw in text.splitlines():
        line = _CARD_COMMENT.split(raw, maxsplit=1)[0].strip()
        if line.startswith("+") and cards:
            cards[-1] += " " + line[1:].strip()
        elif line and not line.startswith("*"):
            cards.append(line)
    return [re.sub(r"\s*=\s*", "=", re.sub(r"(?i)(?<!\S)params:", " ", card)).strip() for card in cards]


def resistor_instances(*netlists: str) -> list[tuple[str, str]]:
    """``(ngspice device, instance card)`` of every PDK resistor the netlists
    instantiate, through any depth of their own subcircuits.

    Directives are read as ngspice reads them (:func:`directive_kind`), so
    ``.macro`` / ``.eom`` delimit a subcircuit too, and a definition nested in
    another is visible only inside it. Conditional cards require evaluation
    by ngspice, so refuse them before generating a resistor inventory.
    """
    top = _Scope()
    for text in netlists:
        stack = [top]
        for card in _cards(text):
            tokens = card.split()
            kind = directive_kind(tokens[0])
            if _CONDITIONAL_CARD.match(tokens[0]):
                raise ValueError("resistor centring cannot inventory a conditional netlist")
            if kind == ".subckt":
                stack.append(stack[-1].subckts.setdefault(tokens[1].lower(), _Scope()))
            elif kind == ".ends":
                if len(stack) > 1:
                    stack.pop()
            elif tokens[0][0].lower() == "x":
                stack[-1].cards.append(card)

    def walk(scope: _Scope, visible: dict[str, _Scope], prefix: str) -> Iterator[tuple[str, str]]:
        visible = {**visible, **scope.subckts}
        for card in scope.cards:
            tokens = card.split()
            end = next((i for i, token in enumerate(tokens) if "=" in token), len(tokens))
            name, cell = tokens[0].lower(), tokens[end - 1].lower()
            if cell in RESISTOR_SUBCKTS:
                yield f"n.{prefix}{name}.nr1", card
            elif cell in visible:
                yield from walk(visible[cell], visible, f"{prefix}{name}.")

    return list(walk(top, {}, ""))


def resistor_centring_lines(*netlists: str) -> list[str]:
    """Control lines that move every resistor's mismatch counts to zero mean.

    The PDK's mismatch subcircuits set ``nsmm_* = gauss(1, 1, ...)``: one
    standard deviation high, and exactly 1 with ``mm_ok=0``. Subtracting 1
    from the value each instance drew leaves a standard normal count when
    mismatch is enabled and 0, the plain section's resistor, when it is
    disabled. They belong after ``reset``, which draws again.
    """
    return [f"alter {device} nsmm_{what} = @{device}[nsmm_{what}] - 1"
            for device, _ in resistor_instances(*netlists) for what in ("rsh", "w", "l")]


def strip_resistor_centring(controls: list[str], expected: list[str], seed: int | None) -> list[str]:
    """Validate the draw setup and return the deck statements shared with PVT.

    A seeded deck starts its bench commands with ``setseed`` / ``reset`` and
    the expected corrections. An empty list covers as-shipped mismatch
    records and designs without resistors. A plain deck has no draw setup.
    """
    if controls.count(".control") != 1 or controls.count(".endc") != 1:
        raise ValueError("expected one generated .control block")
    start, stop = controls.index(".control") + 1, controls.index(".endc")
    if start > stop:
        raise ValueError("expected one generated .control block")
    while start < stop and _CONTROL_SETUP.fullmatch(controls[start]):
        start += 1
    setup = [f"setseed {seed}", "reset"] if seed is not None else []
    if controls[start:start + len(setup)] != setup:
        raise ValueError("expected setseed followed by reset before the first bench command")
    first_count = start + len(setup)
    end = first_count + len(expected)
    rest = controls[:start] + controls[end:]
    if controls[first_count:end] != expected or any(_COUNT_ALTER.match(line) for line in rest):
        want = (f"the {len(expected)} re-centring commands of its netlists directly after reset"
                if expected else "no re-centring commands")
        raise ValueError(f"resistor centring: expected {want}")
    if any(_DRAW_COMMAND.match(line) for line in rest):
        raise ValueError("unexpected setseed or reset outside the initial mismatch setup")
    return rest


#: Prefix of a ``measure`` expression that ngspice does not evaluate: the
#: bench extractor derives that metric from the unit's waveform files.
PYTHON_METRIC = "python:"

_METRIC_ASSIGNMENT = re.compile(r"\s*let\s+(m_\w+)\s*=", re.IGNORECASE)
# Match a list of vectors (e.g. "print v(out) m_probe"). An arithmetic
# expression such as "print m_probe + 1" does not report m_probe itself.
_PRINT_VECTORS = re.compile(r"\s*print((?:\s+[\w.]+(?:\(\S*\))?)+)\s*(?:[;$].*)?", re.IGNORECASE)


def model_lines(pdk: Pdk, point: PvtPoint, style: str) -> list[str]:
    """The corner's ``.lib`` lines: one IHP library per device family."""
    root = f"$PDK_ROOT/{pdk.variant}" if style == "klt" else str(absolute_path(pdk.path))
    return [
        f'.lib "{root}/{MODELS_DIR}/{library}" {section}'
        for library, section in lib_sections(point.corner)
    ]


def _analysis_commands(tb: Testbench) -> Iterator[str]:
    """Emit the analyses and supply any missing scalar measurement commands."""
    remaining = {
        f"m_{name}": expr for name, expr in tb.measure.items() if not expr.startswith(PYTHON_METRIC)
    }
    printed = set()
    for command in tb.analyses:
        match = _PRINT_VECTORS.fullmatch(command)
        if match:
            printed.update(match[1].lower().split())

    for command in tb.analyses:
        yield command
        assignment = _METRIC_ASSIGNMENT.match(command)
        if not assignment:
            continue
        vector = assignment[1].lower()
        if vector in remaining:
            del remaining[vector]
            if vector not in printed:
                # The next analysis can switch plots and hide this vector.
                yield f"print {vector}"

    for vector, expr in remaining.items():
        yield f"let {vector} = {expr}"
    for vector in remaining:
        yield f"print {vector}"


def compose_deck(
    tb: Testbench,
    pdk: Pdk,
    point: PvtPoint,
    *,
    style: str = "klt",
    point_params: dict[str, str | float] | None = None,
    seed: int | None = None,
    design_path=None,
    num_threads: int = 0,
    prelude: tuple[str, ...] = (),
) -> str:
    """One complete ngspice deck for ``point``.

    ``point_params`` are extra top-level ``.param`` lines for this point
    alone (a Monte-Carlo seed, a negative-control scale). ``seed`` adds the
    ``setseed`` / ``reset`` pair that makes the mismatch draws of that deck
    reproducible. ``design_path`` is the staged copy of the DUT netlist a
    ``klt``-style deck includes by name (the manifest's ``dut``, staged
    beside the deck) or the file an ``absolute``-style deck includes by
    path; it defaults to the manifest's design. On a resistor mismatch
    section every resistor's draws are re-centred (:func:`resistor_centring_lines`).
    The ``prelude`` commands run after re-centring and before the first analysis.
    """
    for key in reserved_param_collisions(tb.params):
        raise ValueError(f"{tb.name}: {_reserved_param_message(key)}")
    validate_fragment_param_ownership(tb)
    point_params = dict(point_params or {})
    for key in reserved_param_collisions(point_params):
        raise ValueError(f"{tb.name}: {_reserved_param_message(key)}")
    design = design_path if design_path is not None else dut_path(tb)
    version = pdk.version
    commands = (*prelude, *_analysis_commands(tb))
    centring = []
    if uses_resistor_mismatch(point):
        require_resistor_centring_release(version)
        if any(_DRAW_COMMAND.match(line) for command in commands for line in command.splitlines()):
            raise ValueError(f"{tb.name}: setseed and reset belong in the initial mismatch setup")
        netlists = (Path(design).read_text(), tb.captured_netlist().decode())
        centring = resistor_centring_lines(*netlists)
    lines: list[str] = [
        f"* {tb.name} @ {point.corner_id} -- GENERATED by sim/sg13g2, do not edit",
        f"* corner={point.corner.name} ({point.corner.description})",
        f"* temp={point.temp_c} C  vdd33={point.vdd} V  pdk={pdk.variant}@{version}",
        "",
        "* ---- PVT parameters -------------------------------------------------",
        f".param vdd_nom={tb.nominal_supply_v!r}",
        f".param vdd_val={point.vdd!r}",
        f".param temp_c={point.temp_c!r}",
    ]
    for key, value in {**dut_params(tb), **tb.params, **point_params}.items():
        lines.append(f".param {key}={value}")
    lines += ["", "* ---- IHP-Open-PDK models -------------------------------------------"]
    lines += model_lines(pdk, point, style)
    lines += ["", "* ---- design and testbench ------------------------------------------"]
    if style == "klt":
        lines += [f'.include "{design.name}"', f'.include "{tb.netlist.name}"']
    else:
        lines.append(f'.include "{absolute_path(design)}"')
        lines.append(f'.include "{absolute_path(tb.include_path)}"')
    lines += ["", f".temp {point.temp_c!r}"]
    for option in tb.options:
        lines.append(f".options {option}")
    lines += ["", "* ---- analysis -------------------------------------------------------", ".control", "set numdgt=10", "set noaskquit"]
    if num_threads:
        lines.append(f"set num_threads={num_threads}")
    lines += osdi_lines(style, variant=pdk.variant)
    if seed is not None:
        lines += [f"setseed {seed}", "reset"]
    lines.extend(centring)
    lines.extend(f"  {command}" for command in commands)
    lines += [".endc", ".end", ""]
    return "\n".join(lines)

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
from pathlib import Path

from harness.corners import PvtPoint
from harness.pdk import Pdk
from harness.runner import absolute_path
from harness.testbench import (
    Testbench,
    _reserved_param_message,
    load as _load,
    reserved_param_collisions,
    validate_fragment_param_ownership,
)

from sg13g2.corners import MODELS_DIR, lib_sections, osdi_lines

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
#: One re-centring control line, as :func:`resistor_centring_lines` writes it.
_CENTRING_LINE = re.compile(r"alter (n\.\S+) (nsmm_(?:rsh|w|l)) = @\1\[\2\] - 1")


def resistor_instances(*netlists: str) -> list[tuple[str, str]]:
    """``(ngspice device, instance card)`` of every PDK resistor the netlists
    instantiate, through any depth of their own subcircuits."""
    subckts: dict[str, list[str]] = {}
    top: list[str] = []
    for text in netlists:
        cards: list[str] = []
        for raw in text.splitlines():
            line = re.split(r";|\s\$\s", raw.strip())[0].strip()
            if line.startswith("+") and cards:
                cards[-1] += " " + line[1:].strip()
            elif line and not line.startswith("*"):
                cards.append(line)
        scope = top
        for card in cards:
            head = card.split()[0].lower()
            if head == ".subckt":
                scope = subckts.setdefault(card.split()[1].lower(), [])
            elif head == ".ends":
                scope = top
            elif head.startswith("x"):
                scope.append(card)

    def walk(cards: list[str], prefix: str) -> Iterator[tuple[str, str]]:
        for card in cards:
            tokens = card.split()
            end = next((i for i, token in enumerate(tokens) if "=" in token), len(tokens))
            name, cell = tokens[0].lower(), tokens[end - 1].lower()
            if cell in RESISTOR_SUBCKTS:
                yield f"n.{prefix}{name}.nr1", card
            elif cell in subckts:
                yield from walk(subckts[cell], f"{prefix}{name}.")

    return list(walk(top, ""))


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


def strip_resistor_centring(lines: list[str]) -> list[str]:
    """``lines`` without the re-centring commands, for the parameter checks
    that compare a mismatch deck with a plain one."""
    return [line for line in lines if not _CENTRING_LINE.fullmatch(line.strip())]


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
    path; it defaults to the manifest's design. On a ``*_mismatch`` section
    every resistor's draws are re-centred (:func:`resistor_centring_lines`).
    The ``prelude`` commands run after re-centring and before the first analysis.
    """
    for key in reserved_param_collisions(tb.params):
        raise ValueError(f"{tb.name}: {_reserved_param_message(key)}")
    validate_fragment_param_ownership(tb)
    point_params = dict(point_params or {})
    for key in reserved_param_collisions(point_params):
        raise ValueError(f"{tb.name}: {_reserved_param_message(key)}")
    design = design_path if design_path is not None else dut_path(tb)
    lines: list[str] = [
        f"* {tb.name} @ {point.corner_id} -- GENERATED by sim/sg13g2, do not edit",
        f"* corner={point.corner.name} ({point.corner.description})",
        f"* temp={point.temp_c} C  vdd33={point.vdd} V  pdk={pdk.variant}@{pdk.version}",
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
    if any(section.endswith("_mismatch") for section in point.corner.sections):
        netlists = (Path(design).read_text(), tb.captured_netlist().decode())
        lines.extend(resistor_centring_lines(*netlists))
    lines.extend(f"  {command}" for command in (*prelude, *_analysis_commands(tb)))
    lines += [".endc", ".end", ""]
    return "\n".join(lines)

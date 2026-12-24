"""Deck composition for SG13G2 decks carried by ``klt sim``.

GENERIC MECHANICS come from ``sim/harness``: manifest loading and fragment
discipline (``harness.testbench``), the PVT parameters ``vdd_val`` /
``vdd_nom`` / ``temp_c`` and the reserved-name checks
(``harness.runner``), measurement parsing (``parse_measurements``). This
module only replaces the model block, because three things are specific to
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

import re
from collections.abc import Iterator
from pathlib import Path

from harness.corners import PvtPoint
from harness.pdk import Pdk
from harness.runner import absolute_path
from harness.testbench import (
    Testbench,
    _reserved_param_message,
    reserved_param_collisions,
    validate_fragment_param_ownership,
)

from sg13g2.corners import MODELS_DIR, lib_sections, osdi_lines

DUT_NETLIST = "usb2_fs_tx.spice"

#: Instance parameters every bench passes to its DUT, with their defaults, so
#: a per-point override (a Monte-Carlo switch, a negative-control scale or
#: offset) reaches the subcircuit instead of being shadowed by its own
#: defaults. Selected by the experiment: ``tx-*`` benches simulate the
#: transmitter, ``rx-*`` benches the differential receiver and ``rpu-*``
#: benches the switched D+ pull-up.
DUT_PARAMS: dict[str, str | float] = {"mm_en": 1, "rser_scale": 1, "ramp_scale": 1}
RX_DUT_PARAMS: dict[str, str | float] = {"mm_en": 1, "vos_mv": 0}
RPU_DUT_PARAMS: dict[str, str | float] = {"mm_en": 1}


def dut_params(experiment: str) -> dict[str, str | float]:
    """The instance parameters of the DUT ``experiment`` simulates."""
    if experiment.startswith("rx-"):
        return RX_DUT_PARAMS
    return RPU_DUT_PARAMS if experiment.startswith("rpu-") else DUT_PARAMS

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
    dut_path=None,
    num_threads: int = 0,
) -> str:
    """One complete ngspice deck for ``point``.

    ``point_params`` are extra top-level ``.param`` lines for this point
    alone (a Monte-Carlo seed, a negative-control scale). ``seed`` adds the
    ``setseed`` / ``reset`` pair that makes the mismatch draws of that deck
    reproducible.
    """
    for key in reserved_param_collisions(tb.params):
        raise ValueError(f"{tb.name}: {_reserved_param_message(key)}")
    validate_fragment_param_ownership(tb)
    point_params = dict(point_params or {})
    for key in reserved_param_collisions(point_params):
        raise ValueError(f"{tb.name}: {_reserved_param_message(key)}")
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
    for key, value in {**dut_params(tb.experiment), **tb.params, **point_params}.items():
        lines.append(f".param {key}={value}")
    lines += ["", "* ---- IHP-Open-PDK models -------------------------------------------"]
    lines += model_lines(pdk, point, style)
    lines += ["", "* ---- design and testbench ------------------------------------------"]
    if style == "klt":
        lines += [f'.include "{Path(dut_path.name if dut_path is not None else DUT_NETLIST).name}"',
                  f'.include "{tb.netlist.name}"']
    else:
        dut = absolute_path(dut_path) if dut_path is not None else None
        if dut is not None:
            lines.append(f'.include "{dut}"')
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
    lines.extend(f"  {command}" for command in _analysis_commands(tb))
    lines += [".endc", ".end", ""]
    return "\n".join(lines)

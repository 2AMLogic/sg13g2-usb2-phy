"""SG13G2 corner families and the qualification rails every TX bench shares.

This slice owns the simulation configuration the receiver benches reuse
(issue #4): the IHP-Open-PDK corner libraries, the mandated PVT axes and the
rail pairs. It layers on ``sim/harness/corners.py`` through the documented
extension points (``FAMILIES`` plus per-corner ``sections``) and never forks
the generic grid arithmetic.

Corner sections follow ``harness.corners.FAMILIES`` = ``("moslv", "moshv",
"res")``: one IHP ``.lib`` section per family, in that order. Every MOS
section meets every resistor section: fifteen dies. The five with the
typical resistor section are the 45-point grid of ``spec/target-spec.md``
("Analog corners": five MOS sections x three temperatures x three supply
pairs); a resistor-dependent row such as ATTACH is graded on all fifteen.

Rails: the harness's one swept supply ``vdd_val`` is VDD33. Its mandated
window is the USB 3.0-3.6 V transceiver range, not the generic +/-10 %, so
``DEFAULT_SUPPLY_TOLERANCE`` is the fraction that yields exactly 3.0 / 3.3 /
3.6 V at a 3.3 V nominal. VDD (1.08 / 1.20 / 1.32 V) is derived from
``vdd_val`` by :func:`lv_rail_v`; the mandated temperatures are -40 / 25 /
125 C, not the generic 27 C.
"""

from __future__ import annotations

import os
from pathlib import Path

from harness.corners import (
    CORNERS,
    FAMILIES,
    Corner,
    DEFAULT_NOMINAL_SUPPLY_V,
)

#: IHP-Open-PDK ``libs.tech/ngspice/models/`` library carrying each family.
FAMILY_LIBS: dict[str, str] = {
    "moslv": "cornerMOSlv.lib",
    "moshv": "cornerMOShv.lib",
    "res": "cornerRES.lib",
}

MODELS_DIR = "libs.tech/ngspice/models"

#: OSDI binaries the PSP103 and r3_cmc models need, relative to the variant.
OSDI_LIBS: tuple[str, ...] = (
    "libs.tech/ngspice/osdi/psp103.osdi",
    "libs.tech/ngspice/osdi/r3_cmc.osdi",
)

_MOS: tuple[str, ...] = ("tt", "ff", "ss", "fs", "sf")
_RES: tuple[str, ...] = ("bcs", "typ", "wcs")
RES_SECTIONS: tuple[str, ...] = tuple(f"res_{res}" for res in _RES)

#: The opposing rail extremes of the qualification grid, as (VDD33, VDD) V:
#: additional to the mandated pairs, which derive VDD from VDD33.
OPPOSING_RAILS_V: tuple[tuple[float, float], ...] = ((3.0, 1.32), (3.6, 1.08))

#: The mandated (VDD33, VDD) pairs of the ratified grid, in rail order.
RAIL_PAIRS_V: tuple[tuple[float, float], ...] = (
    (3.0, 1.08), (3.3, 1.20), (3.6, 1.32),
)



def die_name(mos: str, res: str) -> str:
    """The corner name of one MOS / resistor die (``res_typ`` is the bare MOS name)."""
    return mos if res == "typ" else f"{mos}_res_{res}"


def register_corners() -> None:
    """Install the SG13G2 corners into ``harness.corners`` (idempotent).

    Every MOS section meets every resistor section: fifteen dies, the five
    classic ones (``res_typ``) and ten resistor corners. A resistor-dependent
    row such as ATTACH is graded on all fifteen.
    """
    for mos in _MOS:
        for res in _RES:
            name = die_name(mos, res)
            section = f"mos_{mos}"
            CORNERS[name] = Corner(
                name, (section, section, f"res_{res}"), f"{section} MOS / res_{res}"
            )


def dies() -> list[Corner]:
    """The fifteen MOS x resistor corners in a stable order."""
    return [CORNERS[die_name(mos, res)] for mos in _MOS for res in _RES]


def resistor_sheets(pdk) -> dict[str, dict[str, float]]:
    """Sheet resistances of the resistor sections the decks load.

    ``{section: {"rppd": ohm/sq, "rhigh": ohm/sq}}`` for ``res_bcs``,
    ``res_typ`` and ``res_wcs``, read from ``cornerRES.lib`` of the installed
    PDK so a record can state the resistor values a run actually used. The
    PDK's copies disagree on ``rhigh`` (the pinned commit and release 0.3.0
    differ by ten points of corner spread); ``rppd`` is the same in both.
    """
    path, sections = _read_sheets(pdk, RES_SECTIONS)
    return sections


def section_sheets(pdk, section: str) -> dict[str, float]:
    """``{"rppd": ohm/sq, "rhigh": ohm/sq}`` of one ``cornerRES.lib`` section,
    a ``*_mismatch`` section included."""
    return _read_sheets(pdk, (section,))[1][section]


def _read_sheets(pdk, wanted) -> tuple[Path, dict[str, dict[str, float]]]:
    path = Path(pdk.path) / MODELS_DIR / FAMILY_LIBS["res"]
    sections: dict[str, dict[str, float]] = {}
    current = None
    for raw in path.read_text().splitlines():
        fields = raw.split("*", 1)[0].split()
        if not fields:
            continue
        keyword = fields[0].lower()
        if keyword == ".lib":
            current = fields[1].lower()
            if current in wanted:
                sections[current] = {}
        elif keyword == ".endl":
            current = None
        elif keyword == ".param" and current in wanted:
            # One assignment per line: ``.param rsh_rppd = 260.0``.
            name, _, value = " ".join(fields[1:]).partition("=")
            name = name.strip().lower()
            if name in ("rsh_rppd", "rsh_rhigh"):
                sections[current][name[4:]] = float(value)
    missing = [name for name in wanted if set(sections.get(name, ())) != {"rppd", "rhigh"}]
    if missing:
        raise ValueError(f"{path}: no rsh_rppd / rsh_rhigh in section(s) {', '.join(missing)}")
    return path, sections


def mismatch_corner(corner: Corner) -> Corner:
    """The Monte-Carlo twin of ``corner``: every section gets ``_mismatch``.

    The corner-matched mismatch sections keep the corner's own process
    parameters (``mos_ss_mismatch`` is centred on ss, ``res_wcs_mismatch`` on
    286 ohm/sq), which is what the spec's "Mismatch" paragraph requires.
    """
    sections = tuple(f"{section}_mismatch" for section in corner.sections)
    name = f"{corner.name}_mm"
    if name not in CORNERS:
        CORNERS[name] = Corner(name, sections, f"mismatch twin of {corner.name}")
    return CORNERS[name]


def lib_sections(corner: Corner) -> list[tuple[str, str]]:
    """``(library file, section)`` per family for ``corner``, in deck order."""
    if len(corner.sections) != len(FAMILIES):
        raise ValueError(
            f"corner {corner.name!r}: {len(corner.sections)} section(s), "
            f"expected one per family {FAMILIES!r}"
        )
    return [
        (FAMILY_LIBS[family], section)
        for family, section in zip(FAMILIES, corner.sections)
    ]



def lv_rail_v(vdd33: float) -> float:
    """The VDD that pairs with ``vdd33``, clamped to the 1.08-1.32 V window
    of row SUP.

    The three mandated pairs are linear in VDD33 (0.4 V of VDD per volt of
    VDD33 about the 3.3 V / 1.2 V nominal), so a stress VDD33 outside
    3.0-3.6 V saturates at the VDD window edge instead of leaving it.
    """
    ratio = 1.0 + 1.1 * (vdd33 / DEFAULT_NOMINAL_SUPPLY_V - 1.0)
    return round(1.2 * min(1.1, max(0.9, ratio)), 6)


def osdi_lines(style: str = "klt", *, variant: str = "ihp-sg13g2") -> list[str]:
    """``pre_osdi`` control lines for the PSP103 / r3_cmc models.

    ``style`` is ``"klt"`` for decks submitted through ``klt sim`` (the
    runner expands ``$PDK_ROOT`` on the executing host) or ``"absolute"``
    for a raw local ``ngspice -b``, which needs ``$PDK_ROOT`` set here.
    """
    if style == "klt":
        root = "$PDK_ROOT"
    elif style == "absolute":
        root = os.environ.get("PDK_ROOT", "")
        if not root:
            raise RuntimeError("PDK_ROOT must be set for absolute-style decks")
    else:
        raise ValueError(f"unknown deck style {style!r}")
    return [f"pre_osdi {root}/{variant}/{rel}" for rel in OSDI_LIBS]



__all__ = [
    "FAMILY_LIBS",
    "MODELS_DIR",
    "OSDI_LIBS",
    "OPPOSING_RAILS_V",
    "RAIL_PAIRS_V",
    "RES_SECTIONS",
    "die_name",
    "dies",
    "lib_sections",
    "lv_rail_v",
    "mismatch_corner",
    "osdi_lines",
    "register_corners",
    "resistor_sheets",
]

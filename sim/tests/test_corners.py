"""The shared SG13G2 qualification rails: corner families and mandated axes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tempfile import TemporaryDirectory

from harness import corners
from harness.pdk import Pdk
from sg13g2.corners import (
    OPPOSING_RAILS_V,
    RAIL_PAIRS_V,
    dies,
    die_name,
    lib_sections,
    lv_rail_v,
    mismatch_corner,
    register_corners,
    resistor_sheets,
)


class CornerTests(unittest.TestCase):
    def test_mandated_grid_is_three_by_three_by_five(self):
        self.assertEqual(corners.supply_points(corners.DEFAULT_NOMINAL_SUPPLY_V, corners.DEFAULT_SUPPLY_TOLERANCE), [3.0, 3.3, 3.6])
        self.assertEqual(tuple(corners.DEFAULT_TEMPERATURES_C), (-40.0, 25.0, 125.0))
        grid = corners.build_grid(corners.resolve_corners(["mos"]), corners.DEFAULT_TEMPERATURES_C, [3.0, 3.3, 3.6])
        self.assertEqual(len(grid), 45)
        self.assertEqual(len({point.corner_id for point in grid}), 45)

    def test_every_corner_names_one_section_per_family(self):
        register_corners()
        for corner in corners.CORNERS.values():
            self.assertEqual(len(corner.sections), len(corners.FAMILIES))

    def test_mos_corners_carry_the_typical_resistor(self):
        register_corners()
        self.assertEqual(corners.CORNERS["ss"].sections, ("mos_ss", "mos_ss", "res_typ"))
        self.assertEqual(corners.CORNERS["ff_res_bcs"].sections, ("mos_ff", "mos_ff", "res_bcs"))
        self.assertEqual(
            lib_sections(corners.CORNERS["tt"]),
            [("cornerMOSlv.lib", "mos_tt"), ("cornerMOShv.lib", "mos_tt"), ("cornerRES.lib", "res_typ")],
        )

    def test_mismatch_twin_keeps_the_corner(self):
        register_corners()
        twin = mismatch_corner(corners.CORNERS["ss_res_wcs"])
        self.assertEqual(twin.sections, ("mos_ss_mismatch", "mos_ss_mismatch", "res_wcs_mismatch"))
        self.assertIs(mismatch_corner(corners.CORNERS["ss_res_wcs"]), twin)

    def test_every_mos_section_meets_every_resistor_section(self):
        register_corners()
        self.assertEqual([die.name for die in dies()][:4], ["tt_res_bcs", "tt", "tt_res_wcs", "ff_res_bcs"])
        self.assertEqual(len(dies()), 15)
        self.assertEqual(len({die.sections for die in dies()}), 15)
        self.assertEqual(die_name("ss", "typ"), "ss")
        # The "mos" set is still the five typical-resistor corners of the 45-point grid.
        self.assertEqual(corners.resolve_corners(["mos"]), [corners.CORNERS[name] for name in ("tt", "ff", "ss", "fs", "sf")])

    def test_sabotage_collapses_to_typical_with_the_same_shape(self):
        register_corners()
        sabotaged = corners.sabotage(corners.resolve_corners(["mos"]))
        self.assertEqual({corner.sections for corner in sabotaged}, {corners.CORNERS["tt"].sections})


class RailTests(unittest.TestCase):
    def test_mandated_pairs(self):
        self.assertEqual([lv_rail_v(v) for v in (3.0, 3.3, 3.6)], [1.08, 1.2, 1.32])
        self.assertEqual(RAIL_PAIRS_V, ((3.0, 1.08), (3.3, 1.2), (3.6, 1.32)))
        # Each extreme pairs a VDD33 with the VDD of the other end of the window.
        self.assertEqual(OPPOSING_RAILS_V, ((3.0, 1.32), (3.6, 1.08)))

    RES_LIB = """* cornerRES.lib, abridged
.LIB res_typ
  .param rsh_rhigh = 1360
  .param rsh_rppd  = 260.0
.include resistors_mod.lib
.ENDL res_typ

.LIB res_typ_mismatch          * ignored: not a plain corner section
  .param rsh_rhigh = 1360
  .param rsh_rppd  = 260.0
.ENDL res_typ_mismatch
.LIB res_bcs
  .param rsh_rhigh = 1020
  .param rsh_rppd  = 234.0
  .param rsh_rsil  = 6.02
.ENDL res_bcs
.LIB res_wcs
  .param rsh_rhigh = 1700
  .param rsh_rppd  = 286.0
.ENDL res_wcs
"""

    def test_resistor_sheets_come_from_the_library_the_decks_load(self):
        with TemporaryDirectory() as tmp:
            library = Path(tmp) / "ihp-sg13g2" / "libs.tech" / "ngspice" / "models" / "cornerRES.lib"
            library.parent.mkdir(parents=True)
            library.write_text(self.RES_LIB)
            pdk = Pdk(name="sg13g2", path=library.parents[3], variant="ihp-sg13g2", source="test", model_lib_rel="x")
            self.assertEqual(resistor_sheets(pdk), {
                "res_typ": {"rhigh": 1360.0, "rppd": 260.0},
                "res_bcs": {"rhigh": 1020.0, "rppd": 234.0},
                "res_wcs": {"rhigh": 1700.0, "rppd": 286.0},
            })
            # A section without the sheet resistances is an error, not a blank record line.
            library.write_text(self.RES_LIB.replace("  .param rsh_rppd  = 286.0\n", ""))
            with self.assertRaisesRegex(ValueError, "res_wcs"):
                resistor_sheets(pdk)

    def test_stress_supplies_saturate_at_the_vdd_window(self):
        self.assertEqual(lv_rail_v(2.97), 1.08)
        self.assertEqual(lv_rail_v(3.63), 1.32)


if __name__ == "__main__":
    unittest.main()

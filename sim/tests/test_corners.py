"""The shared SG13G2 qualification rails: corner families and mandated axes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness import corners
from sg13g2.corners import lib_sections, lv_rail_v, mismatch_corner, register_corners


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

    def test_sabotage_collapses_to_typical_with_the_same_shape(self):
        register_corners()
        sabotaged = corners.sabotage(corners.resolve_corners(["mos"]))
        self.assertEqual({corner.sections for corner in sabotaged}, {corners.CORNERS["tt"].sections})


class RailTests(unittest.TestCase):
    def test_mandated_pairs(self):
        self.assertEqual([lv_rail_v(v) for v in (3.0, 3.3, 3.6)], [1.08, 1.2, 1.32])

    def test_stress_supplies_saturate_at_the_vdd_window(self):
        self.assertEqual(lv_rail_v(2.97), 1.08)
        self.assertEqual(lv_rail_v(3.63), 1.32)


if __name__ == "__main__":
    unittest.main()

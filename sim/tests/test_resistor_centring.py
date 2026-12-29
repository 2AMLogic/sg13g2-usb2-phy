"""Resistor mismatch re-centring (DR-0006): which instances, which decks."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import PvtPoint, resolve_corners
from sg13g2 import resistor_probe
from sg13g2.corners import mismatch_corner, register_corners
from sg13g2.deck import (REPO_ROOT, compose_deck, dut_path, load, resistor_centring_lines,
                         resistor_instances, strip_resistor_centring)
from tests.test_deck import PDK

SIM = Path(__file__).resolve().parents[1]

NETLIST = """* a leaf with a resistor, instantiated twice through a wrapper
.subckt leaf a b mm_en=1
XR a b 0 rppd w=1u
+ l=2u mm_ok={mm_en}  ; continued card
XM a b 0 0 sg13_hv_nmos w=1u l=1u
.ends
.subckt wrap a b
Xone a b leaf
Xtwo a b leaf mm_en=0
.ends
XDUT p n wrap
XREF p 0 0 rhigh w=1u l=1u
"""


def mismatch_decks(experiment: str, *, mismatch: bool = True) -> str:
    register_corners()
    corner = resolve_corners(["tt"])[0]
    corner = mismatch_corner(corner) if mismatch else corner
    return compose_deck(load(SIM / experiment), PDK, PvtPoint(corner, 25.0, 3.3), seed=1)


class InstanceTests(unittest.TestCase):
    def test_nested_and_top_level_instances_are_found(self):
        self.assertEqual([device for device, _ in resistor_instances(NETLIST)],
                         ["n.xdut.xone.xr.nr1", "n.xdut.xtwo.xr.nr1", "n.xref.nr1"])

    def test_every_count_of_every_instance_is_shifted_by_one(self):
        lines = resistor_centring_lines(NETLIST)
        self.assertEqual(len(lines), 9)
        self.assertIn("alter n.xref.nr1 nsmm_l = @n.xref.nr1[nsmm_l] - 1", lines)
        self.assertEqual(strip_resistor_centring(["op", *lines, "alter n.xref.nr1 nsmm_l = 0"]),
                         ["op", "alter n.xref.nr1 nsmm_l = 0"])


class PinTests(unittest.TestCase):
    def test_centring_is_scoped_to_the_pinned_pdk_release(self):
        pin = json.loads((SIM / "toolchain.json").read_text())["pdk_version"]
        self.assertEqual(pin, "0.3.0", "DR-0006 'Retirement': later releases centre the resistor "
                         "draws upstream; remove or re-justify the re-centring with the pin bump")


class DesignTests(unittest.TestCase):
    """The instances each bench's deck re-centres, against the designs."""

    def devices(self, experiment: str) -> list[str]:
        tb = load(SIM / experiment)
        return sorted(d.split(".", 1)[1][:-4] for d, _ in
                      resistor_instances(dut_path(tb).read_text(), tb.captured_netlist().decode()))

    def test_instances_per_bench(self):
        drivers = [f"xdut.xdrv_{line}.{n}" for line in "mp" for n in ("xra3", "xwp", "xwv")]
        self.assertEqual(self.devices("tx-mismatch"), [*drivers, "xdut.xrbn", "xdut.xrbp", "xdut.xrs_m", "xdut.xrs_p"])
        self.assertIn("xref", self.devices("tx-param-check"))
        self.assertEqual(self.devices("rx-mismatch"), ["xdut.xr", "xdut.xrpo"])
        self.assertEqual(self.devices("rpu-attach"),
                         [f"xdut.{n}" for n in ("xr0t", "xr1", "xr2", "xr3", "xr4", "xrb")])
        self.assertEqual(self.devices("rx-se"), [])

    def test_no_design_resistor_line_is_missed(self):
        for design in (REPO_ROOT / "design").glob("*.spice"):
            text = design.read_text()
            written = [line for line in text.splitlines()
                       if line.startswith("X") and {"rsil", "rhigh", "rppd"} & set(line.split())]
            tops = [f"Xtop {design.stem}"]
            # A card in a repeated subcircuit is one device per instantiation.
            self.assertEqual({card for _, card in resistor_instances(text, *tops)}, set(written), design.name)

    def test_only_mismatch_decks_are_recentred_and_after_reset(self):
        lines = mismatch_decks("rx-mismatch").splitlines()
        shifts = [i for i, line in enumerate(lines) if line.startswith("alter n.")]
        self.assertEqual(len(shifts), 6)
        self.assertGreater(shifts[0], lines.index("reset"))
        self.assertNotIn("alter n.", mismatch_decks("rx-mismatch", mismatch=False))


class ProbeGradeTests(unittest.TestCase):
    def units(self, offset: float):
        ohms, counts = {}, {}
        ohms.update({"res_typ_plain": [100.0], "res_typ_off": [100.0 + offset], "res_typ_shipped": [101.0]})
        for seed in range(1, resistor_probe.SEEDS + 1):
            sign = 1.0 if seed % 2 else -1.0
            ohms[f"seed{seed}"] = [100.0 + seed * 1e-3]
            counts[f"seed{seed}"] = [(sign, sign, sign)]
        ohms["repeat1"], counts["repeat1"] = ohms["seed1"], counts["seed1"]
        return ohms, counts

    def test_centred_passes_and_a_shifted_population_fails(self):
        ohms, counts = self.units(0.0)
        self.assertEqual(resistor_probe.grade(ohms, counts)[0], [])
        shifted = {name: [tuple(v + 1 for v in device) for device in value] for name, value in counts.items()}
        self.assertTrue(resistor_probe.grade(ohms, shifted)[0])

    def test_a_disabled_offset_fails(self):
        self.assertTrue(resistor_probe.grade(*self.units(0.15))[0])


if __name__ == "__main__":
    unittest.main()

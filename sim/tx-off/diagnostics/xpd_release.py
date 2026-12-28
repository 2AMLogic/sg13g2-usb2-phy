"""Emit the historical XPD current probe. Pipe the deck into ngspice -b."""
import argparse
import hashlib
import os
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "corners/20261220-074211-87e9c04"
DUT_SHA = "1b38d7450af0c270a28224d711ca9565c9a60df0d4a3d505bc3575788e889d83"


def deck(corner):
    unit = {"tt": "tt_25c_3.00v", "ff": "ff_125c_3.00v"}[corner]
    original = (ARCHIVE / "usb2_fs_tx.spice").read_bytes()
    if hashlib.sha256(original).hexdigest() != DUT_SHA:
        raise ValueError("historical TX netlist differs from the probed DUT")
    dut = original.decode().replace(
        "XPD pad  gp  vdd33 wp ",
        "Vdrain pad pd_d 0\nVsource vdd33 pd_s 0\nVbulk wp pd_b 0\nXPD pd_d gp pd_s pd_b ")
    fixture = (ARCHIVE / "_batch/frozen/tb_tx_off.spice").read_text()
    source = (ARCHIVE / f"{unit}.spice").read_text()
    header, _ = source.split("  dc VFP ", 1)
    header = header.replace('.include "usb2_fs_tx.spice"', dut)
    header = header.replace('.include "tb_tx_off.spice"', fixture + """
* Separate device with independently forced D, G, S, B.
Vd d 0 3.6
Vg g 0 3.6
Vs s 0 3.0
Vb b 0 3.02
Xprobe d g s b sg13_hv_pmos w=630u l=0.45u ng=63 m=1 mm_ok={mm_en}
""")
    return header.replace("$PDK_ROOT", os.environ["PDK_ROOT"]) + """
alter VFP = 3.6
op
print v(padp) v(xdut.pad_p) v(xdut.xdrv_p.gp) v(xdut.xdrv_p.wp) i(vfp) i(v33)
print i(v.xdut.xdrv_p.vdrain) i(v.xdut.xdrv_p.vsource) i(v.xdut.xdrv_p.vbulk)
print v(d) v(g) v(s) v(b) i(vb)
alter Vb = 3.6
op
print v(d) v(g) v(s) v(b) i(vb)
quit
.endc
.end
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corner", choices=("tt", "ff"))
    print(deck(parser.parse_args().corner))

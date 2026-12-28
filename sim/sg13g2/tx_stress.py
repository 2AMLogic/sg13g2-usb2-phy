"""Summarize the TX terminal extrema from matched line-drive and TX-OFF bundles."""
import argparse
import json
import math
from pathlib import Path

from harness.runner import parse_measurements

DEVICES = ("nd", "nc", "pd", "mp", "mn", "mp2", "mn2", "mx1", "mx2", "mx2b", "wpx", "wvx", "gpp")
TERMS = ("vds", "vgs", "vgd")


def read_bundle(bundle):
    request = json.loads((bundle / "_batch/request.json").read_text())
    return {unit["id"]: parse_measurements((bundle / (unit["id"] + ".log")).read_text())
            for unit in request["decks"]}


def peak(units, prefix, device, term):
    values = [row[f"{prefix}st_{pad}_{device}_{term}_{bound}"]
              for row in units.values() for pad in "pm" for bound in ("min", "max")]
    if not all(math.isfinite(v) for v in values):
        raise ValueError(f"non-finite terminal voltage for X{device.upper()} {term}")
    return max(map(abs, values))


def table(drive, off):
    if (drive / "usb2_fs_tx.spice").read_bytes() != (off / "usb2_fs_tx.spice").read_bytes():
        raise ValueError("the two bundles use different DUTs")
    driven, released = read_bundle(drive), read_bundle(off)
    if not driven or driven.keys() != released.keys():
        raise ValueError("the two bundles must cover the same nonempty set of corners")
    rows = ["| Device | Drive transient | Released DC sweep | Rail sequencing |",
            "|---|---|---|---|"]
    for device in DEVICES:
        columns = [" / ".join(f"{peak(units, prefix, device, term):.3f}" for term in TERMS)
                   for units, prefix in ((driven, ""), (released, ""), (released, "seq_"))]
        rows.append("| " + " | ".join([f"`X{device.upper()}`", *columns]) + " |")
    return "\n".join(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("drive", type=Path)
    parser.add_argument("off", type=Path)
    args = parser.parse_args()
    print(table(args.drive, args.off))

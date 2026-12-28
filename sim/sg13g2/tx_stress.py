"""Summarize signed TX terminal extrema from line-drive and TX-OFF records."""
import argparse
import json
import math
from pathlib import Path

from harness.runner import parse_measurements

DEVICES = ("nd", "npd", "nc", "pd", "mp", "mn", "mp2", "mn2", "mx1", "mx2", "mx2b", "wpx", "wvx", "gpp", "cbp", "cbn", "dep", "den", "dpd")
TERMS = ("vds", "vgs", "vgd")


def measurements(bundles, experiment):
    rows = []
    for bundle in bundles:
        frozen = json.loads((bundle / "_batch/frozen/tb.json").read_text())
        if frozen["name"] != experiment:
            raise ValueError(f"{bundle} is not a {experiment} bundle")
        request = json.loads((bundle / "_batch/request.json").read_text())
        for unit in request["decks"]:
            log = bundle / (unit["id"] + ".log")
            rows.append(parse_measurements(log.read_text()))
    if not rows:
        raise ValueError(f"no {experiment} units")
    return rows


def peak(units, prefix, device, term):
    values = [row[f"{prefix}st_{pad}_{device}_{term}_{bound}"]
              for row in units for pad in "pm" for bound in ("min", "max")]
    if not all(math.isfinite(v) for v in values):
        raise ValueError(f"non-finite terminal voltage for X{device.upper()} {term}")
    return max(map(abs, values))


def devices_in(netlist):
    """The probed devices that the frozen DUT instantiates, in table order."""
    instances = {line.split()[0].upper() for line in netlist.splitlines() if line[:1] in ("x", "X")}
    return [device for device in DEVICES if f"X{device.upper()}" in instances]


def table(drive, off):
    netlists = {(bundle / "usb2_fs_tx.spice").read_text() for bundle in [*drive, *off]}
    if len(netlists) != 1:
        raise ValueError("expected bundles with the same frozen TX netlist")
    driven = measurements(drive, "tx-line-drive")
    released = measurements(off, "tx-off")
    rows = [f"| Device | Drive transient ({len(driven)} units) | Released DC sweep ({len(released)} units) "
            f"| Rail sequencing ({len(released)} units) |", "|---|---|---|---|"]
    for device in devices_in(netlists.pop()):
        columns = [" / ".join(f"{peak(units, prefix, device, term):.3f}" for term in TERMS)
                   for units, prefix in ((driven, ""), (released, ""), (released, "seq_"))]
        rows.append("| " + " | ".join([f"`X{device.upper()}`", *columns]) + " |")
    return "\n".join(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drive", type=Path, nargs="+", required=True)
    parser.add_argument("--off", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    print(table(args.drive, args.off))

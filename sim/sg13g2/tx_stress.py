"""Summarize signed TX terminal extrema from line-drive and TX-OFF records."""
import argparse
import json
import math
import re
from pathlib import Path

from harness.runner import parse_measurements

DEVICES = ("nd", "npd", "nc", "pd", "mp", "mn", "mp2", "mn2", "mx1", "mx2", "mx2b", "wpx", "wvx", "gpp", "cbp", "cbn", "dep", "den", "dpd")
TERMS = ("vds", "vgs", "vgd")
DC_PLOTS = {"p": {"dc1"}, "m": {"dc2"}, "det": {"dc1", "dc2"}}


def incomplete_dc_devices(measures):
    """A frozen TX-OFF manifest may have read a terminal from the active transient."""
    incomplete = set()
    for name, expr in measures.items():
        if name.startswith("st_"):
            scope, device = name.split("_")[1:3]
            plots = set(re.findall(r"(?:(\w+)\.)?\bv\(", expr))
            if plots != DC_PLOTS[scope]:
                incomplete.add(device)
    return incomplete


def measurements(bundles, experiment):
    rows = []
    incomplete = set()
    for bundle in bundles:
        frozen = json.loads((bundle / "_batch/frozen/tb.json").read_text())
        if frozen["name"] != experiment:
            raise ValueError(f"{bundle} is not a {experiment} bundle")
        if experiment == "tx-off":
            incomplete.update(incomplete_dc_devices(frozen["measure"]))
        request = json.loads((bundle / "_batch/request.json").read_text())
        for unit in request["decks"]:
            log = bundle / (unit["id"] + ".log")
            rows.append(parse_measurements(log.read_text()))
    if not rows:
        raise ValueError(f"no {experiment} units")
    return rows, incomplete


def peak(units, prefix, device, term):
    values = []
    for row in units:
        # Earlier records named the shared detector under each pad.
        scopes = ("det",) if f"{prefix}st_det_{device}_{term}_min" in row else ("p", "m")
        values.extend(row[f"{prefix}st_{scope}_{device}_{term}_{bound}"]
                      for scope in scopes for bound in ("min", "max"))
    if not all(math.isfinite(v) for v in values):
        raise ValueError(f"non-finite terminal voltage for X{device.upper()} {term}")
    return max(map(abs, values))


def devices_in(netlist):
    """The probed devices that the frozen DUT instantiates, in table order."""
    instances = {line.split()[0].upper() for line in netlist.splitlines() if line[:1] in ("x", "X")}
    return [device for device in DEVICES if f"X{device.upper()}" in instances]


def terminal_voltages(units, prefix, device):
    return " / ".join(f"{peak(units, prefix, device, term):.3f}" for term in TERMS)


def table(drive, off):
    netlists = {(bundle / "usb2_fs_tx.spice").read_text() for bundle in [*drive, *off]}
    if len(netlists) != 1:
        raise ValueError("expected bundles with the same frozen TX netlist")
    driven, _ = measurements(drive, "tx-line-drive")
    released, incomplete_dc = measurements(off, "tx-off")
    rows = [f"| Device | Drive transient ({len(driven)} units) | Released DC sweep ({len(released)} units) "
            f"| Rail sequencing ({len(released)} units) |", "|---|---|---|---|"]
    for device in devices_in(netlists.pop()):
        drive_cell = terminal_voltages(driven, "", device)
        dc_cell = "incomplete" if device in incomplete_dc else terminal_voltages(released, "", device)
        seq_cell = terminal_voltages(released, "seq_", device)
        rows.append(f"| `X{device.upper()}` | {drive_cell} | {dc_cell} | {seq_cell} |")
    return "\n".join(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drive", type=Path, nargs="+", required=True)
    parser.add_argument("--off", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    print(table(args.drive, args.off))

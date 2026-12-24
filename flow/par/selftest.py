#!/usr/bin/env python3
"""Negative controls for the flow/par record.

    python3 flow/par/selftest.py [--klt "<klt command>"] [--pdk-root DIR] [--build DIR]

Two controls, each a defect injected into a copy of the record's own inputs:

  tight-clock   klt sta on the committed routed DEF and SPEF at a 2.0 ns period.
                The STA gate must fail on that report for negative setup slack.
  no-power      klt place-and-route on the committed netlist with the power
                block removed, then extract, lvs and erc on that GDS. Gate 1
                (power.pdn), gate 2 (power_connectivity.status) and gate 3
                (one island per supply) must each fail on it.

A control passes only when the gate it targets fails for the injected
defect's own reason; a gate that fails for another reason, or that passes,
fails the self-test. Each gate is also run on the committed record, where it
must pass, so a gate that rejects everything is caught too. The outcome is
written to flow/par/reports/selftest.json.
"""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys

import check_record

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = check_record.TOP
PIN = json.load(open(check_record.PIN_FILE, encoding="utf-8"))["klt_last_verified_commit"]


def run(klt, args, stdout_path, cwd, env, accepted=(0,)):
    """Run `klt <args>` with stdout written to stdout_path; return its exit code."""
    os.makedirs(os.path.dirname(os.path.abspath(stdout_path)), exist_ok=True)
    with open(stdout_path, "w", encoding="utf-8") as out:
        proc = subprocess.run(shlex.split(klt) + args, cwd=cwd, env=env, stdout=out,
                              stderr=subprocess.PIPE, text=True)
    if proc.returncode not in accepted:
        raise check_record.ReportError(
            f"`klt {' '.join(args)}` exited {proc.returncode}: {proc.stderr.strip()[-400:]}")
    return proc.returncode


def _verdict(name, failures, tokens):
    """The gate failed, and at least one of its failures names each token."""
    missing = [token for token in tokens if not any(token in failure for failure in failures)]
    return {"control": name, "status": "fail" if missing or not failures else "pass",
            "gate_failures": failures,
            **({"reason": f"no failure names {missing}"} if missing or not failures else {})}


def control_tight_clock(klt, env, build):
    """An over-tight clock must fail the STA gate at every corner."""
    tight = os.path.join(build, "tight", "sta-tight.json")
    run(klt, ["sta", "--format", "json", "request-sta-tight.json"], tight, HERE, env)
    request = check_record.load_json(os.path.join(HERE, "request-sta-tight.json"))
    request["_pin"] = PIN
    document = check_record.load_json(tight)
    _, failures = check_record.gate_sta(document, request, "tight-clock")
    corners = {}
    for corner in document.get("corners") or []:
        slack = corner.get("worst_slack_ns")
        negative = isinstance(slack, (int, float)) and slack < 0 \
            and corner.get("setup_violation_count") > 0
        corners[corner.get("corner")] = {
            "worst_slack_ns": slack, "setup_violation_count": corner.get("setup_violation_count"),
            "negative_setup_slack": negative}
    for name, corner in corners.items():
        if not corner["negative_setup_slack"]:
            failures.append(f"tight-clock {name}: setup slack is {corner['worst_slack_ns']} "
                            f"with {corner['setup_violation_count']} violating endpoints")
    result = _verdict("tight-clock", failures, ("setup slack",))
    result.update({"period_ns": request["constraints"]["clock_period_ns"], "corners": corners})
    return result


def control_no_power(klt, env, build):
    """Removing the power straps must fail each of the three power-grid gates."""
    root = os.path.join(build, "no-power")
    # P&R refuses a populated outputs.dir, so the control starts from nothing.
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root, exist_ok=True)
    request = check_record.load_json(os.path.join(HERE, "request-par-nopower.json"))
    # Every input of the control lives under its own root: OpenROAD runs
    # behind the wrapper klt installs, whose mounts cover the request's
    # directory only.
    shutil.copyfile(os.path.join(HERE, "netlist", f"{TOP}.v"), os.path.join(root, f"{TOP}.v"))
    request["netlist"] = f"{TOP}.v"
    request["outputs"] = {"dir": "out"}
    request_path = os.path.join(root, "request-par.json")
    with open(request_path, "w", encoding="utf-8") as out:
        json.dump(request, out, indent=2)
    par_path = os.path.join(root, "par.json")
    run(klt, ["place-and-route", "request-par.json", "--format", "json"], par_path, root, env)
    par = check_record.load_json(par_path)
    route = os.path.join(root, "out")
    gds = os.path.join(route, f"{TOP}.gds")
    gate_netlist = os.path.join(route, f"{TOP}.gate.spice")
    run(klt, ["extract", gds, "--deck", "sg13g2", "--abstract-cells", "sg13g2_*",
              "--def-net-names", "-o", gate_netlist, "--format", "json"],
        os.path.join(root, "extract.json"), root, env)
    lvs_request = check_record.load_json(os.path.join(HERE, "request-lvs.json"))
    lvs_request["layout"]["netlist"] = gate_netlist
    lvs_request["reference"]["netlist"] = os.path.join(route, f"{TOP}.v")
    with open(os.path.join(root, "request-lvs.json"), "w", encoding="utf-8") as out:
        json.dump(lvs_request, out, indent=2)
    lvs_path = os.path.join(root, "lvs.json")
    run(klt, ["lvs", "request-lvs.json", "--format", "json"], lvs_path, root, env, accepted=(0, 3))
    erc_path = os.path.join(root, "erc.json")
    run(klt, ["erc", gds, os.path.join(HERE, "erc-spec.json"), "--top", TOP,
              "--findings-only", "-o", erc_path, "--format", "json"],
        os.path.join(root, "erc.stdout"), root, env, accepted=(0, 3, 4))
    spec = check_record.load_json(os.path.join(HERE, "erc-spec.json"))
    reads = {}
    reads["gate_1"], gate_1 = check_record.gate_power_pdn(par)
    reads["gate_2"], gate_2 = check_record.gate_lvs(check_record.load_json(lvs_path), PIN)
    reads["gate_3"], gate_3 = check_record.gate_erc(check_record.load_json(erc_path), spec, PIN)
    verdicts = [_verdict("gate 1", gate_1, ("power.pdn is not true", "no filler cells")),
                _verdict("gate 2", gate_2, ("power_connectivity.status is",)),
                _verdict("gate 3", gate_3, ("electrical islands",))]
    ok = all(entry["status"] == "pass" for entry in verdicts)
    return {"control": "no-power", "status": "pass" if ok else "fail",
            "route_status": par.get("status"), "stage_reached": par.get("stage_reached"),
            "route_drc_violation_count": par.get("route_drc_violation_count"),
            "gates": verdicts,
            "reads": {"power": {key: reads["gate_1"].get(key) for key in ("pdn", "placed")},
                      "lvs_status": reads["gate_2"].get("status"),
                      "power_connectivity": reads["gate_2"].get("power_connectivity_status"),
                      "erc_status": reads["gate_3"].get("erc_status"),
                      "erc_islands": reads["gate_3"].get("islands"),
                      "erc_findings": reads["gate_3"].get("findings_by_check")}}


def control_record():
    """Every gate must pass on the committed record."""
    _, failures = check_record.run_all(os.path.join(HERE, "reports"))
    return {"control": "committed record", "status": "fail" if failures else "pass",
            "gate_failures": failures,
            **({"reason": "a gate fails on the committed record"} if failures else {})}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--klt", default=os.environ.get("KLT", "klt"))
    parser.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", ""))
    parser.add_argument("--build", default=os.path.abspath(os.path.join(HERE, "..", "build", "par")))
    options = parser.parse_args(argv)
    env = dict(os.environ)
    if options.pdk_root:
        env["PDK_ROOT"] = options.pdk_root
    results = []
    try:
        results.append(control_record())
        results.append(control_tight_clock(options.klt, env, os.path.abspath(options.build)))
        results.append(control_no_power(options.klt, env, os.path.abspath(options.build)))
    except check_record.ReportError as exc:
        results.append({"control": "selftest", "status": "fail", "reason": str(exc)})
    for entry in results:
        print(f"{entry['control']:18s} {entry['status']}  {entry.get('reason', '')}")
        for verdict in entry.get("gates") or []:
            print(f"    {verdict['control']}: {verdict['status']}  {verdict.get('reason', '')}")
            for failure in verdict["gate_failures"]:
                print(f"        {failure}")
        for failure in entry.get("gate_failures") or []:
            print(f"    {failure}")
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    with open(os.path.join(HERE, "reports", "selftest.json"), "w", encoding="utf-8") as out:
        json.dump({"klt": options.klt, "results": results}, out, indent=1, sort_keys=True)
        out.write("\n")
    return 0 if all(entry["status"] == "pass" for entry in results) else 1


if __name__ == "__main__":
    sys.exit(main())

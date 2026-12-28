#!/usr/bin/env python3
"""Read the place-and-route, STA, LVS and ERC reports under flow/par/reports
and judge every gate of the record in flow/README.md.

    python3 flow/par/check_record.py [--reports flow/par/reports] [--summary FILE]

Exit 0 when every gate holds, 1 when any gate fails (each failure is printed),
2 when a report is missing or malformed. The same gate functions judge the
negative controls in selftest.py, so a control passes only when the gate it
targets fails on the control's own report.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
TOP = "sg13g2_usb_utmi_phy"
CORNERS = ["slow_1p08V_125C", "typ_1p20V_25C", "fast_1p32V_m40C"]
CLOCK_PORT = "clk_48m"
SUPPLIES = ("VDD", "VSS")
# spec/target-spec.md, "Digital timing": 1 / 48.12 MHz - 0.25 ns, and the
# minimum edge separation 0.45 x that period.
SPEC_PERIOD_NS = 1000.0 / 48.12 - 0.25
DUTY_MIN = 0.45
PIN_FILE = os.path.join(REPO, "layout", "toolchain.json")
# Registers of the synchronizers flow/README.md audits, by the net they drive.
AUDIT_NETS = (
    "rst_sync[0]", "rst_n_48m",                 # reset synchronizer
    "attach_sync[0]", "rpu_en",                 # attach_req synchronizer
    "se_meta[0]", "se_sync[0]",                 # rx_dm single-ended synchronizer
    "\\u_bit_sync.dm_r1", "dm_sync", "\\u_bit_sync.dm_r2_d",   # rx_dm rising-edge synchronizer
    "\\u_bit_sync.dm_f1", "\\u_bit_sync.dm_f2",                 # rx_dm falling-edge sampler
) + tuple(f"\\u_bit_sync.edge_idx [{i}]" for i in range(5))      # capture-index counter


class ReportError(Exception):
    """A report is missing, unreadable or not the envelope the gate reads."""


def floor5(value):
    return math.floor(value * 1e5) / 1e5


def bounding_period_ns(period_ns):
    """The 50 %-duty period whose half cycle is the minimum edge separation."""
    return floor5(2 * DUTY_MIN * period_ns)


def load_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        raise ReportError(f"{path}: cannot read ({exc})") from exc
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ReportError(f"{path}: not JSON ({exc}); did the run that writes it fail?") from exc


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --- netlists -----------------------------------------------------------------

INSTANCE = re.compile(r"sg13g2_(\w+)\s+(\S+)\s*\((.*?)\);", re.S)
CONNECTION = re.compile(r"\.(\w+)\(\s*(.*?)\s*\)")
OUTPUT_PINS = ("Q", "Y", "X", "L_HI", "L_LO")


def parse_netlist(text):
    """instance -> (cell type, {pin: net}) of a flat gate-level netlist."""
    return {name: (kind, {pin: net.strip() for pin, net in CONNECTION.findall(body)})
            for kind, name, body in INSTANCE.findall(text)}


def read_text(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError as exc:
        raise ReportError(f"{path}: cannot read ({exc})") from exc


def driver_index(instances):
    """net -> instance that drives it."""
    drivers = {}
    for name, (kind, pins) in instances.items():
        for pin, net in pins.items():
            if pin in OUTPUT_PINS:
                drivers[net] = name
    return drivers


def audit_registers(instances):
    """The registers that drive AUDIT_NETS, by instance name."""
    driven = {pins.get("Q"): name for name, (kind, pins) in instances.items() if "CLK" in pins}
    missing = [net for net in AUDIT_NETS if net not in driven]
    if missing:
        raise ReportError(f"the netlist drives no register output named {missing}")
    return sorted(driven[net] for net in AUDIT_NETS)


def clock_edges(instances, clock_port=CLOCK_PORT):
    """register instance -> 'rise' or 'fall', from the clock's own netlist path.

    A register is falling-edge when an odd number of inverters sit between
    the clock port and its CLK pin; the positive-edge cell behind a clock
    inverter is how a negedge register maps in sg13g2_stdcell.
    """
    drivers = driver_index(instances)
    edges = {}
    for name, (kind, pins) in instances.items():
        if "CLK" not in pins:
            continue
        net, inversions, seen = pins["CLK"], 0, set()
        while net != clock_port:
            driver = drivers.get(net)
            if driver is None or driver in seen:
                inversions = None
                break
            seen.add(driver)
            cell, driver_pins = instances[driver]
            if "inv" in cell:
                inversions += 1
            feeds = sorted(driver_pins[pin] for pin in driver_pins if pin not in OUTPUT_PINS)
            if len(feeds) != 1:
                inversions = None
                break
            net = feeds[0]
        edges[name] = None if inversions is None else ("fall" if inversions % 2 else "rise")
    return edges


# --- gates --------------------------------------------------------------------

def gate_requests(requests, synthesized, expected_period=SPEC_PERIOD_NS):
    """The requests state what the record claims they state."""
    reads, failures = {}, []
    falling = sorted(name for name, edge in clock_edges(synthesized).items() if edge == "fall")
    reads["falling_edge_registers"] = falling
    if len(falling) != 4:
        failures.append(f"expected 4 falling-edge registers in {TOP}'s netlist, found {falling}")
    wanted = sorted(set(falling) | set(audit_registers(synthesized)))
    reads["audited_registers"] = wanted
    for name in ("request-sta.json", "request-sta-halfcycle.json", "request-sta-unc025.json",
                 "request-sta-tight.json"):
        listed = sorted(requests[name]["constraints"]["report_instances"])
        if listed != wanted:
            failures.append(f"{name}: report_instances {listed} are not the netlist's falling-edge "
                            f"and audited registers {wanted}")
    period = requests["request-sta.json"]["constraints"]["clock_period_ns"]
    bounding = requests["request-sta-halfcycle.json"]["constraints"]["clock_period_ns"]
    reads["signoff_period_ns"], reads["bounding_period_ns"] = period, bounding
    reads["min_edge_separation_ns"] = DUTY_MIN * period
    if period > SPEC_PERIOD_NS or period < SPEC_PERIOD_NS - 1e-4:
        failures.append(f"request-sta.json period {period} is not the spec period "
                        f"{SPEC_PERIOD_NS:.5f} ns rounded down")
    if requests["request-par.json"]["constraints"]["clock_period_ns"] != period:
        failures.append("request-par.json and request-sta.json declare different periods")
    if bounding != bounding_period_ns(period):
        failures.append(f"request-sta-halfcycle.json period {bounding} is not 2 x {DUTY_MIN} x "
                        f"{period} = {bounding_period_ns(period)}")
    if requests["request-par.json"]["netlist"] != f"netlist/{TOP}.v":
        failures.append("request-par.json does not read the committed netlist")
    signoff = requests["request-sta.json"]["constraints"]
    for key in ("input_delay_ns", "output_delay_ns"):
        if requests["request-par.json"]["constraints"].get(key) != signoff.get(key):
            failures.append(f"request-par.json and request-sta.json state different {key}")
        reads[key] = signoff.get(key)
        reads.setdefault("io_delay_basis", "assumption: no I/O timing budget is specified")
    for name in ("request-sta-halfcycle.json", "request-sta-tight.json"):
        other = requests[name]["constraints"]
        for key in ("input_delay_ns", "output_delay_ns", "propagated_clock", "report_instances",
                    "clock_uncertainty_ns"):
            if other.get(key) != signoff.get(key):
                failures.append(f"{name}: {key} differs from request-sta.json")
    if requests["request-sta-unc025.json"]["constraints"]["clock_period_ns"] != period:
        failures.append("request-sta-unc025.json is not at the signoff period")
    if not bounding > requests["request-sta-tight.json"]["constraints"]["clock_period_ns"] > 0:
        failures.append("request-sta-tight.json is not an over-tight clock")
    return reads, failures


def gate_route(par, netlist_path, pin):
    reads, failures = {}, []
    for key, expected in (("status", "ok"), ("stage_reached", "route"),
                          ("route_drc_violation_count", 0), ("antenna_violation_count", 0),
                          ("timing_status", "constrained")):
        reads[key] = par.get(key)
        if par.get(key) != expected:
            failures.append(f"place-and-route {key} is {par.get(key)!r}, expected {expected!r}")
    for key in ("def_path", "gds_path", "verilog_path"):
        if not par.get(key) or not par[key].get("path"):
            failures.append(f"place-and-route wrote no {key}")
    completeness = ((par.get("congestion") or {}).get("completeness")) or {}
    reads["completeness"] = {key: completeness.get(key) for key in
                             ("signal_net_count", "unrouted_net_count",
                              "partially_routed_net_count", "abutted_net_count")}
    for key in ("unrouted_net_count", "partially_routed_net_count"):
        if completeness.get(key) != 0:
            failures.append(f"place-and-route congestion.completeness.{key} is "
                            f"{completeness.get(key)!r}, expected 0")
    if par.get("unrouted_def_path") is not None:
        failures.append("place-and-route wrote an unrouted DEF")
    recorded = (par.get("provenance") or {}).get("input", {}).get("content_hash", "")
    digest = "sha256:" + sha256(netlist_path)
    reads["netlist_sha256"] = digest
    if recorded != digest:
        failures.append(f"routed netlist hash {recorded} is not the committed netlist's {digest}")
    for key in ("utilization_pct", "die_area_um2", "core_area_um2", "wirelength_um",
                "clock_skew_ns", "fmax_mhz", "estimated_power_mw"):
        reads[key] = par.get(key)
    reads["corners"] = {c["name"]: {k: c.get(k) for k in
                                    ("setup_slack_ns", "hold_slack_ns", "timing_status")}
                        for c in par.get("corners") or []}
    if sorted(reads["corners"]) != sorted(CORNERS):
        failures.append(f"in-flow corner sweep covered {sorted(reads['corners'])}")
    failures += gate_pin("place-and-route", par, pin)
    return reads, failures


def gate_power_pdn(par):
    """Gate 1: a PDN was built, with no tapcell master for this library."""
    reads, failures = {}, []
    power = par.get("power")
    if not isinstance(power, dict):
        return {"power": par.get("power")}, ["gate 1: the response carries no power block"]
    reads["pdn"] = power.get("pdn")
    if power.get("pdn") is not True:
        failures.append("gate 1: power.pdn is not true: no power grid was built")
    reads["preset"] = power.get("preset")
    if power.get("preset") != "sg13g2":
        failures.append(f"gate 1: power.preset is {power.get('preset')!r}, expected 'sg13g2'")
    reads["tapless"] = power.get("tapless")
    reads["tapcell_master"] = power.get("tapcell_master")
    reads["endcap_master"] = power.get("endcap_master")
    if power.get("tapless") is not True or power.get("tapcell_master") is not None:
        failures.append("gate 1: sg13g2_stdcell has no tap cells; expected tapless true and "
                        f"tapcell_master null, got {power.get('tapless')} / "
                        f"{power.get('tapcell_master')!r}")
    placed = power.get("placed") or {}
    nets = {net["name"]: net for net in placed.get("special_nets") or []}
    reads["placed"] = {k: placed.get(k) for k in
                       ("status", "components", "tapcells", "endcaps", "fillers")}
    reads["special_nets"] = {name: {k: nets[name].get(k) for k in
                                    ("followpin_segments", "stripe_segments", "vias")}
                             for name in SUPPLIES if name in nets}
    if placed.get("status") != "complete" or placed.get("missing"):
        failures.append(f"gate 1: power.placed is {placed.get('status')} with missing "
                        f"{placed.get('missing')}")
    for name in SUPPLIES:
        net = nets.get(name)
        if not net:
            failures.append(f"gate 1: the routed DEF has no {name} SPECIALNET")
            continue
        if not net.get("followpin_segments") or not net.get("stripe_segments") or not net.get("vias"):
            failures.append(f"gate 1: {name} carries {net.get('followpin_segments')} followpin, "
                            f"{net.get('stripe_segments')} stripe segments and {net.get('vias')} vias")
    if not placed.get("fillers"):
        failures.append("gate 1: no filler cells were placed; the rows do not abut")
    return reads, failures


def gate_lvs(lvs, pin):
    """Gate 2: signal and power connectivity both match a gate-level reference."""
    reads, failures = {}, []
    if "status" not in lvs:
        return reads, [f"gate 2: no LVS verdict ({json.dumps(lvs.get('error'))[:200]})"]
    reads["status"] = lvs["status"]
    if lvs["status"] != "match":
        failures.append(f"gate 2: klt lvs status is {lvs['status']}")
    power = lvs.get("power_connectivity") or {}
    reads["power_connectivity_status"] = power.get("status")
    if power.get("status") != "match":
        failures.append(f"gate 2: power_connectivity.status is {power.get('status')!r}")
    form = (lvs.get("reference_conversion") or {}).get("form")
    reads["reference_form"] = form
    if form != "gate-level-verilog":
        failures.append(f"gate 2: reference form is {form!r}, not gate-level-verilog; the power "
                        "half of the compare only runs for that form")
    reads["power_pins"] = power.get("power_pins")
    reads["instances"] = power.get("instance_count")
    if not set(SUPPLIES) <= set(power.get("power_pins") or []):
        failures.append(f"gate 2: power pins checked are {power.get('power_pins')}")
    reads["finding_count"] = power.get("finding_count")
    if power.get("finding_count"):
        failures.append(f"gate 2: {power.get('finding_count')} power-connectivity findings")
    reads["error_count"] = lvs.get("error_count")
    if lvs.get("error_count"):
        failures.append(f"gate 2: {lvs.get('error_count')} error-severity mismatches")
    reads["counts"] = lvs.get("counts")
    failures += gate_pin("lvs", lvs, pin)
    return reads, failures


def gate_erc(erc, spec, pin):
    """Gate 3: one island per supply and zero missing tie."""
    reads, failures = {}, []
    if "erc_status" not in erc:
        return reads, [f"gate 3: no ERC verdict ({json.dumps(erc.get('error'))[:200]})"]
    reads["erc_status"] = erc["erc_status"]
    if erc["erc_status"] != "clean":
        failures.append(f"gate 3: erc_status is {erc['erc_status']}")
    nets = {net["name"]: net for net in erc.get("nets") or []}
    reads["islands"] = {name: (nets.get(name) or {}).get("matched_islands") for name in SUPPLIES}
    for name in SUPPLIES:
        if (nets.get(name) or {}).get("matched_islands") != 1:
            failures.append(f"gate 3: {name} resolves to "
                            f"{(nets.get(name) or {}).get('matched_islands')} electrical islands")
    declared = sorted(net["name"] for net in spec["nets"] if net.get("kind") == "supply")
    if declared != sorted(SUPPLIES):
        failures.append(f"gate 3: erc-spec.json declares supplies {declared}")
    findings = erc.get("erc_findings") or []
    by_check = {}
    for finding in findings:
        rule = finding.get("rule")
        by_check[rule] = by_check.get(rule, 0) + 1
    reads["findings_by_check"] = by_check
    if by_check.get("erc.unconnected_net"):
        failures.append(f"gate 3: {by_check['erc.unconnected_net']} erc.unconnected_net findings")
    coverage = erc.get("erc_coverage") or {}
    checked = " ".join(coverage.get("checked") or [])
    skipped = " ".join(coverage.get("skipped") or [])
    ties = [tie["name"] for tie in spec.get("ties") or []]
    reads["missing_tie"] = by_check.get("erc.missing_tie", 0)
    reads["missing_tie_checked"] = [tie for tie in ties if f'erc.missing_tie:["{tie}"]' in checked]
    if by_check.get("erc.missing_tie"):
        failures.append(f"gate 3: {by_check['erc.missing_tie']} erc.missing_tie findings")
    if coverage.get("missing_tie_checked") is not True or len(reads["missing_tie_checked"]) != len(ties):
        failures.append(f"gate 3: erc.missing_tie was not computed for every declared tie "
                        f"({reads['missing_tie_checked']} of {ties}); zero findings proves nothing")
    for token in ("degenerate", "empty_well_region"):
        if token in skipped:
            failures.append(f"gate 3: a tie check was skipped: {skipped[:200]}")
    failures += gate_pin("erc", erc, pin)
    return reads, failures


def gate_pin(name, report, pin):
    commit = ((report.get("provenance") or {}).get("klt_git_commit"))
    if commit != pin:
        return [f"{name}: ran on klt {commit}, not the pinned {pin}"]
    return []


def _corner_sta(corner, period_ns, label):
    reads, failures = {}, []
    name = corner.get("corner")
    if corner.get("timing_status") != "constrained":
        failures.append(f"{label} {name}: timing_status is {corner.get('timing_status')!r}")
    completeness = corner.get("constraint_completeness") or {}
    reads["constraint_completeness"] = completeness.get("status")
    reads["unconstrained_endpoints"] = (completeness.get("unconstrained_endpoints") or {}).get("count")
    reads["unclocked_registers"] = (completeness.get("unclocked_registers") or {}).get("count")
    if completeness.get("status") != "complete":
        failures.append(f"{label} {name}: constraint_completeness is {completeness.get('status')} "
                        f"({reads['unconstrained_endpoints']} unconstrained endpoints, "
                        f"{reads['unclocked_registers']} unclocked registers)")
    annotation = corner.get("spef_annotation") or {}
    reads["design_nets_annotated"] = annotation.get("design_nets_annotated")
    reads["design_nets_total"] = annotation.get("design_nets_total")
    reads["nets_annotated"] = annotation.get("nets_annotated")
    reads["nets_total"] = annotation.get("nets_total")
    if annotation.get("annotation_complete") is not True:
        failures.append(f"{label} {name}: SPEF annotation incomplete: "
                        f"{annotation.get('design_nets_annotated')} of "
                        f"{annotation.get('design_nets_total')} design nets")
    for key in ("worst_slack_ns", "total_negative_slack_ns", "worst_hold_slack_ns",
                "total_negative_hold_slack_ns", "setup_violation_count", "hold_violation_count",
                "clock_skew_ns", "fmax_mhz"):
        reads[key] = corner.get(key)
    if not isinstance(reads["worst_slack_ns"], (int, float)) or reads["worst_slack_ns"] < 0 \
            or reads["total_negative_slack_ns"] != 0 or reads["setup_violation_count"] != 0:
        failures.append(f"{label} {name}: setup slack {reads['worst_slack_ns']} ns, TNS "
                        f"{reads['total_negative_slack_ns']}, {reads['setup_violation_count']} "
                        f"violating endpoints at {period_ns} ns")
    if not isinstance(reads["worst_hold_slack_ns"], (int, float)) or reads["worst_hold_slack_ns"] < 0 \
            or reads["total_negative_hold_slack_ns"] != 0 or reads["hold_violation_count"] != 0:
        failures.append(f"{label} {name}: hold slack {reads['worst_hold_slack_ns']} ns, TNS "
                        f"{reads['total_negative_hold_slack_ns']}, {reads['hold_violation_count']} "
                        f"violating endpoints at {period_ns} ns")
    for side in ("worst_setup_path", "worst_hold_path"):
        path = corner.get(side) or {}
        reads[side] = {k: path.get(k) for k in
                       ("check_type", "startpoint", "endpoint", "slack_ns")}
    electrical = corner.get("electrical_checks") or {}
    reads["min_pulse_width"] = {k: (electrical.get("min_pulse_width") or {}).get(k)
                                for k in ("coverage", "limit_source", "violation_count")}
    return reads, failures


def gate_sta(sta, request, label):
    """Signoff STA: three corners, propagated clocks, complete annotation."""
    reads, failures = {}, []
    if "corners" not in sta:
        return reads, [f"{label}: no STA corners ({json.dumps(sta.get('error'))[:200]})"]
    constraints = request["constraints"]
    reads["clock_mode"] = sta.get("clock_mode")
    if sta.get("clock_mode") != "propagated":
        failures.append(f"{label}: clock_mode is {sta.get('clock_mode')!r}, not propagated")
    uncertainty = sta.get("clock_uncertainty") or {}
    reads["clock_uncertainty"] = uncertainty
    wanted = constraints["clock_uncertainty_ns"]
    if uncertainty.get("applied") is not True or any(
            uncertainty.get(k) != wanted[k] for k in wanted):
        failures.append(f"{label}: clock uncertainty applied is {uncertainty}, requested {wanted}")
    targets = (sta.get("clock_targets") or {}).get("clocks") or []
    reads["clocks"] = targets
    if [c.get("port") for c in targets] != [CLOCK_PORT] or \
            not targets or targets[0].get("period_ns") != constraints["clock_period_ns"]:
        failures.append(f"{label}: clocks applied are {targets}")
    for key in ("input_delay_ns", "output_delay_ns"):
        reads[key] = constraints.get(key)
        if not isinstance(constraints.get(key), (int, float)):
            failures.append(f"{label}: {key} is not stated in {request.get('_file', 'the request')}")
    reads["corners"] = {}
    for corner in sta["corners"]:
        name = corner.get("corner")
        corner_reads, corner_failures = _corner_sta(corner, constraints["clock_period_ns"], label)
        reads["corners"][name] = corner_reads
        failures += corner_failures
        propagation = corner.get("clock_propagation") or {}
        reads["corners"][name]["max_network_latency_ns"] = propagation.get("max_network_latency_ns")
        reads["corners"][name]["clock_sinks"] = propagation.get("clock_sinks")
    if sorted(reads["corners"]) != sorted(CORNERS):
        failures.append(f"{label}: corners analyzed are {sorted(reads['corners'])}")
    failures += gate_pin("sta", sta, request.get("_pin"))
    return reads, failures


def gate_pulse_width(sta, label):
    """Routed minimum high and low pulse widths at the 45 % / 55 % extremes.

    klt sta has no waveform field, so the bounding run's 50 %-duty clock of
    2 x 0.45 x P has the same 9.239 ns source pulses as the signoff period at
    45 % (high) and 55 % (low) duty; the tree's rise/fall latency difference
    does not depend on the period, so its sinks see the same pulse widths.
    """
    reads, failures = {}, []
    for corner in sta.get("corners") or []:
        pulse = (corner.get("electrical_checks") or {}).get("min_pulse_width") or {}
        reads[corner.get("corner")] = {k: pulse.get(k) for k in
                                       ("coverage", "limit_source", "violation_count",
                                        "worst_slack_ns", "worst_pin")}
        if pulse.get("coverage") != "checked" or pulse.get("limit_source") != "liberty":
            failures.append(f"{label} {corner.get('corner')}: min pulse width is "
                            f"{pulse.get('coverage')} against {pulse.get('limit_source')}")
        if pulse.get("violation_count") != 0:
            failures.append(f"{label} {corner.get('corner')}: {pulse.get('violation_count')} "
                            f"min pulse width violations, worst {pulse.get('worst_slack_ns')} ns "
                            f"at {pulse.get('worst_pin')}")
    return reads, failures


def read_sensitivity(sta, pin):
    """The signoff analysis at a 0.25 ns setup uncertainty: read, never gated."""
    reads, failures = {}, list(gate_pin("sta-unc025", sta, pin))
    for corner in sta.get("corners") or []:
        reads[corner.get("corner")] = {key: corner.get(key) for key in
                                       ("worst_slack_ns", "worst_hold_slack_ns",
                                        "setup_violation_count", "hold_violation_count")}
    return reads, failures


def synchronizer_table(sta, edges, ports):
    """Every reported path into and out of each audited register, by corner."""
    table = {}
    for corner in sta.get("corners") or []:
        rows = {}
        for register, paths in (corner.get("instance_paths") or {}).items():
            rows[register] = {"edge": edges.get(register)}
            for direction in ("into", "out_of"):
                for check in ("setup", "hold"):
                    path = (paths.get(direction) or {}).get(check) or {}
                    launch = _edge(path.get("startpoint"), edges, ports)
                    capture = _edge(path.get("endpoint"), edges, ports)
                    rows[register][f"{direction}_{check}"] = {
                        "path": f"{path.get('startpoint')} -> {path.get('endpoint')}",
                        "check_type": path.get("check_type"), "edges": f"{launch}_to_{capture}",
                        "slack_ns": path.get("slack_ns")}
        table[corner.get("corner")] = rows
    return table


def _edge(pin, edges, ports):
    instance = pin.split("/")[0]
    if instance in edges:
        return edges[instance]
    if instance in ports:
        return "rise"
    return None


def half_cycle_paths(sta, edges, ports):
    """Worst rising-to-falling and falling-to-rising path per corner and check.

    A port launches or captures against the rising edge, the reference of the
    I/O delays. A register's edge is its clock pin's, traced through the
    clock tree. Only the worst path into and out of each falling-edge
    register is reported, so a same-edge worst path means the half-cycle
    paths it hides all have more slack than a full period allows them.
    """
    result = {}
    for corner in sta.get("corners") or []:
        found = {"setup": {"rise_to_fall": [], "fall_to_rise": []},
                 "hold": {"rise_to_fall": [], "fall_to_rise": []}}
        reported = {}
        for register, paths in (corner.get("instance_paths") or {}).items():
            if edges.get(register) != "fall":
                continue
            reported[register] = {}
            for direction in ("into", "out_of"):
                for check in ("setup", "hold"):
                    path = (paths.get(direction) or {}).get(check) or {}
                    launch = _edge(path.get("startpoint"), edges, ports)
                    capture = _edge(path.get("endpoint"), edges, ports)
                    key = f"{launch}_to_{capture}"
                    reported[register][f"{direction}_{check}"] = {
                        "path": path.get("startpoint") + " -> " + str(path.get("endpoint")),
                        "check_type": path.get("check_type"), "edges": key,
                        "slack_ns": path.get("slack_ns")}
                    if key in found[check]:
                        found[check][key].append((path.get("slack_ns"), register,
                                                  path.get("check_type"),
                                                  path.get("startpoint"), path.get("endpoint")))
        worst = {}
        for check in found:
            for key, entries in found[check].items():
                if entries:
                    slack = min(entries, key=lambda entry: entry[0])
                    worst[f"{check}_{key}"] = {"slack_ns": slack[0], "endpoint_register": slack[1],
                                               "check_type": slack[2],
                                               "path": f"{slack[3]} -> {slack[4]}"}
                else:
                    worst[f"{check}_{key}"] = None
        result[corner.get("corner")] = {"worst": worst, "reported": reported}
    return result


def gate_halfcycle(sta, edges, ports, request):
    """Both half-cycle directions, each at the 9.239 ns separation."""
    reads, failures = {}, []
    reads["period_ns"] = request["constraints"]["clock_period_ns"]
    reads["edge_separation_ns"] = reads["period_ns"] / 2
    reads["min_edge_separation_ns"] = DUTY_MIN * SPEC_PERIOD_NS
    if reads["edge_separation_ns"] > reads["min_edge_separation_ns"] + 1e-9:
        failures.append(f"half-cycle run: edge separation {reads['edge_separation_ns']} ns is "
                        f"above the spec minimum {reads['min_edge_separation_ns']:.5f} ns")
    paths = half_cycle_paths(sta, edges, ports)
    reads["directions"] = {}
    for name, entry in paths.items():
        reads["directions"][name] = entry["worst"]
        reads.setdefault("reported", {})[name] = entry["reported"]
        for check in ("setup", "hold"):
            for key in ("rise_to_fall", "fall_to_rise"):
                worst = entry["worst"].get(f"{check}_{key}")
                if worst is None:
                    failures.append(f"half-cycle {name}: no {key} {check} path is reported; "
                                    f"the direction is unconfirmed")
                elif worst["slack_ns"] < 0:
                    failures.append(f"half-cycle {name}: worst {key} {check} path "
                                    f"{worst['path']} has slack {worst['slack_ns']} ns")
    return reads, failures


def read_audit(sta, sta_half, edges, ports):
    """The synchronizer audit's own paths, from both runs; read, never gated
    beyond the STA gates that already cover every one of these endpoints."""
    return {"signoff": synchronizer_table(sta, edges, ports),
            "half_cycle": synchronizer_table(sta_half, edges, ports)}, []


# --- main ---------------------------------------------------------------------

GATES = ("requests", "route", "power_pdn", "lvs", "erc", "sta", "sta_halfcycle",
         "pulse_width", "halfcycle", "sensitivity", "audit")


def run_all(reports, here=HERE, netlist_path=None, pin_path=PIN_FILE):
    here = os.path.abspath(here)
    reports = os.path.abspath(reports)
    if netlist_path is None:
        netlist_path = os.path.join(here, "netlist", f"{TOP}.v")
    pin = json.load(open(pin_path, encoding="utf-8"))["klt_last_verified_commit"]
    requests = {}
    for name in ("request-par.json", "request-sta.json", "request-sta-halfcycle.json",
                 "request-sta-unc025.json", "request-sta-tight.json"):
        request = load_json(os.path.join(here, name))
        request["_file"] = name
        request["_pin"] = pin
        requests[name] = request
    synthesized = parse_netlist(read_text(netlist_path))
    edges_synthesized = clock_edges(synthesized)
    asbuilt = parse_netlist(read_text(os.path.join(reports, "..", "route", f"{TOP}.v")))
    edges = clock_edges(asbuilt)
    ports = set(re.findall(r"^\s+(?:input|output)\s+(?:\[\d+:\d+\]\s+)?(\w+);",
                           read_text(os.path.join(reports, "..", "route", f"{TOP}.v")), re.M))
    if any(edges[name] != edge for name, edge in edges_synthesized.items()):
        raise ReportError("the as-built netlist's register clock edges differ from the "
                          "synthesized netlist's")
    spec = load_json(os.path.join(here, "erc-spec.json"))
    documents = {name: load_json(os.path.join(reports, f"{name}.json"))
                 for name in ("par", "lvs", "erc", "sta", "sta-halfcycle", "sta-unc025")}
    gates = {
        "requests": lambda: gate_requests(requests, synthesized),
        "route": lambda: gate_route(documents["par"], netlist_path, pin),
        "power_pdn": lambda: gate_power_pdn(documents["par"]),
        "lvs": lambda: gate_lvs(documents["lvs"], pin),
        "erc": lambda: gate_erc(documents["erc"], spec, pin),
        "sta": lambda: gate_sta(documents["sta"], requests["request-sta.json"], "STA"),
        "sta_halfcycle": lambda: gate_sta(documents["sta-halfcycle"],
                                          requests["request-sta-halfcycle.json"], "half-cycle"),
        "pulse_width": lambda: gate_pulse_width(documents["sta-halfcycle"], "half-cycle"),
        "halfcycle": lambda: gate_halfcycle(documents["sta-halfcycle"], edges, ports,
                                            requests["request-sta-halfcycle.json"]),
        "sensitivity": lambda: read_sensitivity(documents["sta-unc025"], pin),
        "audit": lambda: read_audit(documents["sta"], documents["sta-halfcycle"], edges, ports),
    }
    summary, failures = {"pin": pin, "netlist_sha256": sha256(netlist_path),
                         "register_edges": {edge: sorted(n for n, e in edges.items() if e == edge)
                                            for edge in ("rise", "fall")},
                         "top_ports": sorted(ports)}, []
    for name in GATES:
        try:
            reads, gate_failures = gates[name]()
        except (KeyError, TypeError, AttributeError, ReportError) as exc:
            reads, gate_failures = {}, [f"{name}: cannot read the report ({exc!r})"]
        summary[name] = reads
        failures += [f"{name}: {failure}" for failure in gate_failures]
    return summary, failures


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reports", default=os.path.join(HERE, "reports"))
    parser.add_argument("--netlist", default=None, help="the synthesized netlist the route read")
    parser.add_argument("--summary", default=None, help="write every read to this JSON file")
    options = parser.parse_args(argv)
    try:
        summary, failures = run_all(options.reports, netlist_path=options.netlist)
    except ReportError as exc:
        print(f"check_record: {exc}", file=sys.stderr)
        return 2
    for name in GATES:
        count = sum(1 for failure in failures if failure.startswith(f"{name}: "))
        print(f"{name:14s} {'FAIL' if count else 'pass'}"
              + (f" ({count})" if count else "") + ("" if summary.get(name) else "  [unreadable]"))
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("all gates hold: route, power grid, LVS, ERC, three-corner STA, half-cycle paths")
    if options.summary:
        with open(options.summary, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=1, sort_keys=True)
            handle.write("\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

"""RX-DIFF bench: differential-sensitivity extraction and its limits.

The receiver bench (``sim/rx-diff``) sweeps the differential input
``dv`` through zero at eighteen common modes in both directions, holds
operating points at the mean-common-mode endpoints, measures active and
suspend currents, and records per-device terminal stress. Everything that
comes from a waveform file is derived here, hermetically, from the
``wrdata`` columns alone; the operating-point values ngspice prints
(``m_<name> = ...``) are read back from the unit's stdout and combined into
the graded summaries. A quantity that cannot be derived is left out, and
:func:`sg13g2.benches.evaluate` turns a missing metric into a failure, so a
silent or truncated simulation cannot pass.

Units: volts, amps, nanoseconds; trip points are reported in millivolts.

Pad voltages: D+ = vcm + dv / 2 and D- = vcm - dv / 2, so ``vcm`` is the
mean of the two pads (the common mode) and ``dv`` the differential input.
The mean-common-mode endpoints at full differential are therefore
(D+, D-) = (0.9, 0.7), (0.7, 0.9), (2.6, 2.4) and (2.4, 2.6) V.
"""

from __future__ import annotations

from pathlib import Path

from harness.runner import parse_measurements

from sg13g2.extract import MeasurementError, read_wrdata, value_at

#: Common modes of the RX-DIFF sweep (V) and the differential step (V).
COMMON_MODES_V = tuple(round(0.8 + 0.1 * k, 3) for k in range(18))
DIFFERENTIAL_STEP_V = 0.001
FULL_DIFFERENTIAL_V = 0.2
#: Delay metrics, reported only for a direction the output produced.
RX_DELAY_METRICS: tuple[str, ...] = ("tpd_rise_ns", "tpd_fall_ns")
#: Whole-PHY budgets the receiver share is reported against (spec rows
#: PWR-SUSP and PWR-ACT). The receiver alone must not exceed them.
SUSPEND_BUDGET_A = 50e-6
ACTIVE_BUDGET_A = 6e-3
#: sg13_hv limits named under row SUP: 3.3 V drain-source in the HV corner
#: library and 3.3 V gate in the process specification (27 C, LG >= 0.6 /
#: 0.5 um).
HV_TERMINAL_LIMIT_V = 3.3

RX_DIFF_OUTPUTS: tuple[str, ...] = (
    "rx_up.txt", "rx_dn.txt", "pads_act.txt", "pads_sus.txt", "seq.txt", "rx_tran.txt",
)

#: Stress states of the bench and the sg13_hv devices each summary covers.
STRESS_STATES = ("a", "b", "u", "v")
PAD_DEVICES = ("nnd", "nndp", "npd", "npdp", "xtn", "xtp", "xktn", "xktp")
INTERNAL_DEVICES = ("xs", "xswp", "xs2", "xmf1", "xqu1", "xqd1", "xqm1", "xun1", "xup2", "xlvn", "xhn1")
SUSPEND_CASES = ("j", "k", "se0", "36", "036")

RX_DIFF_LIMITS: dict[str, dict] = {
    "trip_hi_mv_max": {"max": 200.0},
    "trip_lo_mv_max": {"max": 200.0},
    "v_hi_frac_min": {"min": 0.7},
    "v_lo_frac_max": {"max": 0.3},
    "ep_08_dp_hi": {"min": 0.7}, "ep_08_dm_hi": {"max": 0.3},
    "ep_25_dp_hi": {"min": 0.7}, "ep_25_dm_hi": {"max": 0.3},
    "rx_susp_max_frac": {"max": 0.3},
    "i_susp_sum": {"max": SUSPEND_BUDGET_A},
    "bias_cut_ratio": {"max": 1e-3},
    "i33_act": {"max": ACTIVE_BUDGET_A},
    "st_pad_max_v": {"max": HV_TERMINAL_LIMIT_V},
}


def _blocks(dv, rx, vcm) -> dict[float, list[int]]:
    """Row indices of each common mode, in file (sweep) order."""
    blocks: dict[float, list[int]] = {}
    for index, common in enumerate(vcm):
        blocks.setdefault(round(common, 3), []).append(index)
    if set(blocks) != set(COMMON_MODES_V):
        raise MeasurementError(
            "sweep covers common modes "
            + ", ".join(f"{c:g}" for c in sorted(blocks))
            + ", expected 0.8 to 2.5 V in 0.1 V steps"
        )
    return blocks


def _trip(dv, rx, indices, half: float, rising: bool) -> float:
    """The ``dv`` at which ``rx`` crosses ``half`` inside one sweep block."""
    states = [rx[i] > half for i in indices]
    if all(states) or not any(states):
        raise MeasurementError("missing transition: rx_diff never changes state")
    if states[0] == rising:
        raise MeasurementError("sweep starts in the state it should end in")
    changes = [k for k in range(1, len(states)) if states[k] != states[k - 1]]
    if len(changes) != 1:
        raise MeasurementError(f"{len(changes)} transitions in one common-mode block, expected 1")
    k = changes[0]
    first, last = indices[k - 1], indices[k]
    if abs(dv[last] - dv[first]) > 1.5 * DIFFERENTIAL_STEP_V:
        raise MeasurementError("transition is not bracketed by adjacent 1 mV steps")
    fraction = (half - rx[first]) / (rx[last] - rx[first])
    return dv[first] + fraction * (dv[last] - dv[first])


def _at(dv, rx, indices, target: float, vdd: float) -> float:
    for i in indices:
        if abs(dv[i] - target) < 1e-7:
            return rx[i] / vdd
    raise MeasurementError(f"sweep has no sample at dv = {target:g} V")


def sensitivity(dv_up, rx_up, vcm, vdd, dv_dn, rx_dn) -> dict[str, float]:
    """Trip points and valid-level fractions of one sensitivity sweep pair.

    ``*_up`` is the rising sweep (dv from -0.25 to +0.25 V) and ``*_dn``
    the falling one. ``vcm`` and ``vdd`` columns carry the actual common
    mode and 1.2 V rail of every row, so nothing is assumed about the
    block layout.
    """
    if len(dv_up) != len(rx_up) or len(dv_up) != len(vcm) or len(dv_up) != len(vdd):
        raise MeasurementError("rising sweep columns disagree in length")
    if len(dv_dn) != len(rx_dn) or len(dv_dn) != len(vcm):
        raise MeasurementError("falling sweep columns disagree in length")
    if not vdd or min(vdd) <= 0:
        raise MeasurementError("sweep carries no positive VDD")
    half = vdd[0] / 2
    up, dn = _blocks(dv_up, rx_up, vcm), _blocks(dv_dn, rx_dn, vcm)
    out: dict[str, float] = {}
    trips_up, trips_dn, highs, lows = [], [], [], []
    for common, indices in up.items():
        trips_up.append(_trip(dv_up, rx_up, indices, half, True))
        highs.append(_at(dv_up, rx_up, indices, FULL_DIFFERENTIAL_V, vdd[indices[0]]))
        lows.append(_at(dv_up, rx_up, indices, -FULL_DIFFERENTIAL_V, vdd[indices[0]]))
    for common, indices in dn.items():
        trips_dn.append(_trip(dv_dn, rx_dn, indices, half, False))
    # Both trip points are signed "effort": the dv beyond zero needed to
    # force the decision, worst (largest) over the common modes. A negative
    # value means the decision is already made at dv = 0, i.e. the offset
    # shows up on the other decision. Symmetric, so the binding selector's
    # "largest trip-point magnitude" reads the same way on both sides.
    millivolt = 1000.0
    effort_dn = [-t for t in trips_dn]
    out["trip_hi_mv_max"] = max(trips_up) * millivolt
    out["trip_hi_mv_min"] = min(trips_up) * millivolt
    out["trip_hi_mv_maxabs"] = max(trips_up, key=abs) * millivolt
    out["trip_lo_mv_max"] = max(effort_dn) * millivolt
    out["trip_lo_mv_min"] = min(effort_dn) * millivolt
    out["trip_lo_mv_maxabs"] = max(trips_dn, key=abs) * millivolt
    out["hyst_mv_max"] = max(abs(a - b) for a, b in zip(trips_up, trips_dn)) * millivolt
    out["v_hi_frac_min"] = min(highs)
    out["v_lo_frac_max"] = max(lows)
    return out


def _pad_file(path: Path, tag: str, out: dict[str, float]) -> None:
    volts, series = read_wrdata(path)
    if len(series) < 5:
        raise MeasurementError(f"{path.name}: missing pad or rail currents")
    i_p, i_m, i_33, i_vdd = series[1:5]
    # Positive SPICE source current leaves the receiver at the pad.
    out[f"leak_{tag}_p_3v6"] = -value_at(volts, i_p, 3.6)
    out[f"leak_{tag}_m_3v6"] = -value_at(volts, i_m, 3.6)
    out[f"i33_{tag}_3v6"] = -value_at(volts, i_33, 3.6)
    out[f"ivdd_{tag}_3v6"] = -value_at(volts, i_vdd, 3.6)


def propagation_delays(t_ns, rx, dp, dm, vdd) -> dict[str, float]:
    """Worst rise and fall delay of ``rx`` after each differential step.

    The reference is the moment the differential input crosses the middle
    of a step that changes the output state; the response is ``rx``
    crossing half of VDD, both interpolated between samples. A step that
    leaves the output where it was contributes no delay. A step towards
    the other state that the output never reaches is counted in
    ``tpd_unanswered``, and the level the output was left at when the next
    step is due is returned as ``unanswered_hi_frac`` (rising step) or
    ``unanswered_lo_frac`` (falling step) for :func:`extract_rx_diff` to
    grade. A delay is reported only for a direction that was observed.
    """
    diff = [a - b for a, b in zip(dp, dm)]
    half = vdd[0] / 2
    delays = {"rise": [], "fall": []}
    left = {"hi": [], "lo": []}
    index = 1
    while index < len(t_ns):
        if abs(diff[index] - diff[index - 1]) <= 1e-4:
            index += 1
            continue
        start = index - 1
        while index < len(t_ns) and abs(diff[index] - diff[index - 1]) > 1e-4:
            index += 1
        end = min(index, len(t_ns) - 1)
        before, after = diff[start], diff[end]
        if abs(after - before) < 0.1 or start < 2:
            continue
        crossing = next((k for k in range(start + 1, end + 1)
                         if (diff[k - 1] - before) * (diff[k] - before) > 0 and diff[k] != diff[k - 1]), None)
        if crossing is None:
            raise MeasurementError(f"input step at {t_ns[start]:g} ns has no sample past its midpoint")
        fraction = (0.5 * (before + after) - diff[crossing - 1]) / (diff[crossing] - diff[crossing - 1])
        t_in = t_ns[crossing - 1] + fraction * (t_ns[crossing] - t_ns[crossing - 1])
        # The response must arrive before the next input step.
        limit = next((k for k in range(end + 1, len(t_ns))
                      if abs(diff[k] - diff[k - 1]) > 1e-4), len(t_ns))
        was_high = rx[start - 2] > half
        stop = next((k for k in range(end, limit) if (rx[k] > half) != was_high), None)
        if stop is None:
            # A step towards the state the output is already in asks for
            # nothing (the first step from dv = 0). One towards the other
            # state that never got there is unanswered.
            if (after > before) != was_high:
                left["hi" if after > before else "lo"].append(rx[limit - 1] / vdd[limit - 1])
            continue
        fraction = (half - rx[stop - 1]) / (rx[stop] - rx[stop - 1])
        t_out = t_ns[stop - 1] + fraction * (t_ns[stop] - t_ns[stop - 1])
        delays["fall" if was_high else "rise"].append(t_out - t_in)
    out = {"tpd_unanswered": float(len(left["hi"]) + len(left["lo"]))}
    if delays["rise"]:
        out["tpd_rise_ns"] = max(delays["rise"])
    if delays["fall"]:
        out["tpd_fall_ns"] = max(delays["fall"])
    if left["hi"]:
        out["unanswered_hi_frac"] = min(left["hi"])
    if left["lo"]:
        out["unanswered_lo_frac"] = max(left["lo"])
    return out


def summarise(printed: dict[str, float]) -> dict[str, float]:
    """Graded summaries of the operating-point values ngspice printed."""
    out: dict[str, float] = {}
    rails, outputs, bias_active, bias_suspended = [], [], [], []
    for case in SUSPEND_CASES:
        if f"i33_susp_{case}" in printed and f"ivdd_susp_{case}" in printed:
            rails.append(printed[f"i33_susp_{case}"] + printed[f"ivdd_susp_{case}"])
        if f"rx_susp_{case}" in printed:
            outputs.append(printed[f"rx_susp_{case}"])
    for name in ("itn", "itp", "ixs"):
        if f"{name}_act" in printed:
            bias_active.append(abs(printed[f"{name}_act"]))
        if f"{name}_susp" in printed:
            bias_suspended.append(abs(printed[f"{name}_susp"]))
    if rails:
        out["i_susp_sum"] = max(rails)
        out["i_susp_share"] = max(rails) / SUSPEND_BUDGET_A
    if outputs:
        out["rx_susp_max_frac"] = max(outputs)
    if len(bias_active) == 3 and len(bias_suspended) == 3 and sum(bias_active) > 0:
        out["bias_cut_ratio"] = sum(bias_suspended) / sum(bias_active)

    def worst(states, devices: tuple[str, ...]) -> float | None:
        values = [printed[f"st_{state}_{device}"] for state in states for device in devices
                  if f"st_{state}_{device}" in printed]
        return max(values) if len(values) == len(states) * len(devices) else None

    pad, internal, sequencing = (
        worst(STRESS_STATES, PAD_DEVICES), worst(STRESS_STATES, INTERNAL_DEVICES),
        worst(("q",), PAD_DEVICES + INTERNAL_DEVICES),
    )
    if pad is not None:
        out["st_pad_max_v"] = pad
    if internal is not None:
        out["st_int_max_v"] = internal
    if sequencing is not None:
        out["st_seq_max_v"] = sequencing
    return out


def unit_stdout(unit_dir: Path) -> Path | None:
    """One unit's stdout: ``stdout.bin`` in a run's working tree, else
    ``<unit>.log`` beside the unit directory (a committed bundle)."""
    unit_dir = Path(unit_dir)
    for path in (unit_dir / "stdout.bin", unit_dir.parent / (unit_dir.name + ".log")):
        if path.is_file():
            return path
    return None


def extract_rx_diff(unit_dir: Path) -> dict[str, float]:
    """Every RX-DIFF metric one ``rx-diff`` unit's files and stdout carry."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    dv_up, (rx_up, vcm, vdd) = read_wrdata(unit_dir / "rx_up.txt")
    dv_dn, (rx_dn, _, _) = read_wrdata(unit_dir / "rx_dn.txt")
    out.update(sensitivity(dv_up, rx_up, vcm, vdd, dv_dn, rx_dn))
    _pad_file(unit_dir / "pads_act.txt", "act", out)
    _pad_file(unit_dir / "pads_sus.txt", "sus", out)
    out["leak_p_3v6"] = out["leak_act_p_3v6"]
    out["leak_m_3v6"] = out["leak_act_m_3v6"]
    _, (tn, tp, i_p, i_m, i_33, i_vdd) = read_wrdata(unit_dir / "seq.txt")
    out["seq_tn_max_v"] = max(tn)
    out["seq_tp_max_v"] = max(tp)
    out["seq_ip_max"] = max(-value for value in i_p)
    out["seq_im_max"] = max(-value for value in i_m)
    out["seq_i33_max"] = max(-value for value in i_33)
    out["seq_ivdd_max"] = max(-value for value in i_vdd)
    t, (rx, dp, dm, tran_vdd) = read_wrdata(unit_dir / "rx_tran.txt", 1e9)
    delays = propagation_delays(t, rx, dp, dm, tran_vdd)
    # The delay steps are the row's own +-200 mV decision levels in time: a
    # step the output never answered leaves rx_diff short of the valid
    # level, which the sensitivity sweep alone would not see.
    out["v_hi_frac_min"] = min(out["v_hi_frac_min"], delays.pop("unanswered_hi_frac", out["v_hi_frac_min"]))
    out["v_lo_frac_max"] = max(out["v_lo_frac_max"], delays.pop("unanswered_lo_frac", out["v_lo_frac_max"]))
    out.update(delays)
    stdout = unit_stdout(unit_dir)
    printed = parse_measurements(stdout.read_text(errors="replace")) if stdout else {}
    out.update(summarise(printed))
    return out

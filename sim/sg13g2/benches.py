"""Per-experiment waveform extraction and the limits each bench grades.

Every ``extract_*`` function reads only the files a unit's deck declared as
``klt sim`` outputs and returns a flat ``{metric: value}`` dict; a metric it
cannot derive is left out, and the campaign turns an absent metric into a
failing verdict. ``LIMITS`` are the rows of ``spec/target-spec.md`` each
metric grades; the Monte-Carlo gate reuses them unchanged.

Experiment families: the ``tx-*`` benches grade the line driver
(``design/usb2_fs_tx.spice``); ``rx-se`` and ``rx-se-stress`` grade the
single-ended receivers (``design/usb2_fs_rx_se.spice``).
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from sg13g2.rx import RX_DELAY_METRICS, RX_DIFF_LIMITS, RX_DIFF_OUTPUTS, extract_rx_diff
from sg13g2.extract import (
    MeasurementError,
    crossover,
    edge,
    first_crossing_after,
    incremental_impedance_ohms,
    iv_envelope_excess,
    level,
    read_wrdata,
    slope_ohms,
    trip_voltage,
    value_at,
    window_median,
    worst_pad_impedance,
)
from sg13g2.rpu import (
    attach_time_us,
    envelope_margin,
    reached_code,
    select_code,
    sweep_resistance_ohms,
    to_rail,
)

# Stimulus start, settled sample (ns), bus state, named D+ and D- edges.
LINE_DRIVE_STATES = (
    (20, 130, "J", None, None),
    (150, 265, "K", "t_p_jk", "t_m_jk"),
    (300, 410, "J", "t_p_kj", "t_m_kj"),
    (450, 530, "SE0", "t_p_jse0", None),
    (560, 630, "J", "t_p_se0j", None),
    (670, 740, "K", "t_p_jk2", "t_m_jk2"),
    (783, 860, "SE0", None, "t_m_kse0"),
    (900, 970, "K", None, "t_m_se0k"),
)
CROSSOVERS: tuple[tuple[str, float], ...] = (("xc_jk", 150.0), ("xc_kj", 300.0), ("xc_jk2", 670.0))
RISES = ("t_p_kj", "t_p_se0j", "t_m_jk", "t_m_jk2", "t_m_se0k")
FALLS = ("t_p_jk", "t_p_jse0", "t_p_jk2", "t_m_kj", "t_m_kse0")

LINE_DRIVE_OUTPUTS: tuple[str, ...] = (
    "wave_main.txt", "dc_j.txt", "dc_k.txt", "dc_j_note.txt", "dc_k_note.txt",
    "z_hi_p.txt", "z_hi_m.txt", "z_lo_p.txt", "z_lo_m.txt",
)
TX_OFF_OUTPUTS: tuple[str, ...] = ("off_p.txt", "off_m.txt", "seq.txt", "rec.txt")
#: The TX-OFF transient: sequencing with the pads at 3.6 V ends at
#: SEQ_END_NS; the pad stress ramps off by RECOVERY_START_NS and the
#: released driver recovers over the rest of the trace.
SEQ_END_NS = 1000.0
RECOVERY_START_NS = 1060.0
RECOVERY_END_NS = 2990.0

LINE_DRIVE_LIMITS: dict[str, dict] = {
    "voh_p": {"min": 2.8, "max": 3.6}, "voh_m": {"min": 2.8, "max": 3.6},
    "voh_p_note": {"min": 2.8, "max": 3.6}, "voh_m_note": {"min": 2.8, "max": 3.6},
    "vol_p": {"min": 0.0, "max": 0.3}, "vol_m": {"min": 0.0, "max": 0.3},
    "vol_p_note": {"min": 0.0, "max": 0.3}, "vol_m_note": {"min": 0.0, "max": 0.3},
    "z_hi_p": {"min": 28.0, "max": 44.0}, "z_hi_m": {"min": 28.0, "max": 44.0},
    "z_lo_p": {"min": 28.0, "max": 44.0}, "z_lo_m": {"min": 28.0, "max": 44.0},
    "rf_ratio_p_min": {"min": 0.9}, "rf_ratio_p_max": {"max": 1.1111},
    "rf_ratio_m_min": {"min": 0.9}, "rf_ratio_m_max": {"max": 1.1111},
    "xc_jk": {"min": 1.3, "max": 2.0}, "xc_kj": {"min": 1.3, "max": 2.0}, "xc_jk2": {"min": 1.3, "max": 2.0},
    "reversal_frac_max": {"max": 0.0},
    "state_high_min": {"min": 2.8}, "state_low_max": {"max": 0.3},
}
for _state in ("hi", "lo"):
    for _pad in ("p", "m"):
        LINE_DRIVE_LIMITS[f"iv_{_state}_{_pad}_excess"] = {"max": 0.0}
for _name in RISES + FALLS:
    LINE_DRIVE_LIMITS[_name] = {"min": 4.0, "max": 20.0}

# The harness uses inclusive minima. TX-OFF specifies strictly above 300 kΩ.
MIN_RELEASED_OHMS = math.nextafter(300_000.0, math.inf)
TX_OFF_LIMITS: dict[str, dict] = {
    "rin_p": {"min": MIN_RELEASED_OHMS}, "rin_m": {"min": MIN_RELEASED_OHMS},
}


def _ratio_metrics(metrics: dict, rises: tuple[str, ...], falls: tuple[str, ...], tag: str) -> None:
    ratios = [metrics[r] / metrics[f] for r in rises if r in metrics for f in falls if f in metrics]
    if ratios:
        metrics[f"rf_ratio_{tag}_min"] = min(ratios)
        metrics[f"rf_ratio_{tag}_max"] = max(ratios)


def extract_line_drive(unit_dir: Path) -> dict[str, float]:
    """TX-DC, TX-Z and TX-EDGE metrics from the isolated-load fixture."""
    unit_dir = Path(unit_dir)
    out = {}
    for suffix in ("", "_note"):
        for state, names in (("j", ("voh_p", "vol_m")), ("k", ("vol_p", "voh_m"))):
            _, (p, m) = read_wrdata(unit_dir / f"dc_{state}{suffix}.txt")
            out[names[0] + suffix], out[names[1] + suffix] = p[0], m[0]
    for pad in ("p", "m"):
        high_current, (high_voltage,) = read_wrdata(unit_dir / f"z_hi_{pad}.txt")
        low_current, (low_voltage,) = read_wrdata(unit_dir / f"z_lo_{pad}.txt")
        swing = high_voltage[0] - low_voltage[0]
        for state, current, voltage in (("hi", high_current, high_voltage),
                                        ("lo", low_current, low_voltage)):
            near_count = sum(abs(i) <= 0.008 for i in current)
            out[f"z_{state}_{pad}"] = -slope_ohms(current[:near_count], voltage[:near_count])
            out[f"iv_{state}_{pad}_excess"] = iv_envelope_excess(
                current, voltage, swing, high=state == "hi")
    t, (vp, vm) = read_wrdata(unit_dir / "wave_main.txt", 1e9)
    out.update(edge_metrics(t, vp, vm))
    return out


def edge_metrics(t, vp, vm) -> dict[str, float]:
    out = {}
    edges = {}
    highs, lows = [], []
    for start, settled, state, p_edge, m_edge in LINE_DRIVE_STATES:
        for trace, high, name in ((vp, state == "J", p_edge), (vm, state == "K", m_edge)):
            plateau = level(t, trace, settled)
            (highs if high else lows).append(plateau)
            if name:
                item = edge(t, trace, start)
                if item.rise != high:
                    raise MeasurementError(f"{name} at {start} ns: expected a {'rise' if high else 'fall'}")
                edges[name] = item
    out["state_high_min"] = min(highs)
    out["state_low_max"] = max(lows)
    reversals = []
    for name, item in edges.items():
        out[name] = item.duration_ns
        swing = abs(item.v_after - item.v_before)
        reversals.append(item.max_reversal / swing)
    out["reversal_frac_max"] = max(reversals)
    for pad in ("p", "m"):
        prefix = f"t_{pad}_"
        rises = tuple(name for name in RISES if name.startswith(prefix))
        falls = tuple(name for name in FALLS if name.startswith(prefix))
        _ratio_metrics(out, rises, falls, pad)
    for name, t_edge in CROSSOVERS:
        out[name] = crossover(t, vp, vm, t_edge)
    return out


def extract_tx_off(unit_dir: Path) -> dict[str, float]:
    """TX-OFF metrics from one tx-off unit."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    for tag, member in (("p", "off_p.txt"), ("m", "off_m.txt")):
        volts, series = read_wrdata(unit_dir / member)
        if len(series) < 3:
            raise MeasurementError(f"{member}: missing pad or rail current")
        i_pad, i_33, i_vdd = series[:3]
        out[f"leak_{tag}_3v6"] = -value_at(volts, i_pad, 3.6)
        out[f"backpower_{tag}_3v6"] = value_at(volts, i_33, 3.6)
        out[f"i33_off_{tag}_3v6"] = -value_at(volts, i_33, 3.6)
        out[f"ivdd_off_{tag}_3v6"] = -value_at(volts, i_vdd, 3.6)
        if len(series) >= 5:
            out[f"vdd33_{tag}"] = value_at(volts, series[3], 3.6)
            out[f"vdd_{tag}"] = value_at(volts, series[4], 3.6)
        out[f"rin_{tag}"] = worst_pad_impedance(volts, i_pad)
        out[f"rin_{tag}_above_rail"] = incremental_impedance_ohms(volts, i_pad, 3.4, 3.6)
    t, (v33, vdd, i_p, i_m, i_33, i_vdd) = read_wrdata(unit_dir / "seq.txt", 1e9)
    seq = [i for i, value in enumerate(t) if value <= SEQ_END_NS]
    if len(seq) < 3:
        raise MeasurementError(f"seq.txt: no sequencing samples up to {SEQ_END_NS:g} ns")
    i_p, i_m, i_33, i_vdd = i_p[:seq[-1] + 1], i_m[:seq[-1] + 1], i_33[:seq[-1] + 1], i_vdd[:seq[-1] + 1]
    out["seq_vdd33_final"] = v33[seq[-1]]
    out["seq_vdd_final"] = vdd[seq[-1]]
    out["seq_pad_p_forced_v"] = 3.6
    # Positive SPICE source current flows out of the DUT into the forcing source.
    out["seq_leak_p_min"] = -max(i_p)
    out["seq_leak_m_min"] = -max(i_m)
    out["seq_leak_p_max"] = -min(i_p)
    out["seq_leak_m_max"] = -min(i_m)
    out["seq_leak_p_end"] = -i_p[-1]
    out["seq_leak_m_end"] = -i_m[-1]
    out["seq_backpower_33_min"] = min(i_33)
    out["seq_backpower_33_max"] = max(i_33)
    out["seq_backpower_vdd_max"] = max(i_vdd)
    out["seq_backpower_33_end"] = i_33[-1]
    t, (v33, v_p, v_m, i_p, i_m, i_33, mx_p, wp_p, gp_p, enp, mx_m, wp_m, gp_m) = \
        read_wrdata(unit_dir / "rec.txt", 1e9)
    for name, when in (("start", RECOVERY_START_NS), ("end", RECOVERY_END_NS)):
        rail = level(t, v33, when)
        for tag, v_pad, i_pad, mx, wp, gp in (("p", v_p, i_p, mx_p, wp_p, gp_p),
                                              ("m", v_m, i_m, mx_m, wp_m, gp_m)):
            if abs(level(t, v_pad, when) - rail) > 1e-3:
                raise MeasurementError(f"rec.txt: pad {tag} is not at VDD33 at {when:g} ns")
            out[f"rec_leak_{tag}_{name}"] = -level(t, i_pad, when)
            out[f"rec_mx_excess_{tag}_{name}"] = level(t, mx, when) - rail
            out[f"rec_wp_excess_{tag}_{name}"] = level(t, wp, when) - rail
            out[f"rec_gp_excess_{tag}_{name}"] = level(t, gp, when) - rail
        out["rec_enp_err_p_start" if name == "start" else "rec_enp_err_p_end"] = level(t, enp, when) - rail
        out[f"rec_i33_{name}"] = level(t, i_33, when)
    out["rec_enp_err_m_start"] = out["rec_enp_err_p_start"]
    out["rec_enp_err_m_end"] = out["rec_enp_err_p_end"]
    return out


RPU_ATTACH_OUTPUTS: tuple[str, ...] = ("on.txt", "off.txt", "j.txt")
RPU_CAL_OUTPUTS: tuple[str, ...] = ("cal.txt", "ext0.txt", "ext31.txt")
#: rpu_en rises 1.5 us into the attach transient (tb_rpu_attach.spice, t_en).
RPU_T_EN_NS = 2200.0
RPU_ATTACH_LEVEL_V = 2.0

#: The ATTACH verdict per point: the envelope at every D+ voltage of the
#: sweep, and 2.0 V on D+ within 2.5 us of the enable (row ATTACH). Every
#: other metric of the bench is recorded with no limit.
RPU_ATTACH_LIMITS: dict[str, dict] = {
    "env_margin_min": {"min": 0.0}, "t_attach_us": {"max": 2.5},
}
#: A mismatch point also needs its seed's calibration to have succeeded with
#: monotonic codes, and to have simulated the same device draws.
RPU_DRAW_TOLERANCE = 1e-4
RPU_POPULATION_LIMITS: dict[str, dict] = {
    **RPU_ATTACH_LIMITS, "cal_ok": {"min": 1.0}, "draw_delta_rel": {"max": RPU_DRAW_TOLERANCE},
    "seed_ok": {"min": 1.0},
}
RPU_CAL_LIMITS: dict[str, dict] = {
    "cal_min_step_a": {"min": 1e-9},
}


def _rpu_on_sweep(unit_dir: Path) -> tuple[dict[str, float], dict]:
    """The graded enabled sweep (``on.txt``) and what the other states need of it."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    # Every current is read at VSENSE2, the 0 V source in the DUT's D+ pin, so
    # the 15 kOhm host load never mixes in; it reads positive into the DUT.
    swept, (_, rail_v, code_v, *rest) = read_wrdata(unit_dir / "on.txt")
    *vgs, i_pin_raw, i_rail, i_vdd = rest
    rail = rail_v[0]
    intended = round(code_v[0])
    out["code_reached"] = float(reached_code(vgs, rail))
    if out["code_reached"] != intended:
        raise MeasurementError(f"trim setting reached is code {int(out['code_reached'])}, not code {intended}")
    dp_v, i_branch = to_rail(swept, [-value for value in i_pin_raw], rail)
    margin, at = envelope_margin(dp_v, i_branch, rail)
    out["env_margin_min"] = margin
    out["env_margin_at_v"] = at
    out["r_eff_ohms"] = sweep_resistance_ohms(dp_v, i_branch, rail)
    out["i_branch_0v"] = i_branch[0]
    out["r_0v_ohms"] = rail / i_branch[0]
    out["rail_v"] = rail
    return out, {"rail": rail, "dp_v": dp_v, "i_pin_raw": i_pin_raw, "i_rail": i_rail, "i_vdd": i_vdd}


def extract_rpu_population(unit_dir: Path) -> dict[str, float]:
    """The graded metrics of one mismatch-population point: the enabled sweep
    and the attach time, derived exactly as :func:`extract_rpu_attach` does."""
    unit_dir = Path(unit_dir)
    out, _ = _rpu_on_sweep(unit_dir)
    t, (dp, *_) = read_wrdata(unit_dir / "j.txt", 1e9)
    out["t_attach_us"] = attach_time_us(t, dp, RPU_T_EN_NS, RPU_ATTACH_LEVEL_V)
    return out


def extract_rpu_attach(unit_dir: Path) -> dict[str, float]:
    """ATTACH metrics from one rpu-attach unit.

    ``on.txt`` is the enabled sweep (D+, rail, code, the trim switches'
    gate drives, branch and rail currents), ``off.txt`` the disabled sweep
    (D+, pad current, rail currents) and ``j.txt`` the attach transient in
    nanoseconds (D+, rpu_en, load current, rail currents, VDD33, VDD,
    pad-forcing source current). Terminal-stress and capacitance metrics are
    printed by the deck and parsed by the runner.

    The row is graded on the setting actually reached: the trim switches'
    gate drives over the enabled sweep must decode to ``rpu_code``, or the
    point is refused.
    """
    unit_dir = Path(unit_dir)
    out, sweep = _rpu_on_sweep(unit_dir)
    rail, dp_v = sweep["rail"], sweep["dp_v"]
    i_pin_raw, i_rail, i_vdd = sweep["i_pin_raw"], sweep["i_rail"], sweep["i_vdd"]
    # Control current with attach enabled, from the DC sweep: the current
    # each rail delivers that is not the pull-up branch, at D+ = rail - 0.3 V
    # (idle J sits at 0.91 of the rail into the 15 kOhm host pull-down).
    idle_index = min(range(len(dp_v)), key=lambda k: abs((rail - dp_v[k]) - 0.3))
    out["i_static_dc"] = i_pin_raw[idle_index] - i_rail[idle_index]
    out["ivdd_static_dc"] = -i_vdd[idle_index]
    volts, (_, i_pad, i_33, i_vdd) = read_wrdata(unit_dir / "off.txt")
    if len(volts) != 37:
        raise MeasurementError("incomplete disabled sweep")
    # i(VSENSE2) reads positive into the DUT: the disabled branch sinks the
    # pad current through the body diode, and sources only what is negative.
    out["leak_off_max"] = max(i_pad)
    out["leak_off_source_max"] = -min(i_pad)
    out["leak_off_3v6"] = value_at(volts, i_pad, 3.6)
    out["backpower_33_3v6"] = value_at(volts, i_33, 3.6)
    out["ivdd_off_3v6"] = -value_at(volts, i_vdd, 3.6)
    t, (dp, _, i_load, i_33, i_vdd, v33, vdd, i_pf) = read_wrdata(unit_dir / "j.txt", 1e9)
    out["t_attach_us"] = attach_time_us(t, dp, RPU_T_EN_NS, RPU_ATTACH_LEVEL_V)
    out["v_dp_idle"] = dp[-1]
    out["v33_idle"] = v33[-1]
    out["vdd_idle"] = vdd[-1]
    out["i_branch_idle"] = i_load[-1]
    # Positive source current leaves the rail source into the DUT.
    out["i33_idle"] = -i_33[-1]
    out["ivdd_idle"] = -i_vdd[-1]
    out["i_static_idle"] = out["i33_idle"] - out["i_branch_idle"]
    before = [index for index, value in enumerate(t) if value < RPU_T_EN_NS]
    out["seq_leak_max"] = max(i_pf[index] for index in before)
    out["seq_backpower_33_max"] = max(i_33[index] for index in before)
    return out


def extract_rpu_cal(unit_dir: Path) -> dict[str, float]:
    """Calibration metrics from one rpu-cal unit: the selected code, the
    smallest step between codes, and the two setting extremes swept in D+.

    Every sweep carries the trim switches' gate drives; the setting reached
    must be the swept code at every row (``reached_code``), or the die is
    refused: a current read at another code is not this code's.
    """
    unit_dir = Path(unit_dir)
    _, (codes, rails, *rest) = read_wrdata(unit_dir / "cal.txt")
    *vgs, i_pin = rest
    if [round(code) for code in codes] != list(range(len(codes))):
        raise MeasurementError("calibration sweep is not the code range 0..31")
    for code, rail in zip(codes, rails):
        index = round(code)
        reached = reached_code([column[index:index + 1] for column in vgs], rail)
        if reached != index:
            raise MeasurementError(f"code {index}: trim setting reached is code {reached}")
    cal = select_code([-value for value in i_pin])
    out = {
        "cal_code": float(cal.code),
        "cal_i_sel": cal.current_a,
        "cal_min_step_a": cal.min_step_a,
        "cal_i_min": cal.i_min_a,
        "cal_i_max": cal.i_max_a,
        "cal_monotonic": 1.0 if cal.monotonic else 0.0,
    }
    for tag, code, member in (("code0", 0, "ext0.txt"), ("code31", 31, "ext31.txt")):
        swept, (_, rail_v, *rest) = read_wrdata(unit_dir / member)
        *vgs, i_pin = rest
        rail = rail_v[0]
        reached = reached_code(vgs, rail)
        if reached != code:
            raise MeasurementError(f"{member}: trim setting reached is code {reached}, not code {code}")
        dp_v, i_branch = to_rail(swept, [-value for value in i_pin], rail)
        out[f"r_{tag}_ohms"] = sweep_resistance_ohms(dp_v, i_branch, rail)
        out[f"env_margin_{tag}"] = envelope_margin(dp_v, i_branch, rail)[0]
    return out


# Single-ended receivers. Each ramp file carries both pads, both outputs,
# the LV rail and the first-stage output of both channels (the analog node
# the mismatch seeds move); the wake and power-up files carry the stimulus
# schedule the extractors below assume.
RX_RAMP_OUTPUTS: tuple[str, ...] = tuple(
    f"{pad}_{ramp}_{other}.txt" for pad in ("p", "m") for other in ("o0", "o1") for ramp in ("up", "dn")
)
RX_SE_OUTPUTS: tuple[str, ...] = RX_RAMP_OUTPUTS + ("wake.txt", "seq.txt")
RX_STRESS_OUTPUTS: tuple[str, ...] = ("p_up_o0.txt", "p_dn_o0.txt", "m_up_o0.txt", "m_dn_o0.txt", "seq.txt")
#: Edge start of each host stimulus of the wake transient and the settled
#: window that follows it (ns), with the line state it applies. The transient
#: opens in idle J.
WAKE_STATES: tuple[tuple[float, float, float, str], ...] = (
    (2000, 2300, 2500, "k"),
    (2600, 2900, 3100, "j"),
    (3200, 3500, 3700, "se0"),
    (3800, 4100, 4300, "j2"),
)
#: Output level each settled state requires of (rx_dp, rx_dm). ``j2`` is the
#: return to idle after reset SE0, measured separately from the first J.
LINE_STATE_LEVELS: dict[str, tuple[int, int]] = {"j": (1, 0), "k": (0, 1), "se0": (0, 0), "j2": (1, 0)}
#: Power-up windows (ns): VDD at its rail with VDD33 still at zero, and both
#: rails settled. The schedule is installed by the two ``alter @VSH*`` lines
#: of the manifest, not by the netlist.
SEQ_PARTIAL_NS = (520.0, 580.0)
SEQ_FINAL_NS = (1300.0, 1400.0)
#: (partial, final) windows by the stop time (ns) of the recorded transient
#: that wrote ``seq.txt``, so retained units of either schedule still replay.
#: 11400 ns is the schedule before #73: VDD 10.1-10.5 us, VDD33 10.6-11 us.
SEQ_WINDOWS_BY_STOP_NS: dict[float, tuple[tuple[float, float], tuple[float, float]]] = {
    1400.0: (SEQ_PARTIAL_NS, SEQ_FINAL_NS),
    11400.0: ((10520.0, 10580.0), (11300.0, 11400.0)),
}
#: Largest departure (V) from "VDD33 at zero, VDD at its rail" accepted
#: anywhere in the partial-rail window.
SEQ_RAIL_TOLERANCE_V = 1e-3
_SEQ_TRAN = re.compile(
    r"^[ \t]*tran \S+ ([\d.]+)([nu])\b.*\n(?:[ \t]*linearize .*\n)?[ \t]*wrdata seq\.txt\b", re.MULTILINE
)
RX_LOW_LIMIT = 0.8
RX_HIGH_LIMIT = 2.0
#: Valid translated output as a fraction of VDD (spec, "Electrical targets").
RX_VALID_LOW_FRAC = 0.3
RX_VALID_HIGH_FRAC = 0.7
#: Whole-PHY suspend budget of row PWR-SUSP (A). A leaf that alone consumed
#: the whole budget would fail it; no share is allocated to this leaf.
PWR_SUSP_BUDGET_A = 50e-6
#: sg13_hv terminal limit of row SUP: the 3.3 V maximum the HV model file
#: quotes for drain-source, applied to every terminal of the pad-facing pair.
HV_TERMINAL_LIMIT_V = 3.3

RX_SE_LIMITS: dict[str, dict] = {}
for _pad in ("p", "m"):
    for _other in ("o0", "o1"):
        for _trip in ("rise", "fall"):
            RX_SE_LIMITS[f"vt_{_pad}_{_trip}_{_other}"] = {"min": RX_LOW_LIMIT, "max": RX_HIGH_LIMIT}
        for _direction in ("rise", "fall"):
            RX_SE_LIMITS[f"rxlo_{_pad}_0v8_{_direction}_{_other}"] = {"max": RX_VALID_LOW_FRAC}
            RX_SE_LIMITS[f"rxhi_{_pad}_2v0_{_direction}_{_other}"] = {"min": RX_VALID_HIGH_FRAC}
    RX_SE_LIMITS[f"rxse0_{_pad}_frac"] = {"max": RX_VALID_LOW_FRAC}
    for _state, _levels in LINE_STATE_LEVELS.items():
        RX_SE_LIMITS[f"wake_{_state}_{_pad}_frac"] = (
            {"max": RX_VALID_LOW_FRAC} if _levels[_pad == "m"] == 0 else {"min": RX_VALID_HIGH_FRAC}
        )
    RX_SE_LIMITS[f"seq_partial_{_pad}_min_frac"] = {"min": RX_VALID_HIGH_FRAC}
    RX_SE_LIMITS[f"seq_{_pad}_final_frac"] = {"max": RX_VALID_LOW_FRAC} if _pad == "m" else {"min": RX_VALID_HIGH_FRAC}
for _rail in ("i33", "ivdd"):
    for _state in LINE_STATE_LEVELS:
        RX_SE_LIMITS[f"{_rail}_{_state.lower()}"] = {"max": PWR_SUSP_BUDGET_A}

RX_STRESS_LIMITS: dict[str, dict] = {}
for _phase in ("rx", "seq"):
    for _pad in ("p", "m"):
        for _device in ("n1", "p1"):
            for _terminal in ("vgs", "vgd", "vds"):
                RX_STRESS_LIMITS[f"{_phase}_{_pad}_{_device}_{_terminal}_max"] = {"max": HV_TERMINAL_LIMIT_V}
                RX_STRESS_LIMITS[f"{_phase}_{_pad}_{_device}_{_terminal}_min"] = {"min": -HV_TERMINAL_LIMIT_V}


def _ramp(unit_dir: Path, pad: str, other: str, ramp: str):
    """``(pad, out)`` columns of one receiver ramp file."""
    _, (padp, padm, rxp, rxm, vdd, *_drains) = read_wrdata(unit_dir / f"{pad}_{ramp}_{other}.txt")
    pad_v = padp if pad == "p" else padm
    steps = {b - a for a, b in zip(pad_v, pad_v[1:])}
    if (ramp == "up" and not all(step > 0 for step in steps)) or (ramp == "dn" and not all(step < 0 for step in steps)):
        raise MeasurementError(f"{pad}_{ramp}_{other}: pad does not move monotonically {ramp}")
    return pad_v, (rxp if pad == "p" else rxm), vdd[-1]


def seq_windows(unit_dir: Path) -> tuple[tuple[float, float], tuple[float, float]]:
    """The (partial, final) power-up windows of the deck recorded in ``unit_dir``."""
    stops = {
        float(value) * (1e3 if unit == "u" else 1.0)
        for deck in Path(unit_dir).glob("*.spice")
        for value, unit in _SEQ_TRAN.findall(deck.read_text())
    }
    if len(stops) != 1 or not stops <= SEQ_WINDOWS_BY_STOP_NS.keys():
        raise MeasurementError(f"no recorded deck with a known power-up schedule (seq.txt transient stops: {sorted(stops)} ns)")
    return SEQ_WINDOWS_BY_STOP_NS[stops.pop()]


def extract_rx_se(unit_dir: Path) -> dict[str, float]:
    """RX-SE, SE0, suspend wake, idle rail current and power-up state from one unit."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    wake_t, (padp, padm, rxp, rxm, vdd, vdd33, i33, ilv, ipu) = read_wrdata(unit_dir / "wake.txt", 1e9)
    half_rail = vdd[-1] / 2.0
    for pad in ("p", "m"):
        for other in ("o0", "o1"):
            up_pad, up_out, vdd_up = _ramp(unit_dir, pad, other, "up")
            dn_pad, dn_out, vdd_dn = _ramp(unit_dir, pad, other, "dn")
            if abs(vdd_up - vdd[-1]) > 1e-6 or abs(vdd_dn - vdd[-1]) > 1e-6:
                raise MeasurementError("LV rail differs between the ramp and wake analyses")
            rise = trip_voltage(up_pad, up_out, half_rail)
            fall = trip_voltage(dn_pad, dn_out, half_rail)
            out[f"vt_{pad}_rise_{other}"], out[f"vt_{pad}_fall_{other}"] = rise, fall
            out[f"hyst_{pad}_{other}"] = rise - fall
            for direction, ramp_pad, ramp_out in (("rise", up_pad, up_out), ("fall", dn_pad, dn_out)):
                out[f"rxlo_{pad}_0v8_{direction}_{other}"] = value_at(ramp_pad, ramp_out, RX_LOW_LIMIT) / vdd[-1]
                out[f"rxhi_{pad}_2v0_{direction}_{other}"] = value_at(ramp_pad, ramp_out, RX_HIGH_LIMIT) / vdd[-1]
    # SE0 is the first point of the other-low ramps; SE1 is where the rising
    # ramp ends with the other pad held at VDD33.
    _, (p0_pad, m0_pad, p0_out, m0_out, *_drains) = read_wrdata(unit_dir / "p_up_o0.txt")
    if abs(p0_pad[0]) > 1e-9 or abs(m0_pad[0]) > 1e-9:
        raise MeasurementError("the other-low ramps do not start with both pads at 0 V")
    out["rxse0_p_frac"] = p0_out[0] / vdd[-1]
    out["rxse0_m_frac"] = m0_out[0] / vdd[-1]
    _, (_, p1_padm, p1_rxp, p1_rxm, *_drains) = read_wrdata(unit_dir / "p_up_o1.txt")
    if abs(p1_padm[-1] - vdd33[-1]) > 1e-6:
        raise MeasurementError("the other-high ramps do not hold the other pad at VDD33")
    out["rxse1_p_frac"] = p1_rxp[-1] / vdd[-1]
    out["rxse1_m_frac"] = p1_rxm[-1] / vdd[-1]
    # wake transient: settled levels, pad-to-output delays and rail currents
    pads = {"p": padp, "m": padm}
    outs = {"p": rxp, "m": rxm}
    pad_mid = {pad: 0.5 * (min(trace) + max(trace)) for pad, trace in pads.items()}
    previous = "j"
    for edge_ns, start, end, state in WAKE_STATES:
        for index, pad in enumerate(("p", "m")):
            out[f"wake_{state}_{pad}_frac"] = window_median(wake_t, outs[pad], start, end) / vdd[-1]
            if LINE_STATE_LEVELS[previous][index] != LINE_STATE_LEVELS[state][index]:
                t_pad = first_crossing_after(wake_t, pads[pad], edge_ns, pad_mid[pad])
                t_out = first_crossing_after(wake_t, outs[pad], edge_ns, half_rail)
                out[f"td_{state}_{pad}"] = t_out - t_pad
        previous = state
        for name, series in (("i33", i33), ("ivdd", ilv), ("ipu", ipu)):
            out[f"{name}_{state}"] = abs(window_median(wake_t, series, start, end))
    seq_t, (s33, slv, sp, sm, srp, srm, ipu_seq, ilv_seq) = read_wrdata(unit_dir / "seq.txt", 1e9)
    partial_ns, final_ns = seq_windows(unit_dir)
    out["seq_vdd33_final"] = window_median(seq_t, s33, *final_ns)
    out["seq_vdd_final"] = window_median(seq_t, slv, *final_ns)
    partial = [i for i, value in enumerate(seq_t) if partial_ns[0] <= value <= partial_ns[1]]
    if len(partial) < 3:
        raise MeasurementError("power-up transient has no samples in the partial-rail window")
    if any(abs(s33[i]) > SEQ_RAIL_TOLERANCE_V or abs(slv[i] - out["seq_vdd_final"]) > SEQ_RAIL_TOLERANCE_V
           for i in partial):
        raise MeasurementError("partial-rail window does not hold VDD33 at zero with VDD at its rail")
    for pad, pad_v, series in (("p", sp, srp), ("m", sm, srm)):
        fraction = [v / out["seq_vdd_final"] for v in series]
        out[f"seq_partial_{pad}_min_frac"] = min(fraction[i] for i in partial)
        out[f"seq_partial_{pad}_max_frac"] = max(fraction[i] for i in partial)
        out[f"seq_{pad}_final_frac"] = window_median(seq_t, fraction, *final_ns)
        out[f"seq_pad_{pad}_partial"] = window_median(seq_t, pad_v, *partial_ns)
    return out


#: Per device, the terminal extremes worth recording: for the NMOS the most
#: positive (source at substrate), for the PMOS the most negative (source at
#: VDD33) and, for information, the most positive gate drive.
TERMINALS: tuple[tuple[str, str], ...] = (
    ("n1", "vgs"), ("n1", "vgd"), ("n1", "vds"),
    ("p1", "vgs"), ("p1", "vgd"), ("p1", "vds"),
)


def terminal_stress(pad, drain, rail) -> dict[str, float]:
    """VGS, VGD and VDS extremes of the pad-facing NMOS / PMOS pair.

    The pad drives both gates; the NMOS source is the substrate and the PMOS
    source is ``rail``; both drains share ``drain`` (the first-stage output).
    """
    out: dict[str, float] = {}
    for device, terminal in TERMINALS:
        if device == "n1":
            drop = {"vgs": pad, "vgd": [g - d for g, d in zip(pad, drain)], "vds": drain}[terminal]
        else:
            drop = {"vgs": [g - r for g, r in zip(pad, rail)], "vgd": [g - d for g, d in zip(pad, drain)],
                    "vds": [d - r for d, r in zip(drain, rail)]}[terminal]
        # Rounded to 0.1 mV, so a terminal sitting exactly
        # on a limit (VDS = VDD33) is not pushed over it by solver noise.
        out[f"{device}_{terminal}_max"] = round(max(drop), 4)
        out[f"{device}_{terminal}_min"] = round(min(drop), 4)
    return out


def extract_rx_stress(unit_dir: Path) -> dict[str, float]:
    """Terminal stress of the pad-facing devices in receive and rail sequencing."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    for pad in ("p", "m"):
        extremes: dict[str, float] = {}
        for ramp in ("up", "dn"):
            _, (pad_v, drain, rail) = read_wrdata(unit_dir / f"{pad}_{ramp}_o0.txt")
            for name, value in terminal_stress(pad_v, drain, rail).items():
                if name not in extremes:
                    extremes[name] = value
                elif name.endswith("_max"):
                    extremes[name] = max(extremes[name], value)
                else:
                    extremes[name] = min(extremes[name], value)
        out.update({f"rx_{pad}_{name}": value for name, value in extremes.items()})
    _, (r33, rlv, padp, padm, ap, am, rxp, rxm) = read_wrdata(unit_dir / "seq.txt", 1e9)
    for pad, pad_v, drain in (("p", padp, ap), ("m", padm, am)):
        out.update({f"seq_{pad}_{name}": value for name, value in terminal_stress(pad_v, drain, r33).items()})
    out["seq_pad_max"] = max(max(padp), max(padm))
    out["seq_vdd33_max"] = max(r33)
    out["seq_vdd_max"] = max(rlv)
    out["seq_rx_p_final"] = rxp[-1] / rlv[-1]
    out["seq_rx_m_final"] = rxm[-1] / rlv[-1]
    return out


EXTRACTORS: dict[str, object] = {
    "tx-line-drive": extract_line_drive,
    "tx-mismatch": extract_line_drive,
    "tx-param-check": extract_line_drive,
    "tx-off": extract_tx_off,
    "rx-se": extract_rx_se,
    "rx-se-stress": extract_rx_stress,
    "rx-diff": extract_rx_diff,
    "rx-mismatch": extract_rx_diff,
    "rpu-attach": extract_rpu_attach,
    "rpu-cal": extract_rpu_cal,
    "rpu-mismatch": extract_rpu_population,
}
OUTPUTS: dict[str, tuple[str, ...]] = {
    "tx-line-drive": LINE_DRIVE_OUTPUTS,
    "tx-mismatch": LINE_DRIVE_OUTPUTS,
    "tx-param-check": LINE_DRIVE_OUTPUTS,
    "tx-off": TX_OFF_OUTPUTS,
    "rx-se": RX_SE_OUTPUTS,
    "rx-se-stress": RX_STRESS_OUTPUTS,
    "rx-diff": RX_DIFF_OUTPUTS,
    "rx-mismatch": RX_DIFF_OUTPUTS,
    "rpu-attach": RPU_ATTACH_OUTPUTS,
    "rpu-cal": RPU_CAL_OUTPUTS,
    "rpu-mismatch": ("on.txt", "j.txt"),
}
LIMITS: dict[str, dict] = {
    "tx-line-drive": LINE_DRIVE_LIMITS,
    "tx-mismatch": LINE_DRIVE_LIMITS,
    "tx-param-check": LINE_DRIVE_LIMITS,
    "tx-off": TX_OFF_LIMITS,
    "rx-se": RX_SE_LIMITS,
    "rx-se-stress": RX_STRESS_LIMITS,
    "rx-diff": RX_DIFF_LIMITS,
    "rx-mismatch": RX_DIFF_LIMITS,
    "rpu-attach": RPU_ATTACH_LIMITS,
    "rpu-cal": RPU_CAL_LIMITS,
    "rpu-mismatch": RPU_POPULATION_LIMITS,
}


def evaluate(experiment: str, metrics: dict[str, float]) -> list[dict]:
    """Limit failures of one unit's metrics (missing metrics included)."""
    failures: list[dict] = []
    for name, limits in LIMITS[experiment].items():
        if name not in metrics:
            failures.append({"measurement": name, "kind": "missing", "limit": limits, "value": None})
            continue
        value = metrics[name]
        for kind in ("min", "max"):
            if kind in limits and (
                (kind == "min" and value < limits[kind]) or (kind == "max" and value > limits[kind])
            ):
                failures.append({"measurement": name, "kind": kind, "limit": limits[kind], "value": value})
    return failures

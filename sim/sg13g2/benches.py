"""Per-experiment waveform extraction and the limits each bench grades.

Every ``extract_*`` function reads only the files a unit's deck declared as
``klt sim`` outputs and returns a flat ``{metric: value}`` dict; a metric it
cannot derive is left out, and the campaign turns an absent metric into a
failing verdict. ``LIMITS`` are the rows of ``spec/target-spec.md`` each
metric grades; the Monte-Carlo gate reuses them unchanged.
"""

from __future__ import annotations

import math
from pathlib import Path

from sg13g2.rx import RX_DIFF_LIMITS, RX_DIFF_OUTPUTS, extract_rx_diff
from sg13g2.extract import (
    MeasurementError,
    crossover,
    edge,
    incremental_impedance_ohms,
    iv_envelope_excess,
    level,
    read_wrdata,
    slope_ohms,
    value_at,
    worst_pad_impedance,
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
TX_OFF_OUTPUTS: tuple[str, ...] = ("off_p.txt", "off_m.txt", "seq.txt")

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
    _, (v33, vdd, i_p, i_m, i_33) = read_wrdata(unit_dir / "seq.txt", 1e9)
    out["seq_vdd33_final"] = v33[-1]
    out["seq_vdd_final"] = vdd[-1]
    out["seq_pad_p_forced_v"] = 3.6
    # Positive SPICE source current flows out of the DUT into the forcing source.
    out["seq_leak_p_max"] = -min(i_p)
    out["seq_leak_m_max"] = -min(i_m)
    out["seq_leak_p_end"] = -i_p[-1]
    out["seq_leak_m_end"] = -i_m[-1]
    out["seq_backpower_33_end"] = i_33[-1]
    return out


EXTRACTORS: dict[str, object] = {
    "tx-line-drive": extract_line_drive,
    "tx-mismatch": extract_line_drive,
    "tx-param-check": extract_line_drive,
    "tx-off": extract_tx_off,
    "rx-diff": extract_rx_diff,
    "rx-mismatch": extract_rx_diff,
}
OUTPUTS: dict[str, tuple[str, ...]] = {
    "tx-line-drive": LINE_DRIVE_OUTPUTS,
    "tx-mismatch": LINE_DRIVE_OUTPUTS,
    "tx-param-check": LINE_DRIVE_OUTPUTS,
    "tx-off": TX_OFF_OUTPUTS,
    "rx-diff": RX_DIFF_OUTPUTS,
    "rx-mismatch": RX_DIFF_OUTPUTS,
}
LIMITS: dict[str, dict] = {
    "tx-line-drive": LINE_DRIVE_LIMITS,
    "tx-mismatch": LINE_DRIVE_LIMITS,
    "tx-param-check": LINE_DRIVE_LIMITS,
    "tx-off": TX_OFF_LIMITS,
    "rx-diff": RX_DIFF_LIMITS,
    "rx-mismatch": RX_DIFF_LIMITS,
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

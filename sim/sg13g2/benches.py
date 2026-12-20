"""Per-experiment waveform extraction and the limits each TX bench grades.

Every ``extract_*`` function reads only the files a unit's deck declared as
``klt sim`` outputs and returns a flat ``{metric: value}`` dict; a metric it
cannot derive is left out, and the campaign turns an absent metric into a
failing verdict. ``LIMITS`` are the rows of ``spec/target-spec.md`` each
metric grades; the Monte-Carlo gate reuses them unchanged.
"""

from __future__ import annotations

from pathlib import Path

from sg13g2.extract import (
    MeasurementError,
    crossover,
    edge,
    incremental_impedance_ohms,
    level,
    read_wrdata,
    slope_ohms,
    value_at,
)

#: Transitions of tb_line_drive.spice: (time ns, D+ edge or None, D- edge or None).
LINE_DRIVE_EDGES: tuple[tuple[float, str | None, str | None], ...] = (
    (150.0, "t_p_jk", "t_m_jk"),
    (300.0, "t_p_kj", "t_m_kj"),
    (450.0, "t_p_jse0", None),
    (560.0, "t_p_se0j", None),
    (783.0, None, "t_m_kse0"),
    (900.0, None, "t_m_se0k"),
)
CROSSOVERS: tuple[tuple[str, float], ...] = (("xc_jk", 150.0), ("xc_kj", 300.0), ("xc_jk2", 670.0))
RISES = ("t_p_kj", "t_p_se0j", "t_m_jk", "t_m_se0k")
FALLS = ("t_p_jk", "t_p_jse0", "t_m_kj", "t_m_kse0")

LINE_DRIVE_OUTPUTS: tuple[str, ...] = (
    "wave_main.txt", "wave_note.txt", "z_hi_p.txt", "z_hi_m.txt", "z_lo_p.txt", "z_lo_m.txt",
)
TX_OFF_OUTPUTS: tuple[str, ...] = ("off_p.txt", "off_m.txt", "seq.txt")

LINE_DRIVE_LIMITS: dict[str, dict] = {
    "voh_p": {"min": 2.8, "max": 3.6}, "voh_m": {"min": 2.8, "max": 3.6},
    "voh_p_note": {"min": 2.8, "max": 3.6}, "voh_m_note": {"min": 2.8, "max": 3.6},
    "vol_p": {"max": 0.3}, "vol_m": {"max": 0.3}, "vol_p_note": {"max": 0.3}, "vol_m_note": {"max": 0.3},
    "z_hi_p": {"min": 28.0, "max": 44.0}, "z_hi_m": {"min": 28.0, "max": 44.0},
    "z_lo_p": {"min": 28.0, "max": 44.0}, "z_lo_m": {"min": 28.0, "max": 44.0},
    "rf_ratio_p_min": {"min": 0.9}, "rf_ratio_p_max": {"max": 1.1111},
    "rf_ratio_m_min": {"min": 0.9}, "rf_ratio_m_max": {"max": 1.1111},
    "xc_jk": {"min": 1.3, "max": 2.0}, "xc_kj": {"min": 1.3, "max": 2.0}, "xc_jk2": {"min": 1.3, "max": 2.0},
    "reversal_frac_max": {"max": 0.02},
}
for _name in RISES + FALLS:
    LINE_DRIVE_LIMITS[_name] = {"min": 4.0, "max": 20.0}

TX_OFF_LIMITS: dict[str, dict] = {
    "rin_p": {"min": 300000.0}, "rin_m": {"min": 300000.0},
}


def _ratio_metrics(metrics: dict, rises: tuple[str, ...], falls: tuple[str, ...], tag: str) -> None:
    ratios = [metrics[r] / metrics[f] for r in rises if r in metrics for f in falls if f in metrics]
    if ratios:
        metrics[f"rf_ratio_{tag}_min"] = min(ratios)
        metrics[f"rf_ratio_{tag}_max"] = max(ratios)


def extract_line_drive(unit_dir: Path) -> dict[str, float]:
    """TX-DC, TX-Z and TX-EDGE metrics from one tx-line-drive unit."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    t, (vp, vm) = read_wrdata(unit_dir / "wave_main.txt", 1e9)
    out["voh_p"] = level(t, vp, 130.0)
    out["vol_m"] = level(t, vm, 130.0)
    out["voh_m"] = level(t, vm, 280.0)
    out["vol_p"] = level(t, vp, 280.0)
    tn, (vpn, vmn) = read_wrdata(unit_dir / "wave_note.txt", 1e9)
    out["voh_p_note"] = level(tn, vpn, 130.0)
    out["vol_m_note"] = level(tn, vmn, 130.0)
    out["voh_m_note"] = level(tn, vmn, 280.0)
    out["vol_p_note"] = level(tn, vpn, 280.0)
    for name, line in (("z_hi_p", "z_hi_p"), ("z_hi_m", "z_hi_m"), ("z_lo_p", "z_lo_p"), ("z_lo_m", "z_lo_m")):
        current, (volts,) = read_wrdata(unit_dir / f"{line}.txt")
        out[name] = -slope_ohms(current, volts)
    edges: dict[str, object] = {}
    for t_edge, p_edge, m_edge in LINE_DRIVE_EDGES:
        if p_edge:
            edges[p_edge] = edge(t, vp, t_edge)
        if m_edge:
            edges[m_edge] = edge(t, vm, t_edge)
    swings = []
    for name, item in edges.items():
        out[name] = item.duration_ns
        swing = abs(item.v_after - item.v_before)
        swings.append(swing)
        out.setdefault("_reversal", []).append(item.max_reversal / swing)
    out["reversal_frac_max"] = max(out.pop("_reversal"))
    _ratio_metrics(out, ("t_p_kj", "t_p_se0j"), ("t_p_jk", "t_p_jse0"), "p")
    _ratio_metrics(out, ("t_m_jk", "t_m_se0k"), ("t_m_kj", "t_m_kse0"), "m")
    for name, t_edge in CROSSOVERS:
        out[name] = crossover(t, vp, vm, t_edge)
    return out


def extract_tx_off(unit_dir: Path) -> dict[str, float]:
    """TX-OFF metrics from one tx-off unit."""
    unit_dir = Path(unit_dir)
    out: dict[str, float] = {}
    for tag, member in (("p", "off_p.txt"), ("m", "off_m.txt")):
        volts, series = read_wrdata(unit_dir / member)
        i_pad, i_33, i_vdd = series[0], series[1], series[2]
        out[f"leak_{tag}_3v6"] = -value_at(volts, i_pad, 3.6)
        out[f"backpower_{tag}_3v6"] = value_at(volts, i_33, 3.6)
        out[f"i33_off_{tag}_3v6"] = -value_at(volts, i_33, 3.6)
        out[f"ivdd_off_{tag}_3v6"] = -value_at(volts, i_vdd, 3.6)
        if len(series) >= 5:
            out[f"vdd33_{tag}"] = value_at(volts, series[3], 3.6)
            out[f"vdd_{tag}"] = value_at(volts, series[4], 3.6)
        try:
            out[f"rin_{tag}"] = incremental_impedance_ohms(volts, i_pad, 0.5, 2.5)
            out[f"rin_{tag}_above_rail"] = incremental_impedance_ohms(volts, i_pad, 3.4, 3.6)
        except ZeroDivisionError as exc:
            raise MeasurementError(f"rin_{tag}: pad current does not change") from exc
    _, (v33, vdd, i_p, i_m, i_33) = read_wrdata(unit_dir / "seq.txt", 1e9)
    out["seq_vdd33_final"] = v33[-1]
    out["seq_vdd_final"] = vdd[-1]
    out["seq_pad_p_final"] = 3.6
    out["seq_leak_p_end"] = -i_p[-1]
    out["seq_leak_m_end"] = -i_m[-1]
    out["seq_backpower_33_end"] = i_33[-1]
    return out


EXTRACTORS: dict[str, object] = {
    "tx-line-drive": extract_line_drive,
    "tx-mismatch": extract_line_drive,
    "tx-param-check": extract_line_drive,
    "tx-off": extract_tx_off,
}
OUTPUTS: dict[str, tuple[str, ...]] = {
    "tx-line-drive": LINE_DRIVE_OUTPUTS,
    "tx-mismatch": LINE_DRIVE_OUTPUTS,
    "tx-param-check": LINE_DRIVE_OUTPUTS,
    "tx-off": TX_OFF_OUTPUTS,
}
LIMITS: dict[str, dict] = {
    "tx-line-drive": LINE_DRIVE_LIMITS,
    "tx-mismatch": LINE_DRIVE_LIMITS,
    "tx-param-check": LINE_DRIVE_LIMITS,
    "tx-off": TX_OFF_LIMITS,
}
#: Metrics a complete unit must carry; an absent one is a failed point.
REQUIRED: dict[str, tuple[str, ...]] = {
    name: tuple(limits) for name, limits in LIMITS.items()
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

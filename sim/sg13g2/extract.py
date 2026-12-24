"""Waveform extraction for the SG13G2 benches: pure functions over sample lists.

The extractor is hermetic -- it reads nothing but the ``wrdata`` columns a
deck emits and the stimulus schedule a bench declares -- so its behaviour is
unit-tested on synthetic traces (``tests/test_extract.py``), including the
crossover window on both sides. Every metric it cannot find is reported as
missing, never as a value; :func:`evaluate` turns missing metrics into
failures so a truncated or silent simulation cannot pass.

Units: volts, amps, nanoseconds, ohms.
"""

from __future__ import annotations

from dataclasses import dataclass
import gzip
import math
from pathlib import Path


class MeasurementError(ValueError):
    """A metric could not be extracted from the trace it was asked of."""


def read_wrdata(path, x_scale: float = 1.0) -> tuple[list[float], list[list[float]]]:
    """Columns of an ngspice ``wrdata`` file: ``(x, [y0, y1, ...])``.

    ``wrdata`` writes the scale before every vector, so the file is
    ``x y0 x y1 ...``; the scale columns must agree. ``x_scale`` rescales the
    x axis (``1e9`` turns ngspice seconds into the nanoseconds the extractor
    works in).
    """
    xs: list[float] = []
    series: list[list[float]] = []
    path = Path(path)
    opener = open
    if not path.exists() and path.with_name(path.name + ".gz").exists():
        opener = gzip.open
        path = path.with_name(path.name + ".gz")
    with opener(path, "rt", encoding="utf-8") as handle:
        for raw in handle:
            parts = raw.split()
            if len(parts) < 2 or len(parts) % 2:
                continue
            numbers = [float(part) for part in parts]
            if not all(math.isfinite(value) for value in numbers):
                raise MeasurementError(f"{path}: nonfinite waveform sample")
            xs.append(numbers[0] * x_scale)
            if not series:
                series = [[] for _ in range(len(numbers) // 2)]
            for index, value in enumerate(numbers[1::2]):
                if index < len(series):
                    series[index].append(value)
    if not xs or any(len(values) != len(xs) for values in series):
        raise MeasurementError(f"{path}: no complete wrdata rows")
    return xs, series


def _window(t, start, end) -> list[int]:
    return [i for i, value in enumerate(t) if start <= value <= end]


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if not ordered:
        raise MeasurementError("empty sample window")
    if len(ordered) % 2:
        return ordered[middle]
    return 0.5 * (ordered[middle - 1] + ordered[middle])


def level(t, v, center_ns, half_width_ns=10.0) -> float:
    """Median plateau level around ``center_ns``."""
    indices = _window(t, center_ns - half_width_ns, center_ns + half_width_ns)
    if len(indices) < 3:
        raise MeasurementError(f"no settled samples around {center_ns:g} ns")
    return _median([v[i] for i in indices])


def _crossing(t, v, index: int, target: float) -> float:
    """Time where the trace first reaches ``target`` at or after ``index``."""
    v0 = v[index]
    while index + 1 < len(v):
        v1 = v[index + 1]
        if (v0 - target) * (v1 - target) <= 0 and v0 != v1:
            frac = (target - v0) / (v1 - v0)
            return t[index] + frac * (t[index + 1] - t[index])
        index += 1
        v0 = v1
    raise MeasurementError(f"trace never reaches {target:.4g} V")


def _indices_after(t, start: float) -> int:
    for index, value in enumerate(t):
        if value >= start:
            return index
    raise MeasurementError(f"trace ends before {start:g} ns")


@dataclass(frozen=True)
class Edge:
    """One 10-90 % transition: times in ns and the reversal seen."""

    t10_ns: float
    t90_ns: float
    v_before: float
    v_after: float
    max_reversal: float

    @property
    def rise(self) -> bool:
        return self.v_after > self.v_before

    @property
    def duration_ns(self) -> float:
        return self.t90_ns - self.t10_ns


def edge(
    t,
    v,
    t_edge_ns: float,
    *,
    settle_ns: float = 60.0,
    pre_ns: float = 15.0,
    guard_ns: float = 2.0,
) -> Edge:
    """The transition that starts at ``t_edge_ns``.

    ``v_before`` is the median of the ``pre_ns`` plateau ending ``guard_ns``
    before the stimulus edge, ``v_after`` the median of the last 10 ns of the
    ``settle_ns`` window that follows it. A swing below 0.5 V is a missing
    edge, not a fast one. ``max_reversal`` is the largest backward excursion
    from the preceding extremum between the 10 % and 90 % crossings.
    """
    before = _window(t, t_edge_ns - pre_ns, t_edge_ns - guard_ns)
    after = _window(t, t_edge_ns + settle_ns - 10.0, t_edge_ns + settle_ns)
    if len(before) < 3 or len(after) < 3:
        raise MeasurementError(f"edge at {t_edge_ns:g} ns: plateau windows missing")
    v0 = _median([v[i] for i in before])
    v1 = _median([v[i] for i in after])
    swing = v1 - v0
    if abs(swing) < 0.5:
        raise MeasurementError(
            f"edge at {t_edge_ns:g} ns: swing {swing:.3f} V is not a transition"
        )
    start = _indices_after(t, t_edge_ns - guard_ns)
    v10 = v0 + 0.1 * swing
    v90 = v0 + 0.9 * swing
    t10 = _crossing(t, v, start, v10)
    i10 = _indices_after(t, t10)
    t90 = _crossing(t, v, max(start, i10 - 1), v90)
    if t90 > t_edge_ns + settle_ns:
        raise MeasurementError("90% crossing outside the settling window")
    i90 = _indices_after(t, t90)
    direction = 1.0 if swing > 0 else -1.0
    peak = direction * v10
    reversal = 0.0
    for sample in v[i10:i90]:
        progress = direction * sample
        peak = max(peak, progress)
        reversal = max(reversal, peak - progress)
    return Edge(t10, t90, v0, v1, reversal)


def crossover(t, vp, vm, t_edge_ns: float, *, window_ns: float = 60.0) -> float:
    """Voltage at which D+ and D- cross on the differential edge at
    ``t_edge_ns`` (linear interpolation between the straddling samples)."""
    start = _indices_after(t, t_edge_ns - 2.0)
    stop = _indices_after(t, t_edge_ns + window_ns)
    diff = [vp[i] - vm[i] for i in range(start, stop + 1)]
    if abs(diff[0]) < 0.5 or abs(diff[-1]) < 0.5:
        raise MeasurementError(f"crossover at {t_edge_ns:g} ns: lines do not swap")
    if diff[0] * diff[-1] >= 0:
        raise MeasurementError(f"crossover at {t_edge_ns:g} ns: no polarity swap")
    for offset in range(len(diff) - 1):
        if diff[offset] * diff[offset + 1] <= 0 and diff[offset] != diff[offset + 1]:
            frac = diff[offset] / (diff[offset] - diff[offset + 1])
            index = start + offset
            return vp[index] + frac * (vp[index + 1] - vp[index])
    raise MeasurementError(f"crossover at {t_edge_ns:g} ns: no crossing sample")


def trip_voltage(pad, out, half_rail: float) -> float:
    """Pad voltage where ``out`` crosses ``half_rail`` on one monotone ramp.

    ``pad`` rises or falls strictly monotonically and ``out`` follows it as a
    regenerated logic level. The crossing is interpolated linearly between the
    two samples that straddle it. A ramp whose output never crosses, or
    crosses more than once (chatter on a monotone input), has no single trip
    voltage and raises :class:`MeasurementError`.
    """
    if len(pad) != len(out) or len(pad) < 3:
        raise MeasurementError("ramp needs equally long pad and output samples")
    crossings = []
    i = 0
    while i < len(out) - 1:
        before, after = out[i] - half_rail, out[i + 1] - half_rail
        if before * after < 0 or (before != 0 and after == 0):
            crossings.append(i + (half_rail - out[i]) / (out[i + 1] - out[i]))
            while i + 1 < len(out) - 1 and out[i + 1] == half_rail:
                i += 1
        i += 1
    if not crossings:
        raise MeasurementError(f"output never reaches {half_rail:.4g} V on the ramp")
    if len(crossings) > 1:
        raise MeasurementError(f"output crosses {half_rail:.4g} V {len(crossings)} times on one ramp")
    position = crossings[0]
    i = int(position)
    frac = position - i
    return pad[i] + frac * (pad[i + 1] - pad[i])


def first_crossing_after(t, v, start: float, target: float) -> float:
    """Time where ``v`` first crosses ``target`` at or after ``start``.

    Unlike :func:`edge` this needs no swing threshold: the wake path of a
    receiver is a logic output that may start on either side of ``target``.
    """
    return _crossing(t, v, _indices_after(t, start), target)


def window_median(t, v, start: float, end: float) -> float:
    """Median of ``v`` over ``start <= t <= end``."""
    indices = _window(t, start, end)
    if len(indices) < 3:
        raise MeasurementError(f"no settled samples between {start:g} and {end:g} ns")
    return _median([v[i] for i in indices])


def slope_ohms(current_a, volts) -> float:
    """Least-squares dV/dI of a driven-line pad sweep."""
    n = len(current_a)
    if n < 4 or n != len(volts):
        raise MeasurementError("pad sweep needs at least four matching points")
    mean_i = sum(current_a) / n
    mean_v = sum(volts) / n
    s_ii = sum((value - mean_i) ** 2 for value in current_a)
    if s_ii == 0:
        raise MeasurementError("pad sweep does not move the forced current")
    s_iv = sum((current_a[k] - mean_i) * (volts[k] - mean_v) for k in range(n))
    return s_iv / s_ii


def value_at(x, y, target: float) -> float:
    """``y`` interpolated at ``x == target`` (``x`` in either order)."""
    for index in range(len(x) - 1):
        if (x[index] - target) * (x[index + 1] - target) <= 0 and x[index] != x[index + 1]:
            frac = (target - x[index]) / (x[index + 1] - x[index])
            return y[index] + frac * (y[index + 1] - y[index])
    raise MeasurementError(f"sweep does not cover {target:g}")


#: Smallest current change the pad sweep can resolve; below it the secant
#: impedance is reported as this ratio rather than divided by zero.
MIN_CURRENT_STEP_A = 1e-15


def incremental_impedance_ohms(x, y, low: float, high: float) -> float:
    """Secant |dV/dI| of ``y`` (current) over ``x`` (voltage) in [low, high].

    The magnitude is used because a leakage current that crosses zero inside
    the window would otherwise report a negative resistance.
    """
    step = abs(value_at(x, y, high) - value_at(x, y, low))
    return (high - low) / max(step, MIN_CURRENT_STEP_A)


def worst_pad_impedance(volts, current) -> float:
    """Minimum incremental |dV/dI| of the 0 to 3.6 V sweep, sampled every 0.1 V."""
    if len(volts) != 37 or len(current) != len(volts):
        raise MeasurementError("incomplete released-pad sweep")
    for index, voltage in enumerate(volts):
        if abs(voltage - index / 10) > 1e-6:
            raise MeasurementError("unexpected released-pad sweep coordinate")
    return min((v1 - v0) / max(abs(i1 - i0), MIN_CURRENT_STEP_A)
               for v0, v1, i0, i1 in zip(volts, volts[1:], current, current[1:]))


def iv_envelope_excess(current, voltage, swing, *, high):
    """Worst signed fractional current excess over the Fig. 7-4 boundaries.

    A positive value violates the envelope. A negative value gives the
    clearance to the nearest boundary as a fraction of the forced current.

    Work outward from the unloaded output. Normalize voltage excursion and
    signed pad current to the unloaded high-to-low swing of this same pad.
    Interpolate the piecewise-linear trace at envelope knees and test limits.
    """
    if swing <= 0 or len(current) < 2 or len(current) != len(voltage) or current[0] != 0:
        raise MeasurementError("TX-Z needs an unloaded origin and a driven sweep")
    sign = 1 if high else -1
    low_knee = 0.3 / swing  # fixed 0.3 V, 2.32 mA point on the sink envelope
    knee = 44 * 0.0061 if high else 0.27

    def excess(drop, amps):
        if high:
            minimum = min(drop / 44, 0.0061)
        elif drop < low_knee:
            minimum = 0
        else:
            fraction = min(1.0, (drop - low_knee) / (knee - low_knee))
            minimum = (1 - fraction) * 0.00232 / swing + fraction * 0.0061
        return max(minimum - amps, amps - drop / 28) / amps

    worst = -math.inf
    x0 = i0 = 0.0
    for forced, vpad in zip(current[1:], voltage[1:]):
        x1 = sign * (voltage[0] - vpad) / swing
        i1 = sign * forced / swing
        if i1 <= i0:
            raise MeasurementError("TX-Z forced current must increase from zero")
        end = min(1.0, (0.01071 - i0) / (i1 - i0))
        if x1 >= 0.3:
            end = min(end, (0.3 - x0) / (x1 - x0))
        x_end = x0 + end * (x1 - x0)
        i_end = i0 + end * (i1 - i0)
        worst = max(worst, excess(x_end, i_end))
        for x in (low_knee, knee):
            if min(x0, x_end) < x < max(x0, x_end):
                amps = i0 + (x - x0) * (i1 - i0) / (x1 - x0)
                worst = max(worst, excess(x, amps))
        if x1 >= 0.3 or i1 >= 0.01071:
            return 0.0 if abs(worst) < 1e-12 else worst
        x0, i0 = x1, i1
    raise MeasurementError("TX-Z sweep ended before the Fig. 7-4 test limit")

"""ATTACH verdict mechanics for the switched D+ pull-up (row ATTACH).

Pure functions over sample lists, shared by the bench extractor, the
calibration step and the hermetic tests. Three ideas:

- The row is graded on the *branch current including the switch* at every
  point of a D+ sweep from 0 V toward the termination rail, against the
  current a 1.425-1.575 kOhm resistor would draw at the same rail and pad
  voltage (:func:`envelope_margin`). A single idle-voltage measurement, or a
  current-limited source that is right near idle, fails here.
- For fixed trim, one code is selected once per die under the declared
  calibration condition (:func:`select_code`) and then held through every
  supply, temperature and D+ voltage point; a die passes only if every one
  of its points passes (:func:`die_verdict`). A die whose best code differs
  per temperature but has no single passing code fails.
- The row is graded on the setting actually reached. The benches decode the
  code with a piecewise-linear table that is exact at every integer
  (:func:`trim_bit_table`) and read the trim switches' gate drives back
  (:func:`reached_code`); a point whose reached code differs from the
  intended one is refused, never graded.
- Codes must be monotonic: the branch current may never fall as the code
  rises (:func:`min_code_step`).

Units: volts, amps, ohms.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from sg13g2.extract import MeasurementError

R_NOMINAL_OHMS = 1500.0
R_ENVELOPE_OHMS = (1425.0, 1575.0)
RAIL_POINT_EPS_A = 1e-6
#: The current the selection aims for: the nominal resistor at the rail.
CAL_TEMP_C = 25.0
CAL_VDD33_V = 3.3
CODE_BITS = 5
CODE_MAX = (1 << CODE_BITS) - 1


def envelope_currents(rail_v: float, dp_v: float) -> tuple[float, float]:
    """``(low, high)`` envelope current at ``dp_v`` for the ``rail_v`` rail."""
    drop = rail_v - dp_v
    return drop / R_ENVELOPE_OHMS[1], drop / R_ENVELOPE_OHMS[0]


def to_rail(dp_v, i_branch, rail_v: float) -> tuple[list[float], list[float]]:
    """The part of a D+ sweep from 0 V up to and including the ``rail_v`` rail.

    The bench sweeps past the rail so one deck serves every supply; the row
    is graded on the sweep toward the rail, so the points above it, where the
    branch is a load rather than a pull-up, are dropped here.
    """
    kept = [(v, i) for v, i in zip(dp_v, i_branch) if v <= rail_v + 1e-6]
    return [v for v, _ in kept], [i for _, i in kept]


def envelope_margin(dp_v, i_branch, rail_v: float) -> tuple[float, float]:
    """Worst signed clearance to the envelope over one enabled D+ sweep.

    The clearance at a point is the distance to the nearer envelope boundary
    as a fraction of the nominal 1.5 kOhm current at the same pad voltage;
    the result is the minimum over the sweep with the D+ voltage where it
    occurs. Negative fails. At the rail itself the envelope current is zero,
    so the branch must carry no more than :data:`RAIL_POINT_EPS_A` there; a
    sweep that does not reach the rail, or does not start at 0 V, is not an
    ATTACH sweep and is refused.
    """
    if len(dp_v) < 3 or len(dp_v) != len(i_branch):
        raise MeasurementError("enabled sweep needs at least three matching points")
    # The pad-forcing switch leaves microvolts at its 0 V point.
    if abs(dp_v[0]) > 1e-4 or any(b <= a for a, b in zip(dp_v, dp_v[1:])):
        raise MeasurementError("enabled sweep must rise from 0 V")
    if not math.isclose(dp_v[-1], rail_v, abs_tol=1e-4):
        raise MeasurementError(f"enabled sweep stops at {dp_v[-1]:g} V, not the {rail_v:g} V rail")
    worst, worst_v = math.inf, 0.0
    for volts, amps in zip(dp_v, i_branch):
        drop = rail_v - volts
        if drop <= 1e-9:
            margin = 1.0 if abs(amps) <= RAIL_POINT_EPS_A else -1.0
        else:
            low, high = envelope_currents(rail_v, volts)
            margin = min(high - amps, amps - low) / (drop / R_NOMINAL_OHMS)
        # Ties (a pure resistor has the same margin everywhere) keep the
        # lowest D+ voltage; the epsilon keeps rounding from picking another.
        if margin < worst - 1e-12:
            worst, worst_v = margin, volts
    return worst, worst_v


def sweep_resistance_ohms(dp_v, i_branch, rail_v: float) -> float:
    """Effective resistance of the sweep: least-squares (rail - D+) / I."""
    x = [rail_v - v for v in dp_v]
    if len(x) < 4 or len(x) != len(i_branch):
        raise MeasurementError("sweep needs at least four matching points")
    count = len(x)
    mean_i = sum(i_branch) / count
    mean_v = sum(x) / count
    s_ii = sum((value - mean_i) ** 2 for value in i_branch)
    if s_ii == 0:
        raise MeasurementError("sweep does not move the branch current")
    s_iv = sum((i_branch[k] - mean_i) * (x[k] - mean_v) for k in range(count))
    return s_iv / s_ii


def trim_bit_table(bit: int) -> tuple[tuple[int, int], ...]:
    """``(code, value)`` breakpoints of a linear decode of trim bit ``bit``.

    The line through them equals the bit at every integer code 0..31 and
    each ramp lies strictly between two adjacent codes, so it is flat at
    every code. A ``floor(v(code) / 2**k)`` decode is not: it is a step in
    a solved node voltage, and ngspice's operating-point homotopy can settle
    with the source a hair under its value (16 - 1.6e-11 V), which read as
    the next code down at 24 of the 135 points of the first ATTACH grid.
    """
    high = 1 << bit
    edges = {0, CODE_MAX} | {n for k in range(1, CODE_MAX + 2) for n in (k * high - 1, k * high) if 0 <= n <= CODE_MAX}
    return tuple(sorted((code, (code >> bit) & 1) for code in edges))


def trim_bit_expression(bit: int) -> str:
    """The bench's behavioural source for trim bit ``bit`` of node ``code``."""
    table = ", ".join(f"{code}, {value}" for code, value in trim_bit_table(bit))
    return f"vdd_lv*pwl(v(code), {table})"


def table_value(table, code: float) -> float:
    """Linear interpolation of ``table`` with constant ends (ngspice ``pwl``)."""
    if code <= table[0][0]:
        return float(table[0][1])
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if code <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (code - x0) / (x1 - x0)
    return float(table[-1][1])


def reached_code(vgs, rail_v: float) -> int:
    """The trim setting the switches reached over one sweep.

    ``vgs`` holds the gate-source voltage of switch 4 down to switch 0 at
    every sweep point. A bit is set when its switch is on throughout
    (gate-source below ``-rail_v / 2`` everywhere) and clear when it is off
    throughout; a switch that changes state over the sweep is not a setting
    and is refused.
    """
    code = 0
    for bit, column in enumerate(reversed(vgs)):
        if not column:
            raise MeasurementError("trim switch gate drives are missing from the sweep")
        if max(column) < -0.5 * rail_v:
            code |= 1 << bit
        elif not min(column) > -0.5 * rail_v:
            raise MeasurementError(f"trim switch {bit} is neither on nor off over the sweep")
    return code


def attach_time_us(t_ns, dp_v, t_en_ns: float, level_v: float = 2.0) -> float:
    """Microseconds from ``t_en_ns`` until D+ first reaches ``level_v``."""
    start = 0
    while start < len(t_ns) and t_ns[start] < t_en_ns:
        start += 1
    if start >= len(t_ns):
        raise MeasurementError("attach transient ends before the enable edge")
    if dp_v[start] >= level_v:
        raise MeasurementError("D+ is not low when the pull-up is enabled")
    for index in range(start, len(dp_v) - 1):
        if dp_v[index] < level_v <= dp_v[index + 1]:
            frac = (level_v - dp_v[index]) / (dp_v[index + 1] - dp_v[index])
            return (t_ns[index] + frac * (t_ns[index + 1] - t_ns[index]) - t_en_ns) / 1000.0
    raise MeasurementError(f"D+ never reaches {level_v:g} V after the enable edge")


@dataclass(frozen=True)
class Calibration:
    """What the calibration sweep of one die found."""

    code: int
    current_a: float
    min_step_a: float
    i_min_a: float
    i_max_a: float

    @property
    def monotonic(self) -> bool:
        return self.min_step_a > 0.0


def min_code_step(currents) -> float:
    """Smallest current change between adjacent codes (negative if the
    current ever falls as the code rises)."""
    if len(currents) < 2:
        raise MeasurementError("calibration sweep needs at least two codes")
    return min(b - a for a, b in zip(currents, currents[1:]))


def select_code(currents, target_a: float = CAL_VDD33_V / R_NOMINAL_OHMS) -> Calibration:
    """The declared selection: the code whose branch current at D+ = 0 V is
    nearest the nominal 1.5 kOhm current; a tie takes the lower code.

    ``currents[k]`` is the current at code ``k`` for every code 0..31.
    """
    if len(currents) != CODE_MAX + 1:
        raise MeasurementError(f"calibration sweep needs all {CODE_MAX + 1} codes, got {len(currents)}")
    if not all(math.isfinite(value) for value in currents):
        raise MeasurementError("calibration sweep has a nonfinite current")
    code = min(range(CODE_MAX + 1), key=lambda k: (abs(currents[k] - target_a), k))
    return Calibration(code, currents[code], min_code_step(currents), min(currents), max(currents))


def die_verdict(margins) -> bool:
    """A die passes only if every one of its operating points passes.

    ``margins`` are the per-point envelope margins of one die with its held
    code; an empty list is not a verdict and is refused.
    """
    if not margins:
        raise MeasurementError("a die needs at least one operating point")
    return all(math.isfinite(value) and value >= 0.0 for value in margins)


def single_code_verdict(margin_by_point: dict[str, dict[int, float]]) -> dict:
    """Fixed-trim qualification over a die's operating points and codes.

    ``margin_by_point[point][code]`` is the envelope margin of ``code`` at
    ``point``. The result carries ``held`` (whether at least one code passes
    every point, and which), and ``per_point_best`` (the best code at each
    point). A die whose best code differs per temperature has no single
    passing code and must fail, however good each per-point best code is.
    """
    if not margin_by_point:
        raise MeasurementError("a die needs at least one operating point")
    points = list(margin_by_point)
    common = set(margin_by_point[points[0]])
    for point in points[1:]:
        common &= set(margin_by_point[point])
    passing = sorted(
        code for code in common
        if all(margin_by_point[point][code] >= 0.0 for point in points)
    )
    return {
        "held": bool(passing),
        "code": passing[0] if passing else None,
        "per_point_best": {
            point: max(margin_by_point[point], key=lambda c: (margin_by_point[point][c], -c))
            for point in points
        },
    }

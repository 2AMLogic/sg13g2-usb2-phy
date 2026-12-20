"""Conservative specification-stage timing envelope; no PHY RTL is exercised."""

from itertools import product

WIRE_RATES_MHZ = (11.970, 12.000, 12.030)
CLOCK_RATES_MHZ = (47.88, 48.00, 48.12)
PERIOD_ERROR_NS = 0.25
WIRE_JITTER_NS = 18.5


def minimum_margins(center_phase, falling_edge=False):
    """Return the remaining early and late margins over a seven-bit run.

    R0 is the first rising edge after the observed transition. Its phase
    uncertainty is [0, Tref + 0.25 ns]. The capture is at rising edge
    R[4*j + center_phase], or the following falling edge. Extrema of each
    timing expression are at the ends of the phase, rate, interval-error and
    duty-cycle ranges. The wire allowance conservatively uses the full
    consecutive jitter limit even when the paired limit is tighter.
    """
    early_margin = float("inf")
    late_margin = float("inf")
    for wire_rate, clock_rate, bit_index in product(
        WIRE_RATES_MHZ, CLOCK_RATES_MHZ, range(7)
    ):
        bit_period = 1000 / wire_rate
        clock_period = 1000 / clock_rate
        interval_error = (0.0, 1.0, 0.5)[min(bit_index, 2)]
        displacement = interval_error + center_phase * PERIOD_ERROR_NS
        drift = (bit_index + 0.5) * (4 * clock_period - bit_period)
        nominal_error = (center_phase - 2) * clock_period + drift
        earliest = nominal_error - displacement
        latest = nominal_error + displacement + clock_period + PERIOD_ERROR_NS
        if falling_edge:
            earliest += 0.45 * (clock_period - PERIOD_ERROR_NS)
            latest += 0.55 * (clock_period + PERIOD_ERROR_NS)

        eye_half_width = bit_period / 2 - WIRE_JITTER_NS
        early_margin = min(early_margin, eye_half_width + earliest)
        late_margin = min(late_margin, eye_half_width - latest)
    return early_margin, late_margin


def main():
    cases = (
        ("Rising phase 2 (pinned candidate)", 2, False),
        ("Rising phase 1 (earlier integer phase)", 1, False),
        ("Falling phase 1 (revised capture)", 1, True),
    )
    results = []
    for label, center_phase, falling_edge in cases:
        early, late = minimum_margins(center_phase, falling_edge)
        results.append((early, late))
        print(f"{label}: early {early:+.3f} ns, late {late:+.3f} ns")

    # Negative controls: neither integer rising phase establishes a positive
    # guarantee at both boundaries. The proposed half-cycle shift must do so.
    assert results[0][1] < 0
    assert results[1][0] < 0
    assert min(results[2]) > 0
    print("PASS: phase-budget feasibility (implementation evidence pending)")


if __name__ == "__main__":
    main()

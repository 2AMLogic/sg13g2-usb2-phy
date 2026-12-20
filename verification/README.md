# verification

Use this directory for cocotb testbenches and standalone analytical checks.
Recorded results are append-only evidence.

Run the [4× receiver phase-budget check](check_cdr_phase_budget.py) from the
repository root with `python3 verification/check_cdr_phase_budget.py`. It
calculates early and late capture margins for the proposed clock and wire
envelopes. RTL qualification requires the integrated testbenches specified in
the [target specification](../spec/target-spec.md#qualification-and-evidence).

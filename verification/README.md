# verification

Use this directory for cocotb testbenches and standalone analytical checks.
Recorded results are append-only evidence.

Run the [4× receiver phase-budget check](check_cdr_phase_budget.py) from the
repository root with `python3 verification/check_cdr_phase_budget.py`. It
calculates early and late capture margins for the proposed clock and wire
envelopes. RTL qualification requires the integrated testbenches specified in
the [target specification](../spec/target-spec.md#qualification-and-evidence).

## Integrated smoke bench

`tb_sg13g2_usb_utmi_phy_smoke.v` is the nominal 48 MHz Icarus bench for the
integrated digital partition, [`rtl/sg13g2_usb_utmi_phy.v`](../rtl/README.md).
It drives one UTMI TX packet, three RX wire packets generated from real delays
at three start phases, and the suspend, bus-reset and attach controls, and it
checks the falling-edge capture schedule against the wire. Replay from the
repository root with Icarus Verilog 13.0:

```
make -C verification smoke
```

The bench exits nonzero on any failed check. [`../.github/workflows/smoke.yml`](../.github/workflows/smoke.yml)
runs it on every pull request. Its scope is nominal rates and zero receiver
skew; the rate, jitter, duty-cycle and response-turnaround regression is a
separate deliverable.

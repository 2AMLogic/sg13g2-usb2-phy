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

## Recorded runs

**2026-12-20, stuffing count at SYNC ([issue #21](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/21)).**
`make -C verification smoke` on Icarus Verilog 13.0 passes 8,172 checks with
the stuffer and destuffer opening the count on the final SYNC one
([DR-0005](../spec/decision-records/DR-0005-sync-stuffing-count-divergence.md)),
and fails 14 of them on the pinned modules.

The cocotb benches are not on this branch yet. They were exported from
[PR #17](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/17) at `4f82578`
into a scratch checkout, the two changed RTL files were overlaid, and
`make -C verification cocotb` ran on Icarus Verilog 13.0 with cocotb 2.0.1.
The make exited 2. `build/results-*.xml` scored:

| Module | Pinned modules | With this change |
|---|---|---|
| `test_usb_utmi_phy` | 11 of 18 tests | 13 of 18 tests |
| `test_usb_rx_clock_tolerance` | 4 of 6 tests | 6 of 6 tests |
| Clock-tolerance matrix | 72 of 216 cases, every `ones` case `corrupt_byte` | 216 of 216 cases |

`test_loopback_leading_ones_counts_final_sync_one`,
`test_rx_leading_ones_counts_final_sync_one` and
`test_loopback_trailing_run_of_six_ones_is_flushed` pass with this change.
On the pinned modules the first reported six K cells then three J cells
after SYNC, and the second delivered `0xDF`. The five remaining failures are
the IF-BYTE abort-window checks owned by
[#22](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/22): `no active
clock with RxError`, with the first error and the fall of `RxActive` on the
same clock (110, 110, 118, 66,718 and 206). This change leaves them as they
were, and each is followed by a clean recovery packet.

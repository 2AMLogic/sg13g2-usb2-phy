# DR-0004 — Reuse divergence for the adapted cocotb benches

Status: RATIFIED on merge

**Decision requested.** Record, under the workspace reuse policy, that this repository keeps adapted copies of three verification files from `2AMLogic/gf180-usb2-phy` at `f47c6a04754112e1411bd291d5d1a2dcc73795af`: `verification/test_usb_utmi_phy.py`, `verification/test_usb_rx_clock_tolerance.py` and `verification/cocotb_helpers.py`. The copies exercise the pinned 48 MHz SG13G2 UTMI top, [`rtl/sg13g2_usb_utmi_phy.v`](../../rtl/README.md), which issue #7 delivered. This record changes no specification row or bound. It is the reuse decision for the packet and clock-offset regression ([issue #8](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/8)).

**Ratification.** This process record requires an independent EE review of the carrying pull request's head, followed by operator ratification and a green `2am/ratification` check on that head. The decision takes effect when that pull request merges. [Repository ratification procedure](../../CLAUDE.md)

## Why a divergence

The RTL also reuses pinned sibling modules, with divergences for the [RX framer](DR-0003-reference-clock-eop-divergence.md), [sampler](DR-0002-falling-edge-sampler-divergence.md), and [stuffing modules](DR-0005-sync-stuffing-divergence.md). The directed cases and independent host model already exist upstream.

| Fact | Evidence |
|---|---|
| GF180's top-level bench provides the directed packet cases: SYNC, EOP, six-ones flush, back-to-back and missing-stuffed-bit frames, with the wire expectations derived from an independent bit-level model. | [`verification/test_usb_utmi_phy.py` at `f47c6a04`](https://github.com/2AMLogic/gf180-usb2-phy/blob/f47c6a04754112e1411bd291d5d1a2dcc73795af/verification/test_usb_utmi_phy.py) |
| GF180's clock-tolerance bench provides an independently timed host with absolute-deadline picosecond scheduling, both ±2500 ppm offsets and the scoreboard. | [`verification/test_usb_rx_clock_tolerance.py` at `f47c6a04`](https://github.com/2AMLogic/gf180-usb2-phy/blob/f47c6a04754112e1411bd291d5d1a2dcc73795af/verification/test_usb_rx_clock_tolerance.py) |
| That bench drives GF180's 12 MHz bit-time top, whose receiver takes one sample per clock and whose port list, reset contract and error semantics differ from this top. | GF180 `rtl/usb_utmi_phy.v` at `f47c6a04`; this repository's [RTL notes](../../rtl/README.md) |
| No upstream revision targets the SG13G2 integration. The upstream `main` at `f47c6a04` (2026-12-19) is the pin. | Upstream history, read 2026-12-20. |

The workspace `REUSE.md` allows a vendored file to diverge only with a decision record in this repository named on its `reuse.lock.json` entry. This is that record.

## What diverges

| Aspect | Upstream at `f47c6a04` | This repository |
|---|---|---|
| Device under test | `rtl/usb_utmi_phy.v`, 12 MHz bit-time interface clock, one bit per clock | `rtl/sg13g2_usb_utmi_phy.v`, one 48 MHz reference, four clocks per bit, falling-edge capture |
| Clock period | 83334 ps (`CLK_PERIOD_PS` in `cocotb_helpers.py`) | 20834 ps DUT reference. The packet bench uses four DUT cycles per bit (83336 ps). The clock bench derives host bit periods from nominal 12 Mb/s. |
| Receiver and driver ports | `rxdp`/`rxdm`; `txdp`/`txdm`/`txoe` | `rx_diff`/`rx_dp`/`rx_dm`; `tx_en`/`tx_dp`/`tx_dm`, released to idle J when `tx_en` is low |
| Reset and link inputs | UTMI `Reset`, `OpMode`, `TermSelect`, `XcvrSelect`, `SuspendM`, `trim` | The helper drives `rst_n` and `attach_req`. |
| Control outputs | `pu_en` | The PHY drives `rpu_en` and `suspend_en`. During reset release the helper waits for both `rpu_en` and `TxReady` to read high. |
| Wire stimulus | One cell per clock | Four clocks per cell in the packet bench; absolute-deadline host in the clock bench |
| Stuffing at SYNC | Both benches start a new count at the first payload bit. | Both include the final SYNC one per FS-CODEC. An initial `0xFF` requires a stuffed zero after five payload ones. |
| Abort and recovery | `RxError` pulses during active reception | Each stuffing and babble control requires at least one sampling edge with `RxActive` and `RxError` high together (IF-BYTE), packet termination, and exact bytes with clear error on the following clean packet. |
| Clock grid | Recorded for characterization | Every case at 11.970, 12.000 and 12.030 Mb/s must pass with the DUT fixed at nominal 48 MHz (20834 ps period). At each host rate the first SYNC transition is swept across eight phases of one DUT clock period. |
| Cases removed | UTMI `Reset` injection, raw `OpMode`, `pu_en`, `trim`, pin inertness | No such port or behaviour on this top |
| Cases added | — | PID round trip, a corrupted stuffed bit, overlong and missing-EOP controls with recovery |

`verification/usb_bit_model.py` is vendored unmodified: it is pure Python with no clock, port or timing assumption.

## Consequences

- `reuse.lock.json` carries the upstream SHA-256 of each entry and names this record under `diverged` for the three adapted files.
- The consumer re-pins to a shared bench revision when one supports the 48 MHz integration and removes this record's divergence entries at that time. Until then the benches are maintained here.
- The framing tests and the 216-case sweep establish digital behavior at three host rates and eight phases with one nominal DUT reference clock. Qualification of the [IF-CLK and FS-CDR envelope](../target-spec.md#qualification-and-evidence) still requires independent DUT clocks at 47.88 and 48.12 MHz, completing all nine source/DUT mean-rate combinations including opposing frequency extremes (approximately 5000 ppm relative error), plus the specified wire jitter and clock duty-cycle and displacement limits. Electrical qualification requires separate pad-level jitter, skew and turnaround measurements.

## Evidence

The benches run under Icarus Verilog and cocotb 2.0.1 in [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) and replay locally with `make -C verification cocotb` ([`verification/README.md`](../../verification/README.md)). The packet bench checks the TX wire cell for cell against the independent model, loops it back through the receiver, and drives the stuffing and babble controls from the model. The clock bench checks the accepted bytes, the `RxActive`/`RxValid` handshake and packet status against a host whose edge deadlines are computed in exact rational arithmetic.

**Before the RTL repairs (`fddeb327`).** TX inserted the first stuffed transition one cell late, and RX delivered `0xDF` for a correctly stuffed initial `0xFF`. In all five abort controls, the first error coincided with the first inactive clock. [FS-CODEC finding #21](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/21) · [IF-BYTE finding #22](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/22)

**After the repairs (`23e5ba6`).** TX inserted the transition after five payload ones, and RX delivered `0xFF` from the literal five-K, four-J post-SYNC wire vector described in [DR-0005](DR-0005-sync-stuffing-divergence.md#verification). All five abort controls sampled `RxError` during the affected packet and received the next clean packet. All 18 packet tests, six clock tests and 216 matrix cases passed. [Recorded runs](../../verification/README.md#recorded-runs)

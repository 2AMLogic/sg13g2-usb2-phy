# DR-0004 — Reuse divergence for the adapted cocotb benches

Status: proposed for approval in the pull request that carries it

**Decision requested.** Record, under the workspace reuse policy, that this repository keeps adapted copies of three verification files from `2AMLogic/gf180-usb2-phy` at `f47c6a04754112e1411bd291d5d1a2dcc73795af`: `verification/test_usb_utmi_phy.py`, `verification/test_usb_rx_clock_tolerance.py` and `verification/cocotb_helpers.py`. The copies exercise the pinned 48 MHz SG13G2 UTMI top, [`rtl/sg13g2_usb_utmi_phy.v`](../../rtl/README.md), which issue #7 delivered. This record changes no specification row or bound. It is the reuse decision for the packet and clock-offset regression ([issue #8](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/8)).

**Approval disposition.** Approval of the carrying pull request must cover the bench divergences described here before they are selected on `main`. The PR verdict records that approval.

## Why a divergence

The four canonical codec modules, the TX framer and the line-state module are vendored unmodified; the RX framer and the bit sampler have separate divergences under [DR-0003](DR-0003-reference-clock-eop-divergence.md) and [DR-0002](DR-0002-falling-edge-sampler-divergence.md). The benches are reused for the same reason as the RTL: a block is designed once, and the directed cases and the independent host model already exist upstream.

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
| Clock period | 83334 ps (`CLK_PERIOD_PS` in `cocotb_helpers.py`) | 20834 ps; the bit period is four clock periods, 83336 ps |
| Receiver and driver ports | `rxdp`/`rxdm`; `txdp`/`txdm`/`txoe` | `rx_diff`/`rx_dp`/`rx_dm`; `tx_en`/`tx_dp`/`tx_dm`, released to idle J when `tx_en` is low |
| Reset and link inputs | UTMI `Reset`, `OpMode`, `TermSelect`, `XcvrSelect`, `SuspendM`, `trim`, `pu_en` | `rst_n`, `attach_req`, `rpu_en`, `suspend_en`; a shared `reset` helper waits for `TxReady` |
| Wire stimulus | One cell per clock | Four clocks per cell in the packet bench; absolute-deadline host in the clock bench |
| Error semantics | `RxError` pulses during active reception | `RxError` rises with the abort and is held to the next start of packet; a stuff violation or the missing-EOP watchdog ends `RxActive` at once |
| Clock grid | Recorded, not asserted | Asserted: every case at 0, +2500 and −2500 ppm must pass |
| Cases removed | UTMI `Reset` injection, raw `OpMode`, `pu_en`, `trim`, pin inertness | No such port or behaviour on this top |
| Cases added | — | PID round trip, a corrupted stuffed bit, overlong and missing-EOP controls with recovery |

`verification/usb_bit_model.py` is vendored unmodified: it is pure Python with no clock, port or timing assumption.

## Consequences

- `reuse.lock.json` carries the upstream SHA-256 of each entry and names this record under `diverged` for the three adapted files.
- The consumer re-pins to a shared bench revision when one supports the 48 MHz integration and removes this record's divergence entries at that time. Until then the benches are maintained here.
- The benches remain PDK-independent. The analog transceiver, the pad-level receiver skew seam and the IF-BYTE `RxError` window are not exercised by these benches.

## Evidence

The benches run under Icarus Verilog 13.0 and cocotb 2.0.1 in [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) and replay locally with `make -C verification cocotb` ([`verification/README.md`](../../verification/README.md)). The packet bench checks the TX wire cell for cell against the independent model, loops it back through the receiver, and drives the stuffing and babble controls from the model rather than from the transmitter. The clock bench scores every byte and the packet status against a host whose edges are scheduled in exact rational arithmetic.

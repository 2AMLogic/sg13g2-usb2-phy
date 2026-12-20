# DR-0002 — Reuse divergence for the falling-edge bit sampler

Status: proposed

**Decision requested.** Record, under the workspace reuse policy, that this repository keeps a diverged copy of `rtl/usb_bit_sync.v` from `2AMLogic/sky130-usb2-phy` at `ef284b24ec15caae163c05d7c2505a583d0b526c`. The copy implements the falling-edge capture schedule of the [target specification](../target-spec.md) (IF-CLK, FS-CDR, "4× sampling architecture"). This record changes no specification row or bound. It is the reuse decision for the [reuse implementation issue](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/7).

## Why a divergence

The four canonical codec modules and the framing, line-state and timing modules are vendored unmodified. The sampler is the one shared block this design cannot take as it stands.

| Fact | Evidence |
|---|---|
| The specification requires rising-edge transition detection and falling-edge data capture, four samples per bit. | [Target specification](../target-spec.md), rows IF-CLK and FS-CDR. |
| The rising-edge ratio-4 schedules fail the analytical budget: −1.781 ns late at center phase 2 and −0.969 ns early at phase 1. The falling-edge capture leaves +8.270 ns early and +7.730 ns late before the unallocated uncertainties. | `python3 verification/check_cdr_phase_budget.py` |
| The pinned upstream sampler clocks its three blocks on `posedge clk_144` at a ratio of 12, and its `OVERSAMPLE_RATIO` and `CENTER_PHASE` parameters only select a rising-edge sample. | [`rtl/usb_bit_sync.v` at `ef284b24`](https://github.com/2AMLogic/sky130-usb2-phy/blob/ef284b24ec15caae163c05d7c2505a583d0b526c/rtl/usb_bit_sync.v) |
| No later shared revision provides the schedule. The file has one revision in the upstream history, `23776163`, and the upstream `main` at `e85d4480cbac67937c92fbb0137a6ebf8f2aa7e1` (2026-12-20) has the same `rtl/` tree as the pin. | Upstream history, read 2026-12-20. |
| The requirement has been filed on the sibling. | [sky130-usb2-phy #841](https://github.com/2AMLogic/sky130-usb2-phy/issues/841) |

The workspace `REUSE.md` allows a vendored file to diverge only with a decision record in this repository named on its `reuse.lock.json` entry. This is that record.

## What diverges

| Aspect | Upstream at `ef284b24` | This repository |
|---|---|---|
| Clock and reset names | `clk_144`, `rst_144_n` | `clk`, `rst_n`, the single 48 MHz reference |
| Parameters | `OVERSAMPLE_RATIO = 12`, `CENTER_PHASE = 6` | `OVERSAMPLE_RATIO = 4`, `MAX_RUN_BITS = 7` |
| Input synchronizers | One two-flop stage on the rising edge | One two-flop stage on each edge |
| Capture | `dp_sync` at the rising edge `CENTER_PHASE` cycles after an edge | The falling-edge sample after rising edge `R0 + 4j + 1` for bit `j`, with `R0` the first rising edge that captures the transition |
| Schedule | A free-running phase counter, re-anchored on every `dp` transition | An index-relative schedule selected by the synchronized transition decision, re-anchored on any line change and stopped after seven captures |
| Transition detect | Change of `dp` only | Change of `dp` or `dm`, so entry into and exit from SE0 re-anchors as well |
| Outputs | `dp_sync`, `dm_sync`, `bit_strobe`, `bit_level`, `bit_is_jk`, `edge_detect` | The same six, plus `sample_dp`, `sample_dm` (the captured pair, for end-of-packet detection), `anchor_index` and `capture_index` |

The reset values, the meaning of `bit_strobe`, `bit_level` and `bit_is_jk`, the `edge_detect` pulse and the module name are unchanged, so the downstream `usb_nrzi_decoder` sees the same interface.

## Consequences

- `reuse.lock.json` carries the upstream SHA-256 for the entry and names this record under `diverged`. The seven other vendored files match their stamps.
- The consumer re-pins to a shared sampler revision when one lands upstream and removes this record's divergence entry at that time. Until then the sampler is maintained here and the capture schedule is verified here.
- The sampler remains PDK-independent. The SG13G2-specific work — receiver input qualification, the reset synchronizer, the clock and port adapters — stays in `rtl/sg13g2_usb_utmi_phy.v` and `rtl/sg13g2_usb_tx_serializer.v` and is not part of this divergence.

## Evidence

The [Icarus smoke bench](../../verification/tb_sg13g2_usb_utmi_phy_smoke.v) drives the integrated top with a wire packet generated from real delays. It checks that each strobe's sample equals the line at the falling edge after rising edge `capture_index`, that `capture_index` is `4j` past `anchor_index` for `j = 0…6`, that `anchor_index − 1` is the first rising edge after the wire transition, and that every cell of the packet is captured exactly once, at three start phases within a bit. These are nominal-rate results. The rate, jitter and duty-cycle sweeps, and the mapped capture timing against the residual margins, belong to the protocol regression and synthesis issues.

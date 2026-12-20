# DR-0005 — Reuse divergence for the stuffing count at SYNC

Status: proposed for approval in [PR #25](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/25)

Keep diverged copies of `rtl/usb_bit_stuffer.v` and `rtl/usb_bit_destuffer.v` from [Sky130 at `ef284b24`](https://github.com/2AMLogic/sky130-usb2-phy/blob/ef284b24ec15caae163c05d7c2505a583d0b526c/rtl/usb_bit_stuffer.v). Both open each packet's consecutive-ones count at zero after SYNC. The [FS-CODEC](../target-spec.md) row requires bit-exact TX/RX vectors with the final SYNC one in the stuffing count. For a first `0xFF` byte the pinned modules put the stuffed zero after six payload ones, six K cells then three J cells after SYNC where five K then four J are required, and the receiver delivers `0xDF` for the required wire ([issue #21](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/21)).

**Decision requested.** Record, under the workspace reuse policy, that this repository keeps these two files diverged. This record changes no specification row or bound. It is the reuse decision for the [stuffing count issue](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/21).

**Approval disposition.** Approval of PR #25 must cover the divergence described here before it is selected on `main`. The PR verdict records that approval.

## Why a divergence

| Fact | Evidence |
|---|---|
| FS-CODEC counts the final SYNC one in the stuffing count. | [Target specification](../target-spec.md), row FS-CODEC. |
| The pinned stuffer resets its run to the first payload bit's value on `sof`. The pinned destuffer holds its run at zero while disabled. | `rtl/usb_bit_stuffer.v`, `rtl/usb_bit_destuffer.v` at `ef284b24` |
| The upstream golden model opens the count at zero, so the upstream benches pass the pinned modules. | `verification/usbfs/stuffing.py` at `ef284b24` |
| No later shared revision corrects this. Upstream `main` at `ff94564e` (2026-12-20) has the same bytes as the pin for the stuffer, the destuffer and both framers. | Upstream history, read 2026-12-20. |
| The requirement has been filed on the sibling. | [sky130-usb2-phy #846](https://github.com/2AMLogic/sky130-usb2-phy/issues/846) |

The workspace `REUSE.md` allows a vendored file to diverge only with a decision record in this repository named on its `reuse.lock.json` entry. This is that record.

## What diverges

| Aspect | Upstream at `ef284b24` | This repository |
|---|---|---|
| TX, `sof` pulse | `run <= bit_in ? 1 : 0` | `run <= bit_in ? 2 : 0`: the final SYNC one opens the count and the first payload bit continues it |
| RX, start of packet | `ones_run` stays at zero until the first enabled bit | `enable` rising, which is the framer's SYNC lock, loads `ones_run` with one. A bit strobed on the lock edge counts from one as well. |
| Everything else | Ports, module names, bypass, `stuff_pending_after`, stuffed-zero removal, the seventh-one violation and the transparent pass-through while disabled | Unchanged |

Idle and intervening packets still contribute nothing: each counter is held at zero while a packet is not in progress and reopened only at each start of packet.

## Consequences

- `reuse.lock.json` keeps the upstream SHA-256 for both entries and names this record under `diverged`.
- The consumer re-pins to a shared codec revision when one lands upstream and removes the two divergence entries at that time.
- The TX framer, the RX framer and the SG13G2 integration layer are unchanged by this record. The RX framer keeps its separate divergence under [DR-0003](DR-0003-reference-clock-eop-divergence.md).

## Evidence

The [Icarus smoke bench](../../verification/tb_sg13g2_usb_utmi_phy_smoke.v) opens both of its independent wire models on the final SYNC one. It checks a first `0xFF` byte as five K cells then four J cells on TX and on a literally driven RX vector, a final run of six ones with its stuffed zero before EOP, and a sixth K cell after SYNC as a stuff violation followed by a clean recovery packet. On the pinned modules those checks fail; on this change the bench passes. The cocotb packet and clock-tolerance benches of [PR #17](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/17) replayed against this change pass both leading-ones tests and all 216 clock cases. Figures are in the [replay record](../../verification/README.md).

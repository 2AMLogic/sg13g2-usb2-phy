# DR-0003 — Reuse divergence for reference-clock EOP detection

Status: proposed for approval in [PR #13](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/13)

Keep a diverged copy of `rtl/usb_rx_framer.v` from [Sky130 at `ef284b24`](https://github.com/2AMLogic/sky130-usb2-phy/blob/ef284b24ec15caae163c05d7c2505a583d0b526c/rtl/usb_rx_framer.v). Its recovered-bit EOP detector waits for two SE0 strobes followed by J. At 48 MHz, a legal 82 ns SE0 can contain only one recovered bit strobe. [PR #13's review](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/13#issuecomment-7881221581) reproduced a receive error and watchdog termination with an 83.333 ns SE0.

The framer uses the live rising-edge synchronized line for EOP, bus reset and idle timing. EOP requires at least three consecutive 48 MHz SE0 samples followed immediately by J while a packet is active. With the allowed period range, an 82 ns SE0 spans at least three rising edges at any phase and a 14 ns crossover transient spans at most one. SYNC and payload decoding still use the falling-edge data path. The existing SE0 counter supplies the duration, and the bit-strobe input is removed from the framer.

The smoke test checks 82 ns SE0 at three phases, a 14 ns transient at a K-to-J crossover and completion within the [FS-FRAME](../target-spec.md) allocation. The lock retains the upstream file hash. Re-pin when a shared framer revision supports receive EOP qualification at the reference-clock rate. The upstream sampler request leaves this integration to the consumer. [Sky130 issue #841](https://github.com/2AMLogic/sky130-usb2-phy/issues/841)

Approval of PR #13 must cover this decision. The PR verdict records the disposition.

## 2026-12-25: J may follow the SE0 run by up to one bit time ([issue #56](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/56))

Status: proposed, in the pull request for issue #56. This supersedes "followed immediately by J" above. The SE0 qualification of three samples is unchanged. No specification row or bound changes.

The top-level receiver qualification selects `rx_diff` again as soon as `rx_dp` and `rx_dm` differ. At the EOP's SE0→J a differential receiver that rises after `rx_dp` therefore shows K first, and the immediate-J rule missed the EOP. The level of `rx_diff` during SE0 is undefined, and the recorded receiver delays put it behind the single-ended pair.

The framer now accepts J up to four 48 MHz samples (one bit time) after the first sample that follows a qualified SE0 run, while a packet is active. An SE0 shorter than three samples opens no window. The K can reach the data path as one extra bit after the last byte. It completes no byte.

Alternatives not taken:

- **A delay requirement on the differential receiver.** The recorded differential delays exceed the single-ended ones, and the bench failed from 1 ns of skew, so the requirement would exclude the receiver as recorded.
- **Holding the single-ended selection after SE0 in the top.** The hold would be set from synchronized samples. With an 82 ns SE0 the pads can leave SE0 before it takes effect.


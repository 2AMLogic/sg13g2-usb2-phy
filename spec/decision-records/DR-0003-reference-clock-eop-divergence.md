# DR-0003 — Reuse divergence for reference-clock EOP detection

Status: proposed for approval in [PR #13](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/13)

Keep a diverged copy of `rtl/usb_rx_framer.v` from [Sky130 at `ef284b24`](https://github.com/2AMLogic/sky130-usb2-phy/blob/ef284b24ec15caae163c05d7c2505a583d0b526c/rtl/usb_rx_framer.v). Its recovered-bit EOP detector waits for two SE0 strobes followed by J. At 48 MHz, a legal 82 ns SE0 can contain only one recovered bit strobe. [PR #13's review](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/13#issuecomment-7881221581) reproduced a receive error and watchdog termination with an 83.333 ns SE0.

The framer uses the live rising-edge synchronized line for EOP, bus reset and idle timing. EOP requires at least three consecutive 48 MHz SE0 samples followed immediately by J while a packet is active. With the allowed period range, an 82 ns SE0 spans at least three rising edges at any phase and a 14 ns crossover transient spans at most one. SYNC and payload decoding still use the falling-edge data path. The existing SE0 counter supplies the duration, and the bit-strobe input is removed from the framer.

The smoke test checks 82 ns SE0 at three phases, a 14 ns transient at a K-to-J crossover and completion within the [FS-FRAME](../target-spec.md) allocation. The lock retains the upstream file hash. Re-pin when a shared framer revision supports receive EOP qualification at the reference-clock rate. The upstream sampler request leaves this integration to the consumer. [Sky130 issue #841](https://github.com/2AMLogic/sky130-usb2-phy/issues/841)

Approval of PR #13 must cover this decision. The PR verdict records the disposition.

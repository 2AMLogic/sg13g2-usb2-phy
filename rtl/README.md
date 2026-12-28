# rtl

Verilog sources for the SG13G2 Full-Speed digital partition: PDK-independent
USB protocol RTL vendored by immutable reference under `common/`, and the
SG13G2 integration layer beside it. The partition implements the digital side
of the [target specification](../spec/target-spec.md) pins and ownership
table: UTMI-style byte interface, line-state reporting, receiver input
qualification, driver and analog controls.

## Top and interfaces

`sg13g2_usb_utmi_phy` in `sg13g2_usb_utmi_phy.v` is the SG13G2-facing top and
the only module an integrator, a synthesis flow or a bench instantiates. All
ports are 1.2 V logic on one clock domain, `clk_48m`.

| Specification row | Port | Direction | Contract |
|---|---|---|---|
| IF-CLK | `clk_48m`, `rst_n` | in | 48 MHz reference. `rst_n` asserts low asynchronously; the top releases it synchronously to the rising edge. TX and the pull-up request stay off in reset. |
| IF-BYTE | `TxValid`, `TxReady`, `DataOut[7:0]` | in, out, in | A byte is accepted on the rising edge with `TxValid` and `TxReady` high. The first byte requires an awake PHY and synchronized idle J sampled after hardware reset, no packet being received, and four clocks since reception last ended (the response guard of FS-FRAME). `TxReady` is low while the register is full, while `RxActive` is high with no packet in flight (the PHY's own packet, seen by its receiver, keeps its bytes flowing), and from `bus_reset` until the aborted packet's framer is back in idle. A sampled low `TxValid` ends the packet and holds off the next byte until the framer releases the bus. |
| IF-BYTE | `RxValid`, `DataIn[7:0]`, `RxActive`, `RxError` | out | One byte per rising edge with `RxValid` and `RxActive` high. After a bit-stuff or missing-EOP abort, `RxActive` stays high for one controller sampling edge with `RxError` high. `RxError` clears at the next start of packet. |
| IF-STATE | `LineState[1:0]` | out | `{D-, D+}` of the synchronized line: 00 SE0, 01 J, 10 K, 11 SE1. While suspended it reports the synchronized single-ended receiver pair, because the differential receiver bias is off. |
| IF-STATE | `bus_reset`, `suspended` | out | `bus_reset` after more than 2.5 µs of continuous SE0. On the same edge the driver releases and the packet in flight is dropped: no byte is accepted and nothing is driven until the framer is back in idle and `bus_reset` is low (BUS-RESET). `suspended` while the suspend latch is set. |
| IF-RX | `rx_diff`, `rx_dp`, `rx_dm` | in | Translated receiver outputs, asynchronous. `rx_diff` supplies the data level; `rx_dp` and `rx_dm` qualify SE0 and SE1, where `rx_diff` is ignored. |
| IF-TX | `tx_en`, `tx_dp`, `tx_dm` | out | With `tx_en` high, drive J = (1,0), K = (0,1), SE0 = (0,0). With `tx_en` low, release. SE1 is never driven. |
| IF-CTRL | `rpu_en`, `suspend_en` | out | `rpu_en` follows `attach_req`. `suspend_en` disables TX and the active receiver bias; the single-ended inputs stay watched for resume K or reset SE0. |
| project | `attach_req` | in | The integrator's VBUS-qualified attach request. The pin table has no input for it yet; see the gaps below. |

Parameters `RESET_DETECT_CYCLES` (120), `SUSPEND_DETECT_CYCLES` (144 000) and
`MAX_PACKET_CYCLES` (66 667) are thresholds in 48 MHz cycles for bus reset
(2.5 µs), suspend (3 ms) and the missing-EOP watchdog (1.39 ms).
`RESPONSE_GUARD_CYCLES` (4), a `localparam` of the top that cannot be
overridden at instantiation, is the response guard: clocks after reception
ends before the next packet's first byte can be accepted. The wire's EOP
SE0→J precedes the cycle `rx_active` falls by two or three clocks, so the
outgoing SOP lands at least nine clocks, 2.25 bit times, after that edge
where FS-FRAME requires two, and an immediate offer reaches SOP within nine
clocks of the edge that first samples it, inside the ten of the
specification's turnaround allocation. One rule covers a reply and the
PHY's own next packet: the receiver is not blanked during a transmission,
so the PHY sees its own EOP and keeps the same gap.

## Source list

Everything under `common/` is a stamped copy from `2AMLogic/sky130-usb2-phy`
at `ef284b24ec15caae163c05d7c2505a583d0b526c`, recorded in
[`reuse.lock.json`](../reuse.lock.json) with the SHA-256 of the upstream bytes.

| File | Origin | Role in this partition |
|---|---|---|
| `common/usb_nrzi_encoder.v` | upstream `rtl/usb_nrzi_encoder.v`, unmodified | TX NRZI encode |
| `common/usb_bit_stuffer.v` | upstream `rtl/usb_bit_stuffer.v`, diverged in [DR-0005](../spec/decision-records/DR-0005-sync-stuffing-divergence.md) | TX bit stuffing, counting the final SYNC one |
| `common/usb_tx_framer.v` | upstream `rtl/usb_tx_framer.v`, unmodified | TX SYNC/EOP framing, byte handshake, line-state outputs |
| `common/usb_nrzi_decoder.v` | upstream `rtl/usb_nrzi_decoder.v`, unmodified | RX NRZI decode, gated to J/K samples |
| `common/usb_bit_destuffer.v` | upstream `rtl/usb_bit_destuffer.v`, diverged in [DR-0005](../spec/decision-records/DR-0005-sync-stuffing-divergence.md) | RX bit destuffing and stuff-violation detection, counting the final SYNC one |
| `common/usb_rx_framer.v` | upstream `rtl/usb_rx_framer.v`, diverged in [DR-0003](../spec/decision-records/DR-0003-reference-clock-eop-divergence.md) | RX SYNC lock, reference-clock EOP, byte assembly and bus reset timing |
| `common/usb_linestate.v` | upstream `rtl/usb_linestate.v`, unmodified | `LineState` formatting |
| `common/usb_bit_sync.v` | upstream `rtl/usb_bit_sync.v`, **diverged** — [DR-0002](../spec/decision-records/DR-0002-falling-edge-sampler-divergence.md) | Input synchronizers on both edges, the two-sample line qualification and the falling-edge capture schedule |
| `sg13g2_usb_tx_serializer.v` | local | /4 bit strobe, UTMI byte register, TX abort on bus reset, wiring of the three TX modules |
| `sg13g2_usb_utmi_phy.v` | local | Top: reset synchronizer, receiver inputs to the synchronizer, response guard, suspend and attach controls, port adapters |

Not imported from the pin, because they encode the upstream 144/30 MHz clock
plan: `usb_tx_serializer.v` (a fixed /12 divider), `usb_rx_path.v`,
`usb_rx_cdc.v` and `usb_utmi_top.v`. Their clock and port adaptation is the
local layer above.

## Clocking and the capture schedule

One clock, `clk_48m`. One 12 Mb/s bit is four cycles.

TX: `sg13g2_usb_tx_serializer` derives `bit_stb` from a /4 counter and holds
one accepted byte in a register until the vendored framer's byte slot. The
first SYNC bit launches on a `bit_stb` edge, so pad transitions land on the
reference's four-cycle grid.

The RX path selects `{rx_diff, ~rx_diff}` for J/K while the differential
receiver is enabled and the single-ended pair for SE0, SE1 and, through
`prefer_se`, all states during suspend. The selection is made inside
`usb_bit_sync` after its synchronizers, on each edge separately: the pair is
selected once it has agreed on SE0 or SE1 for two consecutive samples of that
edge, and until then the line is `rx_diff`. So while `rx_dp` and `rx_dm`
switch at different instants and the pair reads SE0 or SE1 for the skew
between them, a skew shorter than one reference period reaches at most one
sample of a domain and never reaches the line. The retained samples continue
to supply `LineState` and the framer's SE0 timer while fresh samples cross
the synchronizer on wake; while suspended the differential input follows
`rx_dp`, so the two chains agree when the selection is released.
`usb_bit_sync` runs a two-flop synchronizer on
each input and edge of `clk_48m` and applies the schedule of the specification's "4×
sampling architecture":

- `R0` is the first rising edge that captures a line transition. The
  synchronized level is available after `R1 = R0 + 1`. The transition
  decision records the index of `R1` as `anchor_index`. SE0 takes one extra
  rising sample to qualify and uses the same anchor.
- Bit `j` (0 to 6) is the falling-edge sample after rising edge
  `R0 + 4j + 1`. That sample crosses its synchronizer and is readable two
  rising edges later, so `bit_strobe` is registered when the running index is
  `4j + 2` past the anchor, with `capture_index = anchor_index + 4j`.
- The next qualified line change re-anchors the schedule. A falling sample
  that differs from the old anchor's level cannot strobe on the old schedule.
  After eight captures the schedule stops. Bit stuffing requires a
  transition at least every seven data cells, so the eighth capture is the
  cell that exposes a stuff violation to the destuffer.

`sample_dp` and `sample_dm` carry the falling-edge sample for checking each
decoded bit. The live rising-edge line supplies `LineState` and the framer's
SE0 timer. SE0 reaches the line one sample later than the raw pair would
put it there; an 82 ns EOP still qualifies at every start phase
([record](../verification/README.md#recorded-runs)). EOP completes on J after three or more consecutive SE0 samples.
J may be up to four samples (one bit time) later than the first sample after
the SE0 run, so that an `rx_diff` which rises after `rx_dp` does not lose the
EOP ([DR-0003](../spec/decision-records/DR-0003-reference-clock-eop-divergence.md)).

The top counts idle J on the synchronized single-ended inputs, which remain
available during suspend. A TX transfer on the idle timeout edge keeps the
PHY awake. The timer starts again after the framer drives EOP and releases
the wire. During suspend a held offer waits for host wake
and the return to J before its first byte can transfer.

## Replay

From the repository root, with Icarus Verilog 13.0:

```
make -C verification smoke
```

The bench `verification/tb_sg13g2_usb_utmi_phy_smoke.v` elaborates the top
with the ten RTL files above and runs:

- A four-byte UTMI TX packet (`FF FF FF FC`) that exercises bit stuffing
  across SYNC, inside a byte, across a byte boundary and before EOP. ACK (`D2`) and
  NAK (`5A`) are then offered with one rising edge of low `TxValid`
  between them. The scoreboard decodes each packet from `tx_en`, `tx_dp`
  and `tx_dm` and checks its own SYNC and EOP.
- Eight RX packets (`FF FF FF 03`) using real delays. The cases include
  nominal EOP and 82 ns SE0 at phases 0.2, 0.4 and 0.7, a +2 ns / −2 ns
  SYNC cell adjustment at phase 0.95, and a 14 ns SE0 transient at an
  in-packet K-to-J crossover. The scoreboard checks all bytes, packet
  status, one strobe per cell and the captured line values and indices.
- An ACK offered on the 3 ms suspend-entry edge, followed by a NAK held
  during suspend and through host resume. Each transfers once and drives
  a full 19-bit packet from the first K of SYNC through EOP. The bench also
  checks the fresh idle interval after TX and attach retention. It samples
  `LineState` on every wake clock with K held and the disabled receiver
  clamped high. With the disabled receiver unknown, it checks `bus_reset`
  on idle J, across the SE0 threshold, through a 10 ms host reset and on release.
- An ACK offered at hardware reset release on an idle J bus, and an ACK
  held across reset while the host drives K. In the second case `TxReady`
  and `tx_en` stay low during K, then one ACK transfers and drives a full
  19-bit packet after the bus returns to J.
- A stuff violation in an RX packet. The seventh consecutive one is
  recovered once and raises `RxError` while `RxActive` is high at phases 0.2, 0.4 and 0.7.

On 2026-12-20, Icarus 13.0 passed 5,902 checks with zero errors at
`0557a21` on the repaired RTL and leading-ones payloads at nominal rates with zero receiver
skew. Each valid RX packet delivered its four bytes without `RxError`.
The controller observed completion 63.7–80.6 ns after SE0-to-J.

The earlier 5,936-check run preceded the SYNC stuffing and active-packet
error reporting repairs. That earlier evidence also recorded failures of
the smoke test in scratch builds driving `DataIn` unknown, moving the
falling-edge synchronizer to the rising edge, restoring `TxReady`
during reset and limiting the sampler to seven captures.

## Reuse check

`python3 scripts/reuse-check.py .` verifies offline that every vendored file
matches its stamp unless its entry names a divergence record, and that each
record exists. With sibling checkouts present it also verifies each stamp
against the upstream file at the pinned commit:

```
python3 scripts/reuse-check.py . --siblings-root <directory holding sky130-usb2-phy>
```

The checker is the verbatim workspace `scripts/reuse-check.py`
(`2AMLogic/2am` at `da27475dfcb5b726aeb189c413ae0912ff1676d0`, SHA-256
`ce88ffacdf1922179e90b21a5fad0e5ae4db4e56119fec60b1fb5b0bdd9991a7`).
[`.github/workflows/reuse.yml`](../.github/workflows/reuse.yml) fetches the
pinned sibling, runs both modes, and requires that an unrecorded edit to a
vendored file fails. To move the pin, re-copy the files, re-stamp, run the
checker with `--siblings-root`, and update the commit in this page.

## Gaps carried to the analog integration and synthesis issues

- **RX completion margin beyond the digital boundary.** The
  [protocol-limits bench](../verification/README.md#protocol-limits-bench)
  passes the 127 ns completion allocation and the clock, rate, jitter and
  duty-cycle matrix at `rx_*` and `tx_*`, with ideal mean-rate clocks. The
  receiver delay and skew are swept by the receiver-output skew bench; IF-CLK
  period-jitter sequences are still to be combined with it, and the turnaround is to be
  repeated at the pads and connector.
- **Numbers the specification does not give.** BUS-RESET names no release
  latency after the 2.5 µs detection, and FS-FRAME gives no gap between a
  device's own back-to-back packets. The PHY releases on the edge that
  reports `bus_reset` and keeps its response guard before its own next
  packet; both are proposals of [issue #31](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/31)
  awaiting review, not specification rows.
- **Receiver skew.** The
  [receiver-output skew bench](../verification/README.md#receiver-output-skew-bench)
  derives the range from the receiver grids and records what decodes. The
  line qualification covers the whole 16 ns range: every single-ended shape,
  and `rx_diff` on both edges alike, decode at 16 ns over all 108 extreme
  cells ([issue #58](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/58)).
  A skew that moves the transition the sampler anchors to is wire jitter to
  the 4× sampler and stops at 9 ns in the corner model, inside the
  specification's sampling budget; the receiver records put the physical part
  of it (`rx_diff`'s rise/fall delay difference, at most 2.4 ns) well inside
  that budget. Not modelled: the differential receiver's delay at other
  common modes and on slower edges, and its restart after suspend.
- **Attach port.** IF-CTRL conditions `rpu_en` on an integrator request that
  the pin table does not list; `attach_req` is the provisional name and an
  open interface question of issue #31.
- **Half-cycle timing.** The falling-edge synchronizer and the rising-to-
  falling capture paths need the setup and hold closure of the synthesis
  issue.

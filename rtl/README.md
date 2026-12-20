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
| IF-BYTE | `TxValid`, `TxReady`, `DataOut[7:0]` | in, out, in | A byte is accepted on the rising edge with `TxValid` and `TxReady` high. `TxReady` is low from the next cycle until the framer takes the byte. `TxValid` low after the last byte ends the packet. |
| IF-BYTE | `RxValid`, `DataIn[7:0]`, `RxActive`, `RxError` | out | One byte per rising edge with `RxValid` high, while `RxActive` is high. `RxError` marks a packet aborted on a bit-stuff violation or a missing EOP. |
| IF-STATE | `LineState[1:0]` | out | `{D-, D+}` of the synchronized line: 00 SE0, 01 J, 10 K, 11 SE1. |
| IF-STATE | `bus_reset`, `suspended` | out | `bus_reset` after more than 2.5 µs of continuous SE0. `suspended` while the suspend latch is set. |
| IF-RX | `rx_diff`, `rx_dp`, `rx_dm` | in | Translated receiver outputs, asynchronous. `rx_diff` supplies the data level; `rx_dp` and `rx_dm` qualify SE0 and SE1, where `rx_diff` is ignored. |
| IF-TX | `tx_en`, `tx_dp`, `tx_dm` | out | With `tx_en` high, drive J = (1,0), K = (0,1), SE0 = (0,0). With `tx_en` low, release. SE1 is never driven. |
| IF-CTRL | `rpu_en`, `suspend_en` | out | `rpu_en` follows `attach_req`. `suspend_en` disables TX and the active receiver bias; the single-ended inputs stay watched for resume K or reset SE0. |
| project | `attach_req` | in | The integrator's VBUS-qualified attach request. The pin table has no input for it yet; see the gaps below. |

Parameters `RESET_DETECT_CYCLES` (120), `SUSPEND_DETECT_CYCLES` (144 000) and
`MAX_PACKET_CYCLES` (66 667) are the vendored framer's thresholds expressed in
48 MHz cycles: 2.5 µs, 3 ms and the upstream 1.39 ms missing-EOP watchdog.

## Source list

Everything under `common/` is a stamped copy from `2AMLogic/sky130-usb2-phy`
at `ef284b24ec15caae163c05d7c2505a583d0b526c`, recorded in
[`reuse.lock.json`](../reuse.lock.json) with the SHA-256 of the upstream bytes.

| File | Origin | Role in this partition |
|---|---|---|
| `common/usb_nrzi_encoder.v` | upstream `rtl/usb_nrzi_encoder.v`, unmodified | TX NRZI encode |
| `common/usb_bit_stuffer.v` | upstream `rtl/usb_bit_stuffer.v`, unmodified | TX bit stuffing |
| `common/usb_tx_framer.v` | upstream `rtl/usb_tx_framer.v`, unmodified | TX SYNC/EOP framing, byte handshake, line-state outputs |
| `common/usb_nrzi_decoder.v` | upstream `rtl/usb_nrzi_decoder.v`, unmodified | RX NRZI decode, gated to J/K samples |
| `common/usb_bit_destuffer.v` | upstream `rtl/usb_bit_destuffer.v`, unmodified | RX bit destuffing and stuff-violation detection |
| `common/usb_rx_framer.v` | upstream `rtl/usb_rx_framer.v`, unmodified, parameters set for 48 MHz | RX SYNC lock, EOP detection, byte assembly, reset and suspend timers |
| `common/usb_linestate.v` | upstream `rtl/usb_linestate.v`, unmodified | `LineState` formatting |
| `common/usb_bit_sync.v` | upstream `rtl/usb_bit_sync.v`, **diverged** — [DR-0002](../spec/decision-records/DR-0002-falling-edge-sampler-divergence.md) | Input synchronizers on both edges and the falling-edge capture schedule |
| `sg13g2_usb_tx_serializer.v` | local | /4 bit strobe, UTMI byte register, wiring of the three TX modules |
| `sg13g2_usb_utmi_phy.v` | local | Top: reset synchronizer, receiver qualification, suspend and attach controls, port adapters |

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

RX: the top qualifies the three receiver outputs into a `{dp, dm}` pair:
`{rx_diff, ~rx_diff}` when the single-ended bits differ, otherwise the
single-ended pair itself. `usb_bit_sync` then runs a two-flop synchronizer on
each edge of `clk_48m` and applies the schedule of the specification's "4×
sampling architecture":

- `R0` is the first rising edge that captures a line transition. The
  synchronized decision is seen at `R1 = R0 + 1` and records the rising-edge
  index of `R1` as `anchor_index`.
- Bit `j` (0 to 6) is the falling-edge sample after rising edge
  `R0 + 4j + 1`. That sample crosses its synchronizer and is readable two
  rising edges later, so `bit_strobe` is registered when the running index is
  `4j + 2` past the anchor, with `capture_index = anchor_index + 4j`.
- The next line change re-anchors the schedule. After seven captures it stops,
  because bit stuffing guarantees a transition every seven bit cells.

`sample_dp` and `sample_dm` carry the captured pair, held until the next
strobe. The vendored framer reads them for EOP detection and its SE0 and idle
timers; `dp_sync` and `dm_sync` carry the live rising-edge level for
`LineState` and the suspend wake condition.

## Replay

From the repository root, with Icarus Verilog 13.0:

```
make -C verification smoke
```

The bench `verification/tb_sg13g2_usb_utmi_phy_smoke.v` elaborates the top
with the ten RTL files above and runs:

- one UTMI TX packet of four bytes (`12 FF FF FC`, which stuffs inside a
  byte, across a byte boundary and before EOP), decoded from
  `tx_en`/`tx_dp`/`tx_dm`;
- three RX wire packets (`5A FF FF 03`) generated from real 83.333 ns delays
  with start phases 0.2, 0.4 and 0.7 of a reference cycle after a rising
  edge;
- suspend entry after 3 ms of idle J, resume on K, bus reset on SE0, and
  attach.

Recorded on 2026-12-20, Icarus 13.0, nominal rates, zero receiver skew:
1271 checks, 0 errors, 184 recovered strobes. TX: 46 bits on the wire in 184
cycles, four cycles per bit, SYNC `KJKJKJKK`, EOP `SE0 SE0 J`, payload intact,
one byte accepted per rising edge with valid and ready. RX: all four bytes on
each packet, `RxActive` high from after SYNC to the EOP, no `RxError`, every
one of the 46 wire cells captured exactly once at each start phase, each
strobe's sample equal to the line at the falling edge after
`capture_index`, and `anchor_index − 1` the first rising edge after the wire
transition. RX completion landed 120.96, 116.79 and 110.54 ns after the EOP
SE0-to-J edge for the three phases.

What the nominal bench cannot show: at nominal rates with no jitter the line
is static between a capture's falling edge and the next rising edge, so the
sample-value assertions also hold for a sampler that reads the following
rising edge. Separating the falling-edge schedule from a rising-edge one
needs the late-transition corners of the protocol regression.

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

## Gaps carried to the protocol and synthesis issues

- **RX completion margin.** The vendored framer detects EOP from three
  strobed samples, so `RxActive` falls about five reference cycles after the
  SE0-to-J edge. The response-turnaround allocation is `6 × Tmax` = 127 ns;
  the nominal runs used 111 to 121 ns of it. The corner sweeps in the
  protocol regression decide whether the framer needs an earlier completion.
- **RxError window.** The framer holds `RxError` until the next start of
  packet; IF-BYTE asks for it during the affected packet.
- **TX during reset and suspend.** `tx_en` is gated in suspend, and the
  framer is not aborted by `bus_reset`. The minimum inter-packet gap and the
  two-response-bit guard are not implemented.
- **Receiver skew.** The qualification is combinational ahead of the
  synchronizers. Short single-ended-to-differential skew shows up as a
  one-cycle transient state at class changes; the seam check with skewed
  receiver outputs belongs to the analog integration.
- **Attach port.** IF-CTRL conditions `rpu_en` on an integrator request that
  the pin table does not list; `attach_req` is the provisional name.
- **Half-cycle timing.** The falling-edge synchronizer and the rising-to-
  falling capture paths need the setup and hold closure of the synthesis
  issue.

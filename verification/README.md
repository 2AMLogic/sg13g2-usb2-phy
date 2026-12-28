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
It checks transmitted cells, independently timed RX wire packets at three start
phases, the falling-edge capture schedule, and suspend, bus reset and attach.
The stuffing cases cover the first and last data bits. A seventh one must
raise a fresh error in the same active packet. On recovery, the bench checks
for a clear error from the first active clock onward. Replay from the
repository root with Icarus Verilog 13.0:

```
make -C verification smoke
```

The bench exits nonzero on any failed check. [`../.github/workflows/smoke.yml`](../.github/workflows/smoke.yml)
runs it on every pull request. Its scope is nominal rates and zero receiver
skew; the clock-offset regression is the [cocotb clock-tolerance bench](#cocotb-regressions)
and the rate, jitter, duty-cycle, turnaround and reset regression is the
[cocotb protocol-limits bench](#cocotb-regressions).

## cocotb regressions

Four cocotb benches run the same integrated top under Icarus Verilog
through cocotb 2.0.1. The first two are adapted from the GF180 benches at the
commit pinned in [`reuse.lock.json`](../reuse.lock.json); the adaptation is
recorded in [DR-0004](../spec/decision-records/DR-0004-cocotb-bench-adaptation.md).
The other two are local to this repository.

| File | What it is |
|---|---|
| `test_usb_utmi_phy.py` | Packet regression: TX wire format against the independent bit model, TX-to-RX loopback, independently driven wire frames, and the stuffed-bit and babble negative controls with recovery |
| `test_usb_rx_clock_tolerance.py` | An independently timed host at 11.970, 12.000 and 12.030 Mb/s, eight start phases, three payload patterns and three lengths, scored on transferred bytes, the RX handshake and packet status |
| `usb_bit_model.py` | The bit-level golden model (NRZI, stuffing), vendored unmodified from GF180 |
| `cocotb_helpers.py` | The shared 48 MHz clock, reset and receiver-input helpers |
| `test_usb_rx_skew.py` | The receive path with a separate rise and fall delay on each of `rx_diff`, `rx_dp` and `rx_dm`: packet reception from idle, EOP, back-to-back packets, bus reset and resume. See the [receiver-output skew bench](#receiver-output-skew-bench) |
| `test_usb_protocol_limits.py` | The protocol limits the other benches hold fixed: the DUT clock at 47.88, 48.00 and 48.12 MHz with 45% and 55% high times, crossed with the three host rates and wire jitter at the Table 7-9 limits; the response turnaround with the earliest and latest controller offer; the minimum gap between the PHY's own packets; and bus reset during a transmission. Each test names the specification rows it checks |

### Running them

With Icarus Verilog 13.0 and cocotb 2.0.1 on `PATH`, from the repository root:

```
make -C verification cocotb
```

From a clean checkout with no cocotb provisioned, a throwaway virtualenv is
enough (`.venv/` is gitignored):

```
python3 -m venv .venv
.venv/bin/pip install cocotb==2.0.1
PATH="$PWD/.venv/bin:$PATH" make -C verification cocotb
```

[`../.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs the same
command on every pull request. Each module builds into
`build/cocotb-<module>/`, writes `build/results-<module>.xml` and fails the
make on any failed test. `make -C verification` runs the smoke bench and all
four modules.

### The cases

The reference is 20834 ps, 48 MHz to within 0.004%, chosen so the half period
is a whole picosecond. The smoke and packet benches use four DUT clocks per
bit, or 83336 ps. The clock-tolerance bench derives host deadlines from the
exact nominal 12 Mb/s period and applies offsets of −2500, 0 and +2500 ppm.

The packet bench runs 18 tests.

- Reset state; the SYNC cells K,J,K,J,K,J,K,K; an EOP tail of SE0, SE0, J with
  the line at idle J afterwards.
- Loopback of one byte, of a stuffing-heavy payload, of a payload opening with
  a run of ones (the count includes the final SYNC one), of a payload ending on
  six ones (the trailing stuff bit is sent and removed), and of packets opening
  with the NAK, ACK, STALL and DATA0 PIDs. The bench compares TX cells against
  the model from SYNC through EOP. It groups accepted bytes by uninterrupted
  `RxActive` interval and compares the resulting packets with the ones sent.
- Two packets back to back: two wire packets, two receive packets with
  `RxActive` low between them, and one to two bit times of idle J between
  them on the wire.
- A malformed SYNC never raises `RxActive` or `RxValid`.
- Independent RX stimulus includes a literal first byte of `0xFF`. After SYNC
  the wire must show five K cells, then four J cells. The K-to-J transition
  is the stuffed zero. TX is checked against the same literal cells.
- A missing, corrupted mid-byte, or corrupted trailing stuff bit must raise
  `RxError` while `RxActive` is high. The bench checks the bytes before the
  abort, termination, and exact recovery on the next packet.
- Babble: a correctly stuffed stream of 2200 bytes is cut by the missing-EOP
  watchdog; a short body followed by idle J with no EOP is aborted as a stuff
  violation once the idle decodes as a seventh one. Each holds `RxActive` for
  the whole watchdog interval or the body, delivers the payload prefix only,
  and recovers on the next packet.

The clock-tolerance bench checks host transitions at all three line rates and
decodes the stimulus back to the payload. It places the first SYNC transition in
eighths of one DUT clock period from a rising edge. The scoreboard rejects
`RxValid` outside `RxActive`, corrupt, truncated or extra bytes, missing SYNC,
multiple `RxActive` intervals for one frame, stuck `RxActive` and `RxError`.
A control drops `RxActive` for one clock between two valid bytes. Keeping it
high on that clock delivers both bytes in one packet. Idle J without SYNC
terminates and scores as a failure. The zero-offset control starts SYNC
between a rising and falling edge and checks every pattern. A separate
control drives the same long runs at nominal rate and 20% fast, requiring a
pass and a failure respectively.
The matrix requires all 216 cases to pass at the nominal 48 MHz DUT
reference (20834 ps period). The [protocol-limits bench](#protocol-limits-bench)
crosses the independent DUT clock extremes with the host rates, wire jitter
and duty cycle, and the [receiver-output skew bench](#receiver-output-skew-bench)
adds receiver delay and skew; IF-CLK period-jitter sequences remain open under the [target specification](../spec/target-spec.md#qualification-and-evidence).

### Protocol-limits bench

`test_usb_protocol_limits.py` (issue #31) holds the same top against the
rows the other benches leave at one operating point. It shares the host
frame, payload patterns and RX scoreboard of the clock-tolerance bench. The
DUT clock is generated at its exact rational period (cocotb's `Clock` needs
an even whole-picosecond period, which cannot express 47.88 or 48.12 MHz),
and a test records the periods the simulator ran.

- **IF-CLK, FS-CDR.** A matrix of 3 DUT clocks × 3 host rates × 6 jitter
  patterns × 2 high times (45%, 55%). Jitter displaces successive
  transitions so that consecutive intervals sit at ±18.5 ns or paired
  intervals at ±9 ns, or both limits in turn; the source rate error is
  counted once. The default grid runs 4 start phases × 2 payload patterns
  per cell (864 cases, 30 s); `USB_LIMITS_GRID=full` runs 8 phases × 3
  patterns (2,592 cases). Every cell reports a pass count. A cell in
  `KNOWN_FAILING_CELLS` that fails is reported as a known failure; a cell
  that fails without an entry, or a recorded cell that passes, fails the
  test, so a failing cell cannot be dropped or forgotten.
- **FS-FRAME, IF-BYTE, response turnaround.** A host DATA0 packet, then the
  controller's ACK offered on the edge after it observes completion and on
  the last edge its deadline allows. Completion within 6 `Tmax`, first
  sampled offer to SOP within 10 `Tmax`, pad gap 2 to 6.5 response bit
  times, at 47.88 and 48.12 MHz, three host rates, four EOP phases. The pad
  scoreboard is also fed synthetic replies: one 1.5 and one 1.99 bit times
  after the EOP and one 8 bit times after it are rejected; exactly 2 and
  exactly 6.5 pass.
- **FS-FRAME, minimum gap.** Four packets looped back to back at the three
  DUT clocks, with the EOP SE0→J to next SOP gap recorded in bit times.
- **BUS-RESET.** SE0 forced onto `rx_*` while a 64-byte packet is being
  transmitted: `tx_en` low on every clock that reports `bus_reset`, no
  byte accepted, `rpu_en` held, and the packet after the reset complete.
  A controller that holds `TxValid` through the reset has the held byte
  start that packet.
- **Negative controls.** Jitter of ±40 ns fails where ±18.5 ns passes, both
  on SYNC and with SYNC left clean; `TxReady` is never high with `RxActive`.

`USB_RXTOL_GRID=full` adds 1024-byte packets to the matrix and
`USB_RXTOL_OUT=<path>` writes the complete result matrix as JSON, including
the host rate measured from the scheduled timestamps and each SYNC start
phase relative to the DUT clock.

### Receiver-output skew bench

`test_usb_rx_skew.py` (issue #53; IF-RX, "check digital decoding with skewed
outputs") gives each of `rx_diff`, `rx_dp` and `rx_dm` its own rise and fall
transport delay from the ideal pad transition. A **corner** of skew `s` sets
each of the six delays to 0 or `s` (64 cases). A **shape** delays one
output's rise, fall or both edges against the rest, leading or lagging (18
cases). Received bytes, one uninterrupted `RxActive`, no `RxError`, no
`bus_reset`, and completion 0 to 6 `Tmax` after the EOP SE0→J are required.
A delay common to all six is not skew and is taken out of the completion
time; at the pads it adds one for one.

A differential receiver's output while both lines are low is undefined, so
the bench runs it as a parameter: `rx_diff` 0, 1 or held during SE0.

Two mechanisms carry a skew, and the bench keeps them apart. A **corner**
moves one edge direction of every output together, so the transition the
sampler anchors to moves by the skew: that is wire jitter to the 4× sampler.
A **line-qualification** skew — any single-ended shape, or `rx_diff` on both
edges alike — leaves the transition where it was, and only the selection
between `rx_diff` and the single-ended pair sees it. `GLITCH_SHAPES` names
the 14 shapes of the second kind.

#### Skew range the decoder should cover: 16 ns

Re-derived in [issue #58](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/58)
from the 45-point receiver grids. It supersedes the 26 ns estimate of issue
#53, which assumed trips anywhere in the 0.8–2.0 V window and a 4 ns
single-ended allowance. The differential receiver's trip is within ±14.5 mV
(`trip_*_mv_maxabs` in its grid record), so `rx_diff` follows the D+/D−
crossover; the single-ended receivers trip at 1.15–1.81 V.

| Term | Basis | ns |
|---|---|---:|
| Single-ended trips | Rising 1.35–1.79 V and falling 1.15–1.65 V at all 45 points: [`20261226-135218-73ac5cf`](../sim/rx-se/records/20261226-135218-73ac5cf.md), extended by the mismatch populations to 1.81 V rising ([draw 20001](../sim/rx-se/records/20261226-135833-73ac5cf.md)) and 1.67 V falling ([binding population](../sim/rx-se/records/20261226-141342-73ac5cf.md)). D+ and D− read alike at every grid point. **Measured.** | |
| Single-ended delay | Trip to half-rail, from the same grid's six `td_*` with its trips: 0.47–0.93 ns on a falling pad and 0.96–1.71 ns on a rising pad. The pair's mismatch is that rise/fall asymmetry: at most 0.81 ns on a J→K edge and 0.87 ns on K→J. **Measured.** | ≤ 0.87 |
| Trips against the crossover | On a J↔K edge one pad falls through the falling trip and the other rises through the rising trip, while `rx_diff` switches at the crossover. Lowest trips (1.15 and 1.35 V, FS / −40 °C / 3.0 V) under the highest crossover TX-EDGE allows (2.0 V) on the slowest edge (10–90 % in 20 ns of a 2.5 V swing, 0.1 V/ns): 0.85 V + 0.65 V. **Trips measured; crossover, swing and edge assumed from the TX-EDGE row.** | 15.0 |
| `rx_dp` against `rx_dm` | 15.0 + 0.87 | 15.9 |
| Differential receiver delay | `tpd_rise` 3.34–5.99 ns and `tpd_fall` 4.31–8.35 ns at all 45 points, from a ±200 mV step with a 1 ns rise at 1.65 V common mode: [`20261224-140820-35c1768`](../sim/rx-diff/records/20261224-140820-35c1768.md). **Measured.** The delay at other common modes and on slower edges is not recorded; 1 ns is allowed for the slowest edge to reach the resolution point. | ≤ 9.35 |
| `rx_diff` against `rx_dp`/`rx_dm` | The latest `rx_diff` against the earliest single-ended output: a falling trip 0.37 V above a 1.3 V crossover puts that output 3.7 ns before the crossover on the slowest edge, 0.47 ns later at half-rail. 9.35 + 3.2 | 12.6 |

Rounded up, **16 ns**, the larger pair. The terms are stacked at their
worst corners, which no one die meets at once.

**Decision (issue #58).** The range divides by what moves the transition the
4× sampler anchors to. A skew that leaves that transition where it was is a
matter of the line qualification only, and the digital side covers it: the
synchronizer selects the single-ended pair after two agreeing samples on
either edge, so a single-ended disagreement shorter than one reference period
never reaches the line, and the line follows `rx_diff` meanwhile. That is
every single-ended shape, and `rx_diff` delayed or advanced on both edges
alike; the 14 shapes pass at 16 ns over all 108 extreme cells below. A skew
that moves the anchor is wire jitter to the sampler and is bounded by the
[specification's sampling budget](../spec/target-spec.md), whose 7.73 ns of
late margin is shared with the sampling aperture, clock distribution and
synchronizer uncertainty; no digital change inside the ratified architecture
widens it. The receiver records put that part well inside the budget:
`rx_diff`'s rise/fall delay difference is at most 2.4 ns (`tpd_fall` 8.35 −
`tpd_rise` 5.99 at SS / −40 °C / 3.0 V) and the single-ended pair's at most
0.87 ns. So no receiver requirement is added: the bounds that cover the range
are the RX-SE trip window and the TX-EDGE crossover, both rows already, and
the corner model's 9 ns is recorded as the sampler's limit rather than a
receiver gap. No specification row or bound changes.

#### Largest passing skew

"Largest passing" means every smaller value on the 1 ns sweep also passes.
Values between steps and delays other than 0 or `s` in a corner were not
run. All figures are for this RTL at the digital boundary.

| Sweep (1 ns step, `rx_diff` 1 during SE0) | Clock, rate, jitter, duty | Cases per value | Largest passing |
|---|---|---:|---:|
| All 64 corners (every output, rise and fall) | 48.00 MHz, 12.000 Mb/s, none, 50%; 8 start phases, 2 payloads | 1,024 | **31 ns** |
| All 64 corners | every combination of 47.88/48.00/48.12 MHz, 11.970/12.000/12.030 Mb/s, the six jitter patterns of the protocol-limits bench and 45%/55% high (108 cells); 2 start phases per cell and corner, rotating over 8 | 13,824 | **9 ns** |

The two payloads are 4 bytes with a stuffed run, one ending on K and one on J
before the EOP. At 32 ns (nominal) SYNC is not recognized. The first extreme
failure at 10 ns is `truncated` at 48.12 MHz, 45% high, 11.970 Mb/s,
`consec-`, with every K→J delay (`diff_rise`, `dm_rise`, `dm_fall`) at 10 ns
and every J→K delay at zero: a corner that moves the anchor. Before the
two-sample qualification it was `multiple_rx_active_intervals` on another
corner of the same cell.

Per output and edge direction, over the same 108 extreme cells (216 cases per
value):

| Delayed against the rest | both edges lag / lead | rise lags / leads | fall lags / leads |
|---|---:|---:|---:|
| `rx_diff` | 32 / 43 ns | 11 / 10 ns | 10 / 11 ns |
| `rx_dp` | 20 / 30 ns | 20 / 30 ns | 20 / 32 ns |
| `rx_dm` | 20 / 30 ns | 20 / 32 ns | 20 / 30 ns |

Before the two-sample qualification the single-ended shapes read 10–11 ns
and `rx_diff` lagging on both edges 11 ns; the single-edge `rx_diff` shapes
and the corners are unchanged. A single-ended lag ends at 20 ns, one
reference period, where a disagreement can span two samples of a domain
and is confirmed; a lead ends at 30 ns, where the EOP's SE0 reaches the
line late enough to lose a sample. `rx_diff` leading on both edges still
ends at the 6 `Tmax` completion bound (`late_completion` at 44 ns).

**Against the 16 ns range:** met by the 14 line-qualification shapes at
16 ns over all 108 extreme cells, 3,024 of 3,024 cases, and not met by the
corner model, which stops at 9 ns
([issue #58](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/58)). The
single-edge `rx_diff` shapes move the anchor like the corners and stop near
the same value.

**`rx_diff` during SE0.** With `rx_diff` 0, 1 or held during SE0, all 64
corners of 1 ns and of 26 ns receive both payloads at all eight start phases
at the nominal clock. This includes `rx_diff` rising after `rx_dp`, which
puts a K between the EOP's SE0 and J
([issue #56](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/56)). The
framer accepts J up to four samples (one bit time) after the SE0 run
([DR-0003](../spec/decision-records/DR-0003-reference-clock-eop-divergence.md)).
While the single-ended pair is unconfirmed the line shows `rx_diff`, so with
`rx_diff` 0 during SE0 a K reaches the line for at most one sample before
SE0, and with `rx_diff` 1 a J before an SE0 entered from K; neither is
captured as a bit.

#### What else runs

- Back-to-back packets two bit times apart; bus reset (SE0 bracketing
  2.5 µs by the skew, and a reset in the middle of a packet) and resume (K,
  low-speed EOP, packet), over the 64 corners of 26 ns at the nominal clock.
  Back-to-back packets use `rx_diff` 1 during SE0; bus reset and resume use 0
  and 1. Suspend is entered by advancing the idle counter.
- The `rx_dp`/`rx_dm` corners put an SE0 or SE1 of the full skew on J/K
  transitions: no false reset, end of packet or error up to the limits above.
- Negative control: `rx_dp` against `rx_dm` by 100 ns (over one 83.3 ns bit)
  fails in both directions; 100 ns on all three outputs passes.

The default run checks the recorded limits and failures on a reduced set of
extreme cells (16 of 108): the corners at 9 ns, the 14 line-qualification
shapes at 16 ns, and the corner model's limit at 16 ns.
`USB_SKEW_GRID=full` repeats the sweeps that produced the figures, over all
108 cells; `USB_SKEW_PART=nominal,extreme,shapes` selects among them,
`USB_SKEW_FROM_NS` and `USB_SKEW_TO_NS` bound a sweep between processes, and
`USB_SKEW_OUT=<path>` writes JSON. They take hours.

Not modelled: receiver behaviour beyond the six delays, delays that vary with
input slope or time, the differential receiver's restart after suspend,
IF-CLK period-jitter sequences, pads and connector.

### Recorded runs

On 2026-12-20, cocotb 2.0.1 passed all 17 packet tests and all 216 tolerance
cases at 0, +2500 and −2500 ppm on Icarus Verilog 13.0 and again on Icarus
Verilog 12.0, the version `ubuntu-latest` installs, with the same figures. A
stuff violation raised `RxError` six clocks after the violating cell began. The
watchdog aborted the overlong stream 66,668 clocks after the start of packet
with 1,785 of 2,200 bytes delivered. The missing-EOP frame raised `RxError` 26
clocks after its last payload cell with all four bytes delivered. The loopback
left four idle clocks between two back-to-back packets.

Sensitivity, from throwaway RTL mutations that are not committed: limiting the
sampler to seven captures fails the leading-ones loopback, the three stuffed-bit
controls, both babble controls and 2 tolerance tests; clearing the destuffer's
violation flag fails the three stuffed-bit controls and the missing-EOP
control; shortening the watchdog fails only the overlong control; inverting
the NRZI decode fails 12 packet tests and 2 tolerance tests; driving a one-cell
EOP fails the EOP and loopback tests; and requiring nine SE0 samples for EOP
fails 12 packet tests and 2 tolerance tests.

The review follow-up passed all 17 packet tests and all 216 clock-tolerance
cases on Icarus Verilog 13.0 with cocotb 2.0.1. The matrix recorded 72 passing
cases and eight distinct SYNC start phases at each host rate. A scratch RTL
build that dropped `RxActive` on every `RxValid` failed all 216 clock cases
and reported `rx_valid_outside_active`.

**2026-12-20, after the EE review.** The preceding runs used a fresh stuffing
count after SYNC and accepted an error first visible after packet completion.
The corrected checks supersede those results for FS-CODEC and IF-BYTE. With
the RTL at `fddeb327` (identical on main at `c010415`), Icarus 13.0 and
cocotb 2.0.1, `make -C verification cocotb` ran both modules and failed.

| Check | Observed on the pinned RTL |
|---|---|
| First `0xFF` after SYNC | TX emits six K cells followed by three J cells. The required first transition is one cell earlier. Independent RX stimulus with five K cells followed by four J cells delivers `0xDF`. [FS-CODEC issue #21](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/21) |
| IF-BYTE abort window | All five controls had zero clocks with both `RxActive` and `RxError` high. In each case the first asserted error coincided with completion. The next clean packet delivered the expected bytes with clear error. [IF-BYTE issue #22](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/22) |
| Suite totals | 11/18 packet tests and 4/6 clock tests passed. The zero-offset control failed on the first all-ones byte. In the matrix, all 72 all-ones cases reported a corrupt byte. The other 144 cases passed across all three rates and all eight phases. |

**2026-12-20, with the FS-CODEC and IF-BYTE repairs.** Icarus 13.0 and
cocotb 2.0.1 passed 18/18 packet tests, 6/6 clock tests and 216/216 matrix
cases. The initial `0xFF` had five K cells followed by four J cells after
SYNC and the independent RX vector delivered `0xFF`. All five abort
controls sampled `RxError` while `RxActive` was high, terminated, and
received the next clean packet. The smoke bench passed 5,902 checks,
including leading ones on TX and RX.

**2026-12-20, with packet boundaries checked on every clock.** On the RTL
from `23e5ba6`, Icarus 13.0 and cocotb 2.0.1 passed all 18 packet tests
and six clock tests. Each of the 216 matrix cases delivered the expected
bytes in one uninterrupted `RxActive` interval. In a scratch RTL build,
dropping controller-facing `RxActive` for one clock after each `RxValid`
produced seven intervals for two packets. The back-to-back test rejected
`[01] [02] [] [AA] [BB] [CC] []` for the input `[01 02] [AA BB CC]`,
and every matrix case reported `multiple_rx_active_intervals`.

**2026-12-20, issue #21 stuffing and recovery smoke checks.** The earlier
smoke bench at `79b81a2` passed 8,172 checks with its proposed RTL and failed
14 checks with the pinned modules. Replaying the `4f82578` cocotb benches
gave the following pass counts on Icarus 13.0 and cocotb 2.0.1. The pinned
baseline had 72 failing all-ones cases and 144 passes. The five packet tests
still failing on `79b81a2` concerned the active error window tracked in #22.

| Passing | Pinned RTL at `4f82578` | Earlier #25 RTL at `79b81a2` |
|---|---:|---:|
| Packet tests | 11/18 | 13/18 |
| Clock tests | 4/6 | 6/6 |
| Clock-offset cases | 144/216 | 216/216 |

With the RTL and DR-0005 from [PR #17](https://github.com/2AMLogic/sg13g2-usb2-phy/pull/17)
at `0557a21`, `make -C verification smoke` passed 8,167 checks. Both the
leading and mid-packet seventh-one stimuli produced a fresh active error at
all three phases. Two scratch controls exercised the controller-facing signals.

| Injected observation | Earlier monitor (`79b81a2`) | Revised monitor |
|---|---:|---:|
| Inject a one-clock `RxError` at the start of each clean recovery packet | 0 failures | 2 recovery failures |
| Mask `RxError` from cell 11 through the check for the cell-13 fault at phases 0.4 and 0.7 | 0 failures | 2 missing-error failures |

On the unmodified RTL, `make -C verification cocotb` passed all 18 packet
tests, all six clock tests and all 216 clock-offset cases.

**2026-12-24, issue #31: protocol limits.** With the RTL of the issue #31
pull request, branch `feature/issue-31` (the response guard, `TxReady`
gated on reception, and TX abort on bus reset; the RTL on `main` at
`74f2145` lacks them), Icarus 13.0 and cocotb 2.0.1 on the builder host:
`make -C verification` passed the smoke bench (8,167 checks), 18/18 packet
tests, 6/6 clock tests and 10/10 protocol-limits tests in 72 s.

| Check | Result on this RTL |
|---|---|
| IF-CLK periods actually simulated | 47.879999 MHz (−2500.0 ppm), 48.000004 MHz (+0.1 ppm), 48.119995 MHz (+2499.9 ppm); every period 20885–20886, 20833–20834, 20781–20782 ps; high time 9398–9399 / 11487–11488, 9375 / 11458–11459, 9351–9352 / 11429–11430 ps |
| FS-CDR / IF-CLK matrix, default grid | 864/864 cases, 108/108 cells pass. `USB_LIMITS_GRID=full`: 2,592/2,592 cases, 108/108 cells (85 s) |
| Response turnaround, earliest offer | EOP→SOP 210.2–288.6 ns at 47.88 MHz and 211.5–289.4 ns at 48.12 MHz, 2.52–3.45 response bit times |
| Response turnaround, latest offer | EOP→SOP 274.8–353.2 ns at 47.88 MHz and 289.4–332.5 ns at 48.12 MHz, 3.27–4.23 response bit times |
| Latency components | completion 62.4–83.5 ns after the EOP (3.95 `Tmax` of 6); first sampled offer to SOP 41.6–188.0 ns (8.89 `Tmax` of 10); pad to pad 16.71 `Tmax` of 24 |
| Minimum gap, the PHY's own packets | EOP SE0→J to next SOP 3.00 bit times, 8 idle clocks, at all three DUT clocks |
| BUS-RESET during TX | `tx_en` released on the clock edge that reports `bus_reset` (0 clocks after it); 51 bytes of the aborted packet had been accepted; the packet after the reset is bit-exact, whether `TxValid` was dropped or held |
| Jitter negative control | ±40 ns consecutive: SYNC not recognized (0 bytes) on the alternating stream; with SYNC left clean, `corrupt_byte` with 7 of 8 bytes. ±18.5 ns passes both |
| Scoreboard negative controls | Replies at 1.5, 1.99 and 8 response bit times after the EOP are rejected; exactly 2 and exactly 6.5 pass; a NAK for an ACK is rejected |

On the RTL at `74f2145`, without the guard, the same bench failed five of its
ten tests. The reply to the earliest offer started 126.7–167.1 ns after the
EOP at 47.88 MHz (1.52–2.00 response bit times; `reply_before_two_bit_times`)
and 128.4–138.8 ns at 48.12 MHz; `TxReady` read high during `RxActive`; the
gap between the PHY's own packets fell to 2.00 bit times (1.99995 measured);
and with `TxValid` held, `tx_en` stayed high for every one of the 240 clocks
after `bus_reset` rose.

Open after this record: the turnaround and gap are measured at the digital
boundary, without driver and receiver delays, pad or connector effects; the
DUT clock carries no IF-CLK period-jitter sequence beyond the duty extremes;
and the release latency after `bus_reset` and the gap between the PHY's own
packets are proposals of the issue #31 pull request awaiting review, since the specification
gives no number for either. The place-and-route record under
[`flow/`](../flow/README.md) predates these RTL changes and has not been
repeated on them.

**2026-12-25, issue #53: receiver-output skew.** Icarus 13.0 and cocotb 2.0.1
on the builder host, RTL unchanged from `0f2c92b`. The
`USB_SKEW_GRID=full` sweeps produced the figures in the
[receiver-output skew bench](#receiver-output-skew-bench). They ran as
separate processes: the extreme corner sweep was split at 6 ns
(`USB_SKEW_FROM_NS`), and the shapes in two batches. With `rx_diff` 0 during
SE0, the corners where `rx_diff` rises after `rx_dp` fail at 1 ns and at
26 ns and all others pass at both (nominal clock, 8 phases).

**2026-12-25, issue #56: EOP with a late `rx_diff`.** Icarus 13.0 and cocotb
2.0.1 on the builder host, with the `usb_rx_framer` change of the issue #56
pull request. This supersedes the statement in the issue #53 record above that
the corners where `rx_diff` rises after `rx_dp` fail with `rx_diff` 0 during
SE0.

| Check | Result |
|---|---|
| `make -C verification` | smoke bench and all four cocotb modules pass |
| `test_eop_when_diff_rise_lags`: `rx_diff` 0, 1 and held, 64 corners of 1 ns and 26 ns, 2 payloads, 8 phases, nominal clock | all 6,144 cases pass. On the previous framer the first case with `diff_se0` 0 and `diff_rise` 1 ns fails with `rx_error_asserted` |
| `USB_SKEW_GRID=full`, nominal corners | largest passing 31 ns, unchanged |
| `USB_SKEW_GRID=full`, extreme corners | largest passing 9 ns, unchanged; same first failure at 10 ns. Run as two processes: 1–7 ns in one, 8–10 ns in another (`USB_SKEW_FROM_NS=8`) |
| `USB_SKEW_GRID=full`, 18 shapes | every largest passing value unchanged |
| One-off run, not part of the bench: `rx_diff` 0 and held, 64 corners of 9 ns over the reduced set of 16 extreme cells | 2,048/2,048 cases pass for each |

The extremes with `rx_diff` 0 or held were not swept beyond that last row. The
place-and-route record under [`flow/`](../flow/README.md) predates this RTL
change and has not been repeated on it.


**2026-12-27, issue #58: skew range re-derived; line qualification after the
synchronizers.** Icarus 13.0 and cocotb 2.0.1 on the builder host, with the
`usb_bit_sync` change of the issue #58 pull request (`rtl/` at its head).
This supersedes the 26 ns estimate of the issue #53 record above with the
[16 ns derivation](#skew-range-the-decoder-should-cover-16-ns), and the
single-ended and `rx_diff`-both-lag rows of its shapes table.

| Check | Result |
|---|---|
| `make -C verification` | smoke bench and all four cocotb modules pass |
| `USB_SKEW_GRID=full`, extreme corners, all 108 cells, as two processes (1–5 ns, 6 ns upward) | largest passing 9 ns, unchanged; steps 1–9 pass 13,824/13,824 each. First failure at 10 ns: `truncated`, every K→J delay at 10 ns and every J→K delay at zero, 48.12 MHz, 45 % high, 11.970 Mb/s, `consec-` |
| `USB_SKEW_GRID=full`, the 14 line-qualification shapes at 16 ns, all 108 cells | 3,024/3,024 pass (run as the default-mode test of the same processes) |
| `USB_SKEW_GRID=full`, nominal corners | largest passing 31 ns, unchanged; 16 ns and 31 ns also pass at eight phases, 1,024/1,024 each |
| `USB_SKEW_GRID=full`, 18 shapes, all 108 cells, bounded at 40 ns; `rx_diff both leads` continued from 41 ns | every value in the table above; none smaller than before. `rx_diff both leads`: 43 ns, `late_completion` at 44 |
| `test_known_failure_required_range_at_extremes` | the corner above at 16 ns fails at all eight phases and both payloads, 16 of 16 (`multiple_rx_active_intervals` first); the recorded limit, not a receiver gap |
| 82 ns, 100 ns and 167 ns EOP SE0, nominal clock, both payloads, eight start phases, zero skew | 48/48 decode; completion 63.8–83.0 ns after SE0→J (one-off probe, not part of the bench) |
| `python3 scripts/reuse-check.py .` | clean; the lock keeps the upstream stamp ([DR-0002](../spec/decision-records/DR-0002-falling-edge-sampler-divergence.md)) |

The 12 single-ended shapes and `rx_diff` lagging on both edges went from
10–11 ns to 20–32 ns. The corners and the single-edge `rx_diff` shapes did
not move: they shift the transition the sampler anchors to, which the
[phase budget](check_cdr_phase_budget.py) bounds at 7.73 ns of late margin
shared with the sampling aperture, clock distribution and synchronizer
uncertainty. That is the architecture's limit and is recorded as such.

Open after this record: the differential receiver's delay is recorded at one
common mode on a 1 ns step, not on the 20 ns pad edge or across the 0.8–2.5 V
common-mode range; the 1 ns allowance for it in the derivation is assumed.
The place-and-route record under [`flow/`](../flow/README.md) predates this
RTL change and has not been repeated on it.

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
skew; the clock-offset regression is the [cocotb clock-tolerance bench](#cocotb-regressions),
and the jitter, duty-cycle and response-turnaround regression is a separate
deliverable.

## cocotb regressions

Two cocotb benches run the same integrated top under Icarus Verilog through
cocotb 2.0.1. Both are adapted from the GF180 benches at the commit pinned in
[`reuse.lock.json`](../reuse.lock.json); the adaptation is recorded in
[DR-0004](../spec/decision-records/DR-0004-cocotb-bench-adaptation.md).

| File | What it is |
|---|---|
| `test_usb_utmi_phy.py` | Packet regression: TX wire format against the independent bit model, TX-to-RX loopback, independently driven wire frames, and the stuffed-bit and babble negative controls with recovery |
| `test_usb_rx_clock_tolerance.py` | An independently timed host at 11.970, 12.000 and 12.030 Mb/s, eight start phases, three payload patterns and three lengths, scored on transferred bytes, the RX handshake and packet status |
| `usb_bit_model.py` | The bit-level golden model (NRZI, stuffing), vendored unmodified from GF180 |
| `cocotb_helpers.py` | The shared 48 MHz clock, reset and receiver-input helpers |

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
make on any failed test. `make -C verification` runs the smoke bench and both
modules.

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
  `RxActive` low between them.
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
reference (20834 ps period). Independent DUT clock extremes at 47.88
and 48.12 MHz, including opposing host and DUT rates, remain to be
qualified along with wire jitter and reference-clock duty cycle and
edge displacement under the [target specification](../spec/target-spec.md#qualification-and-evidence).

`USB_RXTOL_GRID=full` adds 1024-byte packets to the matrix and
`USB_RXTOL_OUT=<path>` writes the complete result matrix as JSON, including
the host rate measured from the scheduled timestamps and each SYNC start
phase relative to the DUT clock.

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

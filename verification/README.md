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
It drives one UTMI TX packet, three RX wire packets generated from real delays
at three start phases, and the suspend, bus-reset and attach controls, and it
checks the falling-edge capture schedule against the wire. Replay from the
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

Packet bench, 17 tests:

- Reset state; the SYNC cells K,J,K,J,K,J,K,K; an EOP tail of SE0, SE0, J with
  the line at idle J afterwards.
- Loopback of one byte, of a stuffing-heavy payload, of a payload opening with
  a run of ones (the stuffing scope starts after SYNC), of a payload ending on
  six ones (the trailing stuff bit is sent and removed), and of packets opening
  with the NAK, ACK, STALL and DATA0 PIDs. Every TX packet's wire cells equal
  the model, SYNC through EOP; every byte is accepted on its own rising edge;
  the received bytes equal the sent bytes with no `RxError`.
- Two packets back to back: two wire packets, two receive packets with
  `RxActive` low between them.
- A malformed SYNC never raises `RxActive` or `RxValid`.
- Independently driven wire frames: a correct one is received exactly with
  `LineState` following every cell; a stuffed 0 that is deleted, driven as a 1
  inside a byte, or driven as a 1 in the trailing position raises `RxError`
  six clocks after the violating cell begins, drops `RxActive` on the same
  clock, delivers only the complete payload bytes, holds the error, and the
  next packet is exact with the error cleared at its start of packet. Idle J
  alone raises nothing.
- Babble: a correctly stuffed stream of 2200 bytes is cut by the missing-EOP
  watchdog; a short body followed by idle J with no EOP is aborted as a stuff
  violation once the idle decodes as a seventh one. Each holds `RxActive` for
  the whole watchdog interval or the body, delivers the payload prefix only,
  and recovers on the next packet.

The clock-tolerance bench checks host transitions at all three line rates and
decodes the stimulus back to the payload. It places the first SYNC transition in
eighths of one DUT clock period from a rising edge. The scoreboard rejects
`RxValid` outside `RxActive`, corrupt, truncated or extra bytes, missing SYNC,
stuck `RxActive` and `RxError`. Idle J without SYNC terminates and scores as a
failure. The zero-offset control starts SYNC between a rising and falling edge
and passes every pattern. A host 20% fast fails the ones pattern. The matrix
asserts that all 216 cases pass.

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

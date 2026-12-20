"""cocotb regression of `rtl/sg13g2_usb_utmi_phy.v`'s RX path against a host
whose bit clock is not the DUT's (issue #8; IF-CLK and FS-CDR: +/-2500 ppm).

ADAPTED COPY (workspace REUSE.md; spec/decision-records/DR-0004). The master is
2AMLogic/gf180-usb2-phy `verification/test_usb_rx_clock_tolerance.py` at
`f47c6a04754112e1411bd291d5d1a2dcc73795af`, which *measures* how much offset
that PHY's one-sample-per-clock receiver tolerates and records the matrix. The
SG13G2 receiver instead tracks every transition on the rising edge, captures
four falling-edge samples per bit and re-anchors at each transition, so this
copy *asserts* the issue's grid: every case at 0, +2500 and -2500 ppm passes,
with the bytes and the packet status scored.

Kept from the master: the independent host model (timed cocotb events at
absolute simulator times, never derived from DUT edges), the separate per-clock
monitor sampling on the falling edge, the conventions below, the payload
patterns and lengths, the eight start phases, the exact-rational absolute
deadlines, the scoreboard and its sensitivity test, the pure-model harness
checks and the JSON result matrix.

Adapted: the device bit period is four `clk_48m` cycles (83336 ps) rather than
GF180's 12 MHz bit-time clock (83334 ps); the receiver inputs are
`rx_diff`/`rx_dp`/`rx_dm`; reset goes through the shared helper; the grid is the
three asserted offsets instead of a wider characterization list; and the matrix
is a pass/fail regression. The harness's "must fail" control is the all-ones
pattern at an offset far outside the specified window: because every transition
re-anchors the capture, a line that toggles each cell is nearly rate-insensitive,
while a six-ones run is the first thing to lose its capture.

Conventions (stated once, used everywhere):

* Relative offset: `ppm = 1e6 * (f_host / f_dev - 1)`; the host bit period is
  `T_dev / (1 + ppm/1e6)`. Positive = host faster than the device.
* `T_dev` is the DUT's own bit period, four 48 MHz reference cycles. The bench
  reference is 20834 ps (47.99846 MHz, so the picosecond grid holds a whole half
  period), which puts `T_dev` 33 ppm below the nominal 12 Mb/s 83333.33 ps in
  every case alike, two orders of magnitude inside the window.
* Timing uses absolute deadlines: transition k of a case is scheduled at
  `t0 + round(k * T_dev / ratio)` computed in exact rational arithmetic, so
  per-bit rounding never accumulates into a frequency error (<= 0.5 ps absolute
  error at the 1 ps simulator precision).
* Phase: host bit boundaries sit at `phase * T_dev` after a DUT rising clock
  edge. Phase 0 puts the first host edge coincident with a DUT edge (cocotb
  applies the host write in the same time step; the DUT sampling order is then
  scheduler-dependent and is NOT claimed). Since the offset walks the host edges
  across the DUT sampling instants, later edges in a nonzero-ppm case pass
  through every effective phase anyway.
* Frame per case: idle J, unstuffed SYNC (KJKJKJKK), payload-only bit stuffing
  (incl. the #7.1.9 trailing stuff bit), two host bit periods of SE0, one host
  bit period of J. The PHY treats payload bytes as opaque.
* Pass = DataIn bytes exactly equal the payload (no missing, extra, or altered
  byte), RxActive rose and returned low, RxError never asserted. Anything else
  is a failure; RxError low does NOT imply pass.

Environment:
  USB_RXTOL_GRID=full   run the whole grid (lengths 1,8,64,1024);
                         default is the reduced regression grid (1,8,64)
  USB_RXTOL_OUT=<path>  write the complete result matrix as JSON
"""

import json
import os
import random
from fractions import Fraction

import cocotb
from cocotb.triggers import FallingEdge, Timer
from cocotb.utils import get_sim_time
from cocotb_helpers import (
    BIT_PERIOD_PS,
    CLK_PERIOD_PS,
    SE0,
    J,
    K,
    reset,
    set_line,
    start_clock,
)
from usb_bit_model import bit_destuff, bit_stuff, nrzi_decode, nrzi_encode

SYNC_BYTE = 0x80

IDLE_BITS = 8  # host idle-J bit periods before SYNC
DRAIN_CLOCKS = 40  # DUT clocks observed after the host frame ends
SEED = 1

# Offsets: (label, ratio f_host/f_dev as an exact Fraction). The issue's grid.
PPM_GRID = [0, 2500, -2500]
OFFSETS = [(f"{p:+d}", 1 + Fraction(p, 10**6)) for p in PPM_GRID]
PHASES = [Fraction(i, 8) for i in range(8)]
PATTERNS = ["ones", "zeros", "mixed"]
LENGTHS_REDUCED = [1, 8, 64]
LENGTHS_FULL = [1, 8, 64, 1024]
# Harness sensitivity control: a host 20% fast closes the sixth cell of a
# six-ones run before the falling-edge capture reads it, so the all-ones
# pattern cannot pass. Far outside the specified +/-2500 ppm window.
CONTROL_FAST = Fraction(120, 100)


def ppm_of(ratio):
    return float((ratio - 1) * 10**6)


def make_payload(pattern, nbytes):
    if pattern == "ones":
        return [0xFF] * nbytes
    if pattern == "zeros":
        return [0x00] * nbytes
    rng = random.Random(SEED * 100003 + nbytes)
    return [rng.randrange(256) for _ in range(nbytes)]


def byte_bits(byte):
    return [(byte >> i) & 1 for i in range(8)]


def payload_bits(payload):
    bits = []
    for b in payload:
        bits += byte_bits(b)
    return bits


def host_states(payload):
    """Per-host-bit-period (dp, dm) list: idle, SYNC, payload, SE0 x2, J."""
    stuffed, _flags = bit_stuff(payload_bits(payload))
    line = nrzi_encode(byte_bits(SYNC_BYTE) + stuffed)
    to_dpdm = lambda b: J if b else K
    return ([J] * IDLE_BITS + [to_dpdm(b) for b in line] + [SE0, SE0, J]), len(stuffed)


def schedule(states, ratio, t0_ps, period_ps=BIT_PERIOD_PS):
    """Absolute-deadline transition list [(time_ps, state)] for `states`.

    Bit k starts at t0 + round(k * period / ratio), exact rational math.
    Only level changes are emitted (the first period always is).
    """
    out = []
    prev = None
    for k, st in enumerate(states):
        if st != prev:
            t = t0_ps + round(Fraction(k * period_ps) / ratio)
            out.append((t, st))
            prev = st
    return out


def score(expected, got_bytes, rx_active_seen, rx_active_end_low, rx_error_seen):
    """Scoreboard: returns (passed, reason, first_mismatch_index)."""
    first = None
    for i, (e, g) in enumerate(zip(expected, got_bytes)):
        if e != g:
            first = i
            break
    if not rx_active_seen:
        return False, "no_rx_active(sync_not_recognized)", first
    if first is None and len(got_bytes) < len(expected):
        first = len(got_bytes)
        return False, "truncated", first
    if first is None and len(got_bytes) > len(expected):
        return False, "extra_bytes", len(expected)
    if first is not None:
        return False, "corrupt_byte", first
    if not rx_active_end_low:
        return False, "rx_active_stuck_high", None
    if rx_error_seen:
        return False, "rx_error_asserted", None
    return True, "ok", None


async def _host(dut, transitions):
    """Independent host: drives the receiver inputs at absolute times; no DUT waits."""
    for t, cell in transitions:
        now = get_sim_time("ps")
        if t > now:
            await Timer(t - now, unit="ps")
        set_line(dut, cell)


async def run_case(dut, payload, ratio, phase):
    """One frame. Returns the measured-result dict (never asserts)."""
    await reset(dut)
    states, stuffed_len = host_states(payload)
    now = int(get_sim_time("ps"))
    # First host edge at the next DUT rising edge (multiples of the clock
    # period; the clock starts at t=0) plus the phase offset, after margin.
    next_edge = ((now // CLK_PERIOD_PS) + 3) * CLK_PERIOD_PS
    t0 = next_edge + round(phase * BIT_PERIOD_PS)
    trans = schedule(states, ratio, t0)
    frame_end = t0 + round(Fraction(len(states) * BIT_PERIOD_PS) / ratio)
    cycles = (frame_end - now) // CLK_PERIOD_PS + DRAIN_CLOCKS

    cocotb.start_soon(_host(dut, trans))

    rx_bytes = []
    active_seen = False
    err_seen = False
    last_active = 0
    for _ in range(cycles):
        await FallingEdge(dut.clk_48m)
        if int(dut.RxValid.value):
            rx_bytes.append(int(dut.DataIn.value))
        last_active = int(dut.RxActive.value)
        active_seen = active_seen or bool(last_active)
        err_seen = err_seen or bool(int(dut.RxError.value))

    ok, reason, first = score(payload, rx_bytes, active_seen, not last_active, err_seen)
    return {
        "pass": ok,
        "reason": reason,
        "first_mismatch_index": first,
        "expected_bytes": len(payload),
        "received_bytes": len(rx_bytes),
        "rx_active_seen": active_seen,
        "rx_active_ended": not last_active,
        "rx_error_seen": err_seen,
        "stuffed_wire_bits": stuffed_len,
        "host_bit_periods": len(states),
        "achieved_host_period_ps": float(Fraction(BIT_PERIOD_PS) / ratio),
        "requested_ratio": float(ratio),
        "requested_ppm": ppm_of(ratio),
        "first_edge_ps": t0,
        "last_edge_ps": trans[-1][0],
        "achieved_ratio": (len(states) - 1)
        * BIT_PERIOD_PS
        / (trans[-1][0] - trans[0][0]),
    }


# ---------------------------------------------------------------- harness


@cocotb.test()
async def test_stimulus_model(dut):
    """Pure-model checks that need no DUT: the host waveform decodes back to
    the payload at ideal bit centers, its edges lie on the requested
    (ratio-scaled) grid within rounding, and rounding does not accumulate."""
    for pattern in PATTERNS:
        for nbytes in (1, 8, 64):
            payload = make_payload(pattern, nbytes)
            states, stuffed_len = host_states(payload)
            # Ideal-center decode: strip idle, SE0 tail; SYNC; destuff.
            body = states[IDLE_BITS:-3]
            assert all(s in (J, K) for s in body)
            line = [1 if s == J else 0 for s in body]
            decoded = nrzi_decode(line)
            assert decoded[:8] == byte_bits(SYNC_BYTE)
            data, errs = bit_destuff(decoded[8:])
            assert not errs
            assert data == payload_bits(payload), (pattern, nbytes)
            assert len(decoded) - 8 == stuffed_len
            assert states[-3:] == [SE0, SE0, J]
    # Timing: absolute deadlines, no drift. Check on the longest frame at an
    # extreme ratio.
    payload = make_payload("zeros", 1024)
    states, _ = host_states(payload)
    for _label, ratio in OFFSETS:
        trans = schedule(states, ratio, 1_000_000)
        starts = {}
        prev = None
        for i, st in enumerate(states):
            if st != prev:
                starts[i] = st
                prev = st
        for (t, _st), (i, _s2) in zip(trans, starts.items()):
            ideal = 1_000_000 + Fraction(i * BIT_PERIOD_PS) / ratio
            assert abs(t - ideal) <= Fraction(1, 2), (ratio, i, t, float(ideal))
    # Sign convention: positive ppm means host faster => shorter period.
    fast = schedule([J, K], 1 + Fraction(5000, 10**6), 0)
    slow = schedule([J, K], 1 - Fraction(5000, 10**6), 0)
    assert fast[1][0] < BIT_PERIOD_PS < slow[1][0]
    assert abs(ppm_of(1 + Fraction(2500, 10**6)) - 2500) < 1e-9
    assert abs(ppm_of(1 - Fraction(2500, 10**6)) + 2500) < 1e-9


@cocotb.test()
async def test_scoreboard_detects_faults(dut):
    """The scoreboard must fail corrupt/missing/extra bytes even with RxError
    low and RxActive well-behaved, and a never-recognized SYNC."""
    exp = [1, 2, 3, 4]
    assert score(exp, [1, 2, 3, 4], True, True, False)[0]
    assert score(exp, [1, 2, 9, 4], True, True, False) == (False, "corrupt_byte", 2)
    assert score(exp, [1, 2, 3], True, True, False) == (False, "truncated", 3)
    assert score(exp, [1, 2, 3, 4, 5], True, True, False) == (False, "extra_bytes", 4)
    assert not score(exp, [], False, True, False)[0]
    assert not score(exp, exp, True, False, False)[0]
    assert not score(exp, exp, True, True, True)[0]


@cocotb.test()
async def test_missing_sync_terminates(dut):
    """Idle J only (no SYNC): the case terminates in finite time and is
    reported as a failure, not a hang or a pass."""
    await start_clock(dut)
    await reset(dut)
    # The line stays at idle J (set by reset): no SYNC ever appears.
    cycles = 120
    rx_bytes, active = [], False
    for _ in range(cycles):
        await FallingEdge(dut.clk_48m)
        if int(dut.RxValid.value):
            rx_bytes.append(int(dut.DataIn.value))
        active = active or bool(int(dut.RxActive.value))
    res = score([0xA5], rx_bytes, active, True, False)
    assert res == (False, "no_rx_active(sync_not_recognized)", None), res


@cocotb.test()
async def test_zero_offset_control(dut):
    """Control: zero offset at a noncoincident phase must match every byte.
    A failure here means the harness (not the tolerance) is broken."""
    await start_clock(dut)
    for pattern in PATTERNS:
        for nbytes in LENGTHS_REDUCED:
            res = await run_case(
                dut, make_payload(pattern, nbytes), Fraction(1), Fraction(1, 2)
            )
            assert res["pass"], (pattern, nbytes, res)
    # Control for the control: the harness must also be able to see a
    # failure -- a host 20% fast cannot deliver the all-ones pattern.
    res = await run_case(dut, make_payload("ones", 64), CONTROL_FAST, Fraction(1, 2))
    assert not res["pass"], res


@cocotb.test()
async def test_tolerance_matrix(dut):
    """The issue's grid: every combination of offset (0, +2500, -2500 ppm),
    start phase, payload pattern and length must pass the byte and status
    scoreboard. The complete matrix is logged and written to USB_RXTOL_OUT
    when set."""
    await start_clock(dut)
    lengths = (
        LENGTHS_FULL if os.environ.get("USB_RXTOL_GRID") == "full" else LENGTHS_REDUCED
    )
    results = []
    for label, ratio in OFFSETS:
        for phase in PHASES:
            for pattern in PATTERNS:
                for nbytes in lengths:
                    res = await run_case(
                        dut, make_payload(pattern, nbytes), ratio, phase
                    )
                    res.update(
                        offset=label,
                        phase_eighths=int(phase * 8),
                        pattern=pattern,
                        post_sync_bytes=nbytes,
                        seed=SEED,
                    )
                    results.append(res)
    expected_cases = len(OFFSETS) * len(PHASES) * len(PATTERNS) * len(lengths)
    assert len(results) == expected_cases

    summary = {}
    for r in results:
        key = (r["offset"], r["post_sync_bytes"])
        s = summary.setdefault(key, [0, 0])
        s[0] += r["pass"]
        s[1] += 1
    lines = ["offset  bytes  passed/total(over phases x patterns)"]
    for (off, n), (p, t) in sorted(
        summary.items(), key=lambda kv: (kv[0][1], kv[0][0])
    ):
        lines.append(f"{off:>26s} {n:5d}  {p}/{t}")
    dut._log.info("RX clock-tolerance matrix summary\n" + "\n".join(lines))

    failures = [
        (
            r["offset"],
            r["phase_eighths"],
            r["pattern"],
            r["post_sync_bytes"],
            r["reason"],
        )
        for r in results
        if not r["pass"]
    ]
    assert not failures, (
        f"{len(failures)} of {len(results)} cases failed: {failures[:10]}"
    )

    out = os.environ.get("USB_RXTOL_OUT")
    if out:
        doc = {
            "schema": "usb-rx-clock-tolerance-matrix/1",
            "convention": "ppm = 1e6*(f_host/f_dev - 1); host period = T_dev/(1+ppm/1e6)",
            "clock_period_ps": CLK_PERIOD_PS,
            "device_period_ps": BIT_PERIOD_PS,
            "simulator_precision": "1 ps",
            "grid": "full" if lengths == LENGTHS_FULL else "reduced",
            "asserted": True,
            "cases": results,
        }
        _write_matrix(out, doc)


def _write_matrix(out, doc):
    with open(out, "w") as f:
        json.dump(doc, f, indent=1)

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
absolute simulator times after start alignment), the separate per-clock
monitor sampling on the falling edge, the conventions below, the payload
patterns and lengths, the eight start phases, the exact-rational absolute
deadlines, the scoreboard and its sensitivity test, the pure-model harness
checks and the JSON result matrix.

Adapted: the device bit period is four `clk_48m` cycles (83336 ps) rather than
GF180's 12 MHz bit-time clock (83334 ps); the receiver inputs are
`rx_diff`/`rx_dp`/`rx_dm`; reset goes through the shared helper; the grid is the
three asserted offsets instead of a wider characterization list; and the matrix
is a pass/fail regression. The harness's "must fail" control uses long runs of
ones at an offset far outside the specified window: because every transition
re-anchors the capture, a line that toggles each cell is nearly rate-insensitive,
while a six-ones run is the first thing to lose its capture.

Conventions (stated once, used everywhere):

* Relative offset: `ppm = 1e6 * (f_host / 12 MHz - 1)`. The host bit
  period is `T_nominal / (1 + ppm/1e6)`, where `T_nominal` is the exact
  reciprocal of 12 Mb/s. The three host rates are 12.000, 12.030 and
  11.970 Mb/s. The DUT clock independently uses 20834 ps (47.99846 MHz)
  so its half period is a whole picosecond.
* Timing uses absolute deadlines: transition k of a case is scheduled at
  `t0 + round(k * T_nominal / ratio)` computed in exact rational arithmetic, so
  per-bit rounding never accumulates into a frequency error (<= 0.5 ps absolute
  error at the 1 ps simulator precision).
* Phase: the first SYNC transition is placed in eighths of one `clk_48m`
  period from an observed rising edge. At phase 0 the host write and DUT
  rising edge share a simulator time step. Later host edges follow the
  independent bit period.
* Frame per case: idle J, unstuffed SYNC (KJKJKJKK), stuffing counted from the
  final SYNC one through the payload (including any trailing stuff bit), two
  host bit periods of SE0, and one of J. The PHY treats payload bytes as opaque.
* Pass = RxValid only occurs with RxActive, transferred DataIn bytes exactly
  equal the payload in one uninterrupted RxActive interval, RxActive returns
  low, and RxError stays low.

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
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from cocotb_helpers import (
    BIT_PERIOD_PS,
    CLK_PERIOD_PS,
    SE0,
    J,
    K,
    RxPacketMonitor,
    reset,
    set_line,
    start_clock,
)
from usb_bit_model import bit_destuff, bit_stuff, nrzi_decode, nrzi_encode

SYNC_BYTE = 0x80
PS_PER_SECOND = 10**12
NOMINAL_HOST_RATE_BPS = 12_000_000
NOMINAL_HOST_PERIOD_PS = Fraction(PS_PER_SECOND, NOMINAL_HOST_RATE_BPS)

IDLE_BITS = 8  # host idle-J bit periods before SYNC
DRAIN_CLOCKS = 40  # DUT clocks observed after the host frame ends
SEED = 1

# Offsets: (label, ratio to nominal 12 Mb/s as an exact Fraction).
PPM_GRID = [0, 2500, -2500]
OFFSETS = [(f"{p:+d}", 1 + Fraction(p, 10**6)) for p in PPM_GRID]
PHASES = range(8)  # eighths of one DUT clock period
PATTERNS = ["ones", "zeros", "mixed"]
LENGTHS_REDUCED = [1, 8, 64]
LENGTHS_FULL = [1, 8, 64, 1024]
# Harness sensitivity control: a host 20% fast closes the sixth cell of a
# six-ones run before the falling-edge capture reads it, corrupting the
# long-run control. Far outside the specified +/-2500 ppm window.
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
    sync = byte_bits(SYNC_BYTE)
    stuffed, _flags = bit_stuff(sync + payload_bits(payload))
    line = nrzi_encode(stuffed)
    states = [J] * IDLE_BITS + [J if b else K for b in line] + [SE0, SE0, J]
    return states, len(stuffed) - len(sync)


def schedule(states, host_period_ps, t0_ps):
    """Absolute-deadline transition list [(time_ps, state)] for `states`.

    Bit k starts at t0 + round(k * host_period_ps), exact rational math.
    Only level changes are emitted (the first period always is).
    """
    out = []
    prev = None
    for k, st in enumerate(states):
        if st != prev:
            t = t0_ps + round(k * host_period_ps)
            out.append((t, st))
            prev = st
    return out


def score(expected, rx, rx_error_seen):
    """Score one host frame against the observed controller packets."""
    if rx.valid_outside_active:
        return False, "rx_valid_outside_active", None
    if not rx.packets:
        return False, "no_rx_active(sync_not_recognized)", None
    if len(rx.packets) != 1:
        return False, "multiple_rx_active_intervals", None
    (got_bytes,) = rx.packets
    first = None
    for i, (e, g) in enumerate(zip(expected, got_bytes)):
        if e != g:
            first = i
            break
    if first is None and len(got_bytes) < len(expected):
        first = len(got_bytes)
        return False, "truncated", first
    if first is None and len(got_bytes) > len(expected):
        return False, "extra_bytes", len(expected)
    if first is not None:
        return False, "corrupt_byte", first
    if rx.active:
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


async def _receive(dut, cycles, payload):
    rx = RxPacketMonitor()
    err_seen = False
    for _ in range(cycles):
        # Registered outputs here are what the controller sees at the next
        # rising edge. Sample active and valid together for every byte.
        await FallingEdge(dut.clk_48m)
        active = int(dut.RxActive.value)
        valid = int(dut.RxValid.value)
        rx.sample(active, dut.DataIn.value if valid else None)
        err_seen = err_seen or bool(int(dut.RxError.value))

    ok, reason, first = score(payload, rx, err_seen)
    return {
        "pass": ok,
        "reason": reason,
        "first_mismatch_index": first,
        "expected_bytes": len(payload),
        "received_bytes": sum(len(packet) for packet in rx.packets),
        "rx_active_intervals": len(rx.packets),
        "rx_active_seen": bool(rx.packets),
        "rx_active_ended": not rx.active,
        "rx_error_seen": err_seen,
        "rx_valid_outside_active": rx.valid_outside_active,
    }


async def run_case(dut, payload, ratio, phase_eighths):
    """Drive one independently timed frame and return the measured result."""
    await reset(dut)
    await RisingEdge(dut.clk_48m)
    anchor_ps = int(get_sim_time("ps"))
    states, stuffed_len = host_states(payload)
    host_period_ps = NOMINAL_HOST_PERIOD_PS / ratio
    idle_ps = round(IDLE_BITS * host_period_ps)
    phase_ps = round(Fraction(phase_eighths * CLK_PERIOD_PS, 8))
    # Leave room for the initial idle J before the phased J-to-K transition.
    sop_ref_ps = anchor_ps + (idle_ps // CLK_PERIOD_PS + 2) * CLK_PERIOD_PS
    t0 = sop_ref_ps + phase_ps - idle_ps
    trans = schedule(states, host_period_ps, t0)
    frame_end = t0 + round(len(states) * host_period_ps)
    cycles = (frame_end - anchor_ps) // CLK_PERIOD_PS + DRAIN_CLOCKS

    cocotb.start_soon(_host(dut, trans))
    reception = await _receive(dut, cycles, payload)

    first_ps, sop_ps, last_ps = trans[0][0], trans[1][0], trans[-1][0]
    # The final SE0-to-J transition is at the start of the last bit period.
    achieved_period_ps = Fraction(last_ps - first_ps, len(states) - 1)
    return {
        **reception,
        "stuffed_wire_bits": stuffed_len,
        "host_bit_periods": len(states),
        "achieved_host_period_ps": float(achieved_period_ps),
        "achieved_host_mbps": float(PS_PER_SECOND / achieved_period_ps / 10**6),
        "requested_ratio": float(ratio),
        "requested_ppm": ppm_of(ratio),
        "first_edge_ps": first_ps,
        "last_edge_ps": last_ps,
        "frame_end_ps": frame_end,
        "achieved_ratio": float(NOMINAL_HOST_PERIOD_PS / achieved_period_ps),
        "phase_eighths": phase_eighths,
        "sop_ps": sop_ps,
        "sop_phase_ps": (sop_ps - anchor_ps) % CLK_PERIOD_PS,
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
            # Decode between idle and EOP, keeping SYNC in the destuffer history.
            body = states[IDLE_BITS:-3]
            assert all(s in (J, K) for s in body)
            line = [1 if s == J else 0 for s in body]
            decoded = nrzi_decode(line)
            assert decoded[:8] == byte_bits(SYNC_BYTE)
            data, errs = bit_destuff(decoded)
            assert not errs
            assert data == byte_bits(SYNC_BYTE) + payload_bits(payload), (pattern, nbytes)
            if pattern == "ones":
                assert body[8:17] == [K] * 5 + [J] * 4
            assert len(decoded) - 8 == stuffed_len
            assert states[-3:] == [SE0, SE0, J]
    # Check all transition deadlines against the three wire rates in the spec,
    # independently of the nominal period used by the scheduler.
    payload = make_payload("zeros", 1024)
    states, _ = host_states(payload)
    starts = [i for i, st in enumerate(states) if i == 0 or st != states[i - 1]]
    spec_rates_bps = {"+0": 12_000_000, "+2500": 12_030_000, "-2500": 11_970_000}
    assert {label for label, _ratio in OFFSETS} == spec_rates_bps.keys()
    for label, ratio in OFFSETS:
        trans = schedule(states, NOMINAL_HOST_PERIOD_PS / ratio, 1_000_000)
        for (t, state), i in zip(trans, starts, strict=True):
            ideal = 1_000_000 + Fraction(i * PS_PER_SECOND, spec_rates_bps[label])
            assert state == states[i]
            assert abs(t - ideal) <= Fraction(1, 2), (ratio, i, t, float(ideal))


@cocotb.test()
async def test_scoreboard_detects_faults(dut):
    """Check byte mismatches, bad handshakes and invalid packet status."""
    exp = [1, 2, 3, 4]

    def observe(samples):
        rx = RxPacketMonitor()
        for active, data in samples:
            rx.sample(active, data)
        return rx

    def packet(data):
        return observe([(True, b) for b in data] + [(False, None)])

    assert score(exp, packet(exp), False)[0]
    assert score(exp, packet([1, 2, 9, 4]), False) == (False, "corrupt_byte", 2)
    assert score(exp, packet([1, 2, 3]), False) == (False, "truncated", 3)
    assert score(exp, packet([1, 2, 3, 4, 5]), False) == (False, "extra_bytes", 4)
    assert not score(exp, observe([(False, None)]), False)[0]
    assert not score(exp, observe([(True, b) for b in exp]), False)[0]
    assert not score(exp, packet(exp), True)[0]
    outside = packet(exp)
    outside.sample(False, 0)
    assert score(exp, outside, False) == (False, "rx_valid_outside_active", None)

    # Only RxActive changes on the clock between two valid transfers.
    continuous = observe([(True, 1), (True, None), (True, 2), (False, None)])
    assert score([1, 2], continuous, False) == (True, "ok", None)
    split = observe([(True, 1), (False, None), (True, 2), (False, None)])
    assert split.packets == [[1], [2]]
    assert score([1, 2], split, False) == (False, "multiple_rx_active_intervals", None)

    empty_tail = packet(exp)
    empty_tail.sample(True, None)
    empty_tail.sample(False, None)
    assert score(exp, empty_tail, False) == (False, "multiple_rx_active_intervals", None)


@cocotb.test()
async def test_missing_sync_terminates(dut):
    """Idle J only (no SYNC): the case terminates in finite time and is
    reported as a failure, not a hang or a pass."""
    await start_clock(dut)
    await reset(dut)
    # The line stays at idle J (set by reset): no SYNC ever appears.
    res = await _receive(dut, 120, [0xA5])
    assert not res["pass"] and res["reason"] == "no_rx_active(sync_not_recognized)", res


@cocotb.test()
async def test_zero_offset_control(dut):
    """Control: zero offset at a noncoincident phase must match every byte.
    This also checks the nominal-rate receiver against the wire model."""
    await start_clock(dut)
    for pattern in PATTERNS:
        for nbytes in LENGTHS_REDUCED:
            res = await run_case(
                dut, make_payload(pattern, nbytes), Fraction(1), phase_eighths=2
            )
            assert 0 < res["sop_phase_ps"] < CLK_PERIOD_PS // 2, res
            assert res["pass"], (pattern, nbytes, res)


@cocotb.test()
async def test_excessive_host_rate_loses_data(dut):
    """Use the same long runs at both rates to isolate sampling sensitivity."""
    await start_clock(dut)
    # The initial zero separates these runs from the final SYNC one.
    payload = [0xFE] + [0xFF] * 63
    nominal = await run_case(dut, payload, Fraction(1), phase_eighths=2)
    assert nominal["pass"], nominal
    res = await run_case(dut, payload, CONTROL_FAST, phase_eighths=2)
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
        for phase_eighths in PHASES:
            for pattern in PATTERNS:
                for nbytes in lengths:
                    res = await run_case(
                        dut, make_payload(pattern, nbytes), ratio, phase_eighths
                    )
                    res.update(
                        offset=label,
                        pattern=pattern,
                        post_sync_bytes=nbytes,
                        seed=SEED,
                    )
                    results.append(res)
    expected_cases = len(OFFSETS) * len(PHASES) * len(PATTERNS) * len(lengths)
    assert len(results) == expected_cases
    expected_phases_ps = {round(Fraction(p * CLK_PERIOD_PS, 8)) for p in PHASES}
    assert len(expected_phases_ps) == len(PHASES)
    for label, _ratio in OFFSETS:
        actual_phases_ps = {r["sop_phase_ps"] for r in results if r["offset"] == label}
        assert actual_phases_ps == expected_phases_ps, (label, actual_phases_ps)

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
    out = os.environ.get("USB_RXTOL_OUT")
    if out:
        doc = {
            "schema": "usb-rx-clock-tolerance-matrix/2",
            "convention": "ppm = 1e6*(f_host/12 MHz - 1)",
            "clock_period_ps": CLK_PERIOD_PS,
            "dut_bit_period_ps": BIT_PERIOD_PS,
            "nominal_host_rate_bps": NOMINAL_HOST_RATE_BPS,
            "phase_convention": (
                "first SYNC transition, in eighths of one clk_48m period after a rising edge"
            ),
            "simulator_precision": "1 ps",
            "grid": "full" if lengths == LENGTHS_FULL else "reduced",
            "asserted": True,
            "cases": results,
        }
        _write_matrix(out, doc)

    assert not failures, (
        f"{len(failures)} of {len(results)} cases failed: {failures[:10]}"
    )


def _write_matrix(out, doc):
    with open(out, "w") as f:
        json.dump(doc, f, indent=1)

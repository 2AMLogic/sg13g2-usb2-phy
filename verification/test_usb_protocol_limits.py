"""cocotb regression for the protocol limits of `rtl/sg13g2_usb_utmi_phy.v`
that the packet and clock-tolerance benches leave open (issue #31).

A local bench for this repository (no upstream master). It shares the
independent host frame, payload patterns and RX scoreboard of
`test_usb_rx_clock_tolerance.py`, and drives the same integrated top under
Icarus Verilog. Each test names the rows of
[`spec/target-spec.md`](../spec/target-spec.md) it checks in its docstring.

What the other benches hold fixed, this one sweeps:

* **IF-CLK, FS-CDR.** The DUT clock at 47.88, 48.00 and 48.12 MHz, each with
  a 45% and a 55% high time, crossed with the host at 11.970, 12.000 and
  12.030 Mb/s and with wire jitter at the Table 7-9 limits. cocotb's
  `Clock` needs an even whole-picosecond period, which cannot express
  47.88 or 48.12 MHz, so `RefClock` places every edge at its exact rational
  time and `test_if_clk_reference_periods` records the periods the
  simulator actually ran.
* **FS-FRAME, IF-BYTE.** The response turnaround, measured from the
  incoming EOP SE0->J to the outgoing SOP J->K, with the earliest and the
  latest controller offer the specification allows.
* **FS-FRAME.** The minimum gap between two packets the PHY sends back to
  back.
* **BUS-RESET.** A bus reset during a transmission: the driver releases,
  the packet is dropped and the next packet is complete.

Conventions (those of the clock-tolerance bench apply too):

* All times are integer picoseconds. A DUT clock of mean rate `f` puts
  rising edge `k` at `origin + round(k / f)`, so rounding never
  accumulates into a rate error.
* `Tmax = 1 / 47.88 MHz + 0.25 ns` is the longest IF-CLK period the
  specification allocates against, whatever clock a case runs.
* One response bit time is four DUT clock periods of the *responding*
  device, "the response's actual mean bit period" of FS-FRAME.
* Wire jitter displaces successive transitions by a repeating pattern of
  `d_k`, so the interval between adjacent transitions is `B + d_k - d_(k-1)`
  and the interval between transitions two cells apart is
  `2 B + d_k - d_(k-2)`, with `B` the host's actual bit period. The source
  rate error is therefore counted once, in `B`, as the "4x sampling
  budget" requires.
* The receiver inputs `rx_*` and the driver outputs `tx_*` are the digital
  boundary. Driver and receiver delays are not simulated.
* Host packets carry the USB PID bytes. The CRC fields come from the
  bench's own LFSRs; the PHY treats them as payload and does not check
  them.

Assumption of the reset bench: the host's reset is modeled by driving
`rx_*` to clean SE0 while `tx_en` is high. That is a bench model of the
bus, not an electrical claim about two drivers on one pair.

Where the specification gives no number (the release latency after
`bus_reset`, and the gap between the PHY's own packets) the test records
what it measured and holds the design to a value proposed for review in
the pull request, named `PROPOSED_*` here.

Environment:
  USB_LIMITS_GRID=full    8 start phases and 3 payload patterns per cell
                          (default: 4 phases, 2 patterns)
  USB_LIMITS_OUT=<path>   write every result as JSON
"""

import json
import os
from fractions import Fraction

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from cocotb_helpers import SE0, J, K, RxPacketMonitor, reset, set_line
from test_usb_rx_clock_tolerance import host_states, make_payload, score
from usb_bit_model import bit_destuff, bit_stuff, nrzi_decode, nrzi_encode

PS_PER_SECOND = 10**12


def now_ps():
    """The simulator time as an integer number of picoseconds."""
    return int(get_sim_time("ps"))
# What USB's CRC5 and CRC16 shift registers hold after a correct field,
# in the bit-reflected form these right-shifting LFSRs use (the
# specification writes the residues as 01100 and 1000 0000 0000 0000).
CRC5_RESIDUE = 0x06
CRC16_RESIDUE = 0xB001

# spec/target-spec.md, IF-CLK: 48 MHz +/-2500 ppm mean frequency error.
DEVICE_HZ = {"47.88": 47_880_000, "48.00": 48_000_000, "48.12": 48_120_000}
# spec/target-spec.md, FS-CDR: host rate 11.970-12.030 Mb/s.
HOST_BPS = {"11.970": 11_970_000, "12.000": 12_000_000, "12.030": 12_030_000}
# spec/target-spec.md, IF-CLK: high time 45-55% of each period.
DUTIES = [("45%", Fraction(45, 100)), ("55%", Fraction(55, 100))]
PERIOD_TOLERANCE_PS = 250  # IF-CLK: each period within Tref +/- 0.25 ns
TMAX_PS = Fraction(PS_PER_SECOND, 47_880_000) + PERIOD_TOLERANCE_PS
# spec/target-spec.md, "Response turnaround": allocations in Tmax.
COMPLETION_TMAX = 6
OFFER_TO_SOP_TMAX = 10
PAD_TO_PAD_TMAX = 24
CONTROLLER_OFFER_EDGES = 8  # IF-BYTE: first byte by the eighth edge after completion
# spec/target-spec.md, FS-FRAME: device response, in response bit times.
RESPONSE_BITS_MIN = Fraction(2)
RESPONSE_BITS_MAX = Fraction(13, 2)
# Table 7-9 receiver jitter, in picoseconds, and the displacements that sit
# exactly on them: consecutive = d_k - d_(k-1), paired = d_k - d_(k-2).
CONSECUTIVE_LIMIT_PS = 18_500
PAIRED_LIMIT_PS = 9_000
JITTER_PS = {
    "none": (0,),
    "consec+": (9_250, -9_250),
    "consec-": (-9_250, 9_250),
    "paired+": (4_500, 4_500, -4_500, -4_500),
    "paired-": (-4_500, -4_500, 4_500, 4_500),
    "mixed": (0, 18_500, 9_000, 9_500),
}
# Negative control: consecutive intervals of B +/- 40 ns, well past the limit.
EXCESSIVE_JITTER_PS = (20_000, -20_000)

IDLE_BITS = 8  # host idle-J bit periods before SYNC
DRAIN_CLOCKS = 40
SYNC_CELLS = [K, J, K, J, K, J, K, K]
RESET_HOLD_CLOCKS = 240  # 5 us of SE0 after detection; a host reset lasts 10 ms

# BUS-RESET says "release the driver" and names no latency after the 2.5 us
# detection. Proposal under review: the driver is released on the clock edge
# that reports bus_reset. The test asserts it and records the measured latency.
PROPOSED_RELEASE_CLOCKS = 0

PATTERNS_REDUCED = ["ones", "zeros"]
PATTERNS_FULL = ["ones", "zeros", "mixed"]
PHASES_REDUCED = [0, 2, 4, 6]
PHASES_FULL = list(range(8))

# Matrix cells recorded as failing, with the reason. A cell listed here that
# fails is reported as a known failure and the test passes; one that passes,
# or any unlisted failure, fails the test. An empty table requires every
# cell to pass.
KNOWN_FAILING_CELLS = {}


def ppm_off(hz):
    return float((Fraction(hz, 48_000_000) - 1) * 10**6)


class RefClock:
    """`clk_48m` at an exact mean rate and high-time fraction."""

    def __init__(self, dut, hz, duty=Fraction(1, 2)):
        self.dut = dut
        self.hz = hz
        self.period = Fraction(PS_PER_SECOND, hz)
        self.high = self.period * duty
        self.origin = 0
        self.index = -1  # index of the most recent rising edge
        self.handle = None

    def rising(self, k):
        return self.origin + round(k * self.period)

    def falling(self, k):
        return self.origin + round(k * self.period + self.high)

    def start(self):
        self.dut.clk_48m.value = 0
        self.origin = now_ps() + 3
        self.handle = cocotb.start_soon(self._run())

    def stop(self):
        if self.handle is not None:
            self.handle.kill()
            self.handle = None

    async def _at(self, t):
        now = now_ps()
        assert t >= now, f"clock generator fell behind at {t} ps (now {now})"
        if t > now:
            await Timer(t - now, unit="ps")

    async def _run(self):
        k = 0
        while True:
            await self._at(self.rising(k))
            self.index = k
            self.dut.clk_48m.value = 1
            await self._at(self.falling(k))
            self.dut.clk_48m.value = 0
            k += 1


_CLOCK = None


async def use_clock(dut, hz, duty=Fraction(1, 2)):
    """Run `clk_48m` at `hz` with high-time fraction `duty`; replaces any
    clock an earlier case started."""
    global _CLOCK
    if _CLOCK is not None:
        _CLOCK.stop()
    _CLOCK = RefClock(dut, hz, duty)
    _CLOCK.start()
    return _CLOCK


class Sampler:
    """What the controller and a pad probe see, one entry per rising edge.

    Entry n holds the outputs read after the falling edge that precedes
    rising edge `edges[n]`, which is the edge a controller samples them on.
    """

    def __init__(self, dut, clock):
        self.dut = dut
        self.clock = clock
        self.rx = RxPacketMonitor()
        self.active, self.error, self.valid = [], [], []
        self.ready, self.en, self.wire = [], [], []
        self.edges = []
        self.err_seen = False

    async def edge(self):
        await FallingEdge(self.dut.clk_48m)
        d = self.dut
        active, valid = int(d.RxActive.value), int(d.RxValid.value)
        self.active.append(active)
        self.valid.append(valid)
        error = int(d.RxError.value)
        self.error.append(error)
        self.err_seen = self.err_seen or bool(error)
        self.ready.append(int(d.TxReady.value))
        en = int(d.tx_en.value)
        self.en.append(en)
        self.wire.append((int(d.tx_dp.value), int(d.tx_dm.value)) if en else J)
        self.rx.sample(active, d.DataIn.value if valid else None)
        self.edges.append(self.clock.rising(self.clock.index + 1))
        return len(self.active) - 1

    def result(self, payload):
        ok, reason, first = score(payload, self.rx, self.err_seen)
        return {
            "pass": ok,
            "reason": reason,
            "first_mismatch_index": first,
            "received_bytes": sum(len(p) for p in self.rx.packets),
            "rx_active_intervals": len(self.rx.packets),
            "rx_error_seen": self.err_seen,
            "tx_ready_during_rx_active": sum(1 for a, r in zip(self.active, self.ready) if a and r),
        }

    def packets(self, first=0):
        """Driven samples of every TX packet from entry `first`, one list
        per run of `tx_en`."""
        packets, run = [], []
        for en, cell in zip(self.en[first:], self.wire[first:]):
            if en:
                run.append(cell)
            elif run:
                packets.append(run)
                run = []
        assert not run, "tx_en still high when sampling stopped"
        return packets


def decode_packet(samples):
    """Decode one driven TX packet (four clocks per cell) to its bytes, or
    None when its body is not a valid stuffed NRZI stream."""
    assert len(samples) % 4 == 0, f"tx_en high for {len(samples)} clocks"
    cells = []
    for i in range(0, len(samples), 4):
        quad = samples[i : i + 4]
        assert len(set(quad)) == 1, f"wire changed inside a bit cell: {quad}"
        cells.append(quad[0])
    assert cells[:8] == SYNC_CELLS, f"SYNC is {cells[:8]}"
    assert cells[-3:] == [SE0, SE0, J], f"EOP is {cells[-3:]}"
    body = cells[8:-3]
    if not all(c in (J, K) for c in body):
        return None
    data, errors = bit_destuff(nrzi_decode([1 if c == J else 0 for c in cells[:-3]]))
    if errors or len(data) % 8:
        return None
    data = data[8:]
    return [sum(b << i for i, b in enumerate(data[j : j + 8])) for j in range(0, len(data), 8)]


def check_wire_limits(transitions, host_period_ps):
    """Worst Table 7-9 receiver jitter of one host trace: the error of each
    interval between adjacent transitions (consecutive) and between
    alternate transitions (paired), against the ideal `n * B` for the `n`
    cells the interval spans and the host's actual bit period `B`. The
    source rate error is in `B`, so it is counted once."""
    worst_c = worst_p = Fraction(0)
    for k in range(1, len(transitions)):
        t, i = transitions[k][0], transitions[k][2]
        worst_c = max(worst_c, abs((t - transitions[k - 1][0]) - (i - transitions[k - 1][2]) * host_period_ps))
        if k >= 2:
            worst_p = max(worst_p, abs((t - transitions[k - 2][0]) - (i - transitions[k - 2][2]) * host_period_ps))
    return worst_c, worst_p


def jittered_schedule(states, host_period_ps, t0, pattern, skip=0):
    """Absolute-deadline transitions [(time_ps, state, cell)] with jitter.

    Cell k starts at `t0 + round(k * host_period_ps)`; the j-th level
    change on the wire is displaced by `pattern[j % len(pattern)]`, except
    that the first `skip` changes are left in place.
    """
    out = []
    prev = J  # the line already rests at idle J
    for k, st in enumerate(states):
        if st != prev:
            d = 0 if len(out) < skip else pattern[(len(out) - skip) % len(pattern)]
            out.append((t0 + round(k * host_period_ps) + d, st, k))
            prev = st
    return out


async def _host(dut, transitions):
    """Independent host: drives the receiver inputs at absolute times."""
    for t, cell, _cell in transitions:
        now = now_ps()
        if t > now:
            await Timer(t - now, unit="ps")
        set_line(dut, cell)


def frame_times(clock, anchor_ps, host_period_ps, phase_eighths):
    """Start of the host's idle lead, and of its first SYNC transition.

    The first SYNC transition is placed `phase_eighths` eighths of one DUT
    clock period after a DUT rising edge, leaving room for the idle lead.
    """
    period_ps = clock.period
    idle_ps = IDLE_BITS * host_period_ps
    sop_ref_ps = anchor_ps + (int(idle_ps // period_ps) + 2) * round(period_ps)
    phase_ps = round(Fraction(phase_eighths, 8) * period_ps)
    return sop_ref_ps + phase_ps - round(idle_ps), sop_ref_ps + phase_ps


async def run_rx_case(dut, clock, payload, host_bps, phase_eighths, jitter, skip=0):
    """One independently timed host frame at one DUT clock; scores it."""
    s = Sampler(dut, clock)
    await reset(dut)
    await RisingEdge(dut.clk_48m)
    anchor_ps = now_ps()
    states, stuffed_len = host_states(payload)
    host_period_ps = Fraction(PS_PER_SECOND, host_bps)
    t0, sop_ps = frame_times(clock, anchor_ps, host_period_ps, phase_eighths)
    pattern = JITTER_PS[jitter] if isinstance(jitter, str) else jitter
    trans = jittered_schedule(states, host_period_ps, t0, pattern, skip)
    frame_end = trans[-1][0] + round(host_period_ps)
    host = cocotb.start_soon(_host(dut, trans))
    cycles = int((frame_end - anchor_ps) // clock.period) + DRAIN_CLOCKS
    for _ in range(cycles):
        await s.edge()
    host.kill()
    worst_c, worst_p = check_wire_limits(trans, host_period_ps)
    k = (sop_ps - clock.origin) // clock.period
    return {
        **s.result(payload),
        "stuffed_wire_bits": stuffed_len,
        "device_hz": clock.hz,
        "device_ppm": ppm_off(clock.hz),
        "host_bps": host_bps,
        "jitter": jitter if isinstance(jitter, str) else "excessive",
        "phase_eighths": phase_eighths,
        "sop_phase_ps": sop_ps - clock.rising(int(k)),
        "consecutive_jitter_ps": float(worst_c),
        "paired_jitter_ps": float(worst_p),
        "eop_to_j_ps": trans[-1][0],
    }


def _write_json(name, obj):
    path = os.environ.get("USB_LIMITS_OUT")
    if not path:
        return
    data = {}
    if os.path.isfile(path):
        with open(path) as f:
            data = json.load(f)
    data[name] = obj
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=1, sort_keys=True, default=str)


# ---------------------------------------------------------------- packets


def lsb(value, n):
    return [(value >> i) & 1 for i in range(n)]


def crc16(bits):
    crc = 0xFFFF
    for b in bits:
        crc ^= b
        crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def crc5(bits):
    crc = 0x1F
    for b in bits:
        crc ^= b
        crc = (crc >> 1) ^ 0x14 if crc & 1 else crc >> 1
    return crc ^ 0x1F


def pid(check_bits):
    """PID byte from its four check bits, LSB first, then their complement."""
    low = sum(b << i for i, b in enumerate(check_bits))
    return low | ((~low & 0xF) << 4)


def bytes_of(bits):
    return [sum(b << i for i, b in enumerate(bits[j : j + 8])) for j in range(0, len(bits), 8)]


OUT_TOKEN = [pid([1, 0, 0, 0])] + bytes_of(lsb(0x0A | (0x2 << 11), 11) + lsb(crc5(lsb(0x0A | (0x2 << 11), 11)), 5))
OUT_DATA = [pid([1, 1, 0, 0]), 0x12, 0x34, 0x56, 0x78] + bytes_of(lsb(crc16([b for x in (0x12, 0x34, 0x56, 0x78) for b in lsb(x, 8)]), 16))
ACK = [pid([0, 1, 0, 0])]
NEXT_PACKET = [pid([1, 1, 0, 0]), 0xC3, 0x12, 0xFC]


def reply_cells(byte):
    """Wire cells of a one-byte packet after SYNC: stuffed NRZI from the
    last SYNC level (K), then EOP."""
    bits, _ = bit_stuff(lsb(byte, 8))
    return [J if b else K for b in nrzi_encode(bits, initial=0)] + [SE0, SE0, J]


# ---------------------------------------------------------------- harness


@cocotb.test()
async def test_stimulus_model(dut):
    """Harness checks that need no DUT: every jitter pattern sits on or
    inside the Table 7-9 limits it claims, counted against the host's
    actual bit period at all three rates; the negative control is well
    past them; the reply decoder reads the bench's own packets back; and
    the PID bytes are the USB values (OUT E1, DATA0 C3, ACK D2)."""
    nominal = Fraction(PS_PER_SECOND, 12_000_000)
    for jitter, pattern in JITTER_PS.items():
        for host_bps in HOST_BPS.values():
            period = Fraction(PS_PER_SECOND, host_bps)
            states, _ = host_states(make_payload("zeros", 64))
            worst_c, worst_p = check_wire_limits(jittered_schedule(states, period, 1_000_000, pattern), period)
            # 1 ps of slack: each cell start is rounded to the simulator's
            # picosecond before the displacement is added.
            assert worst_c <= CONSECUTIVE_LIMIT_PS + 1, (jitter, host_bps, worst_c)
            assert worst_p <= PAIRED_LIMIT_PS + 1, (jitter, host_bps, worst_p)
            if jitter != "none":
                assert worst_c >= CONSECUTIVE_LIMIT_PS - 1 or worst_p >= PAIRED_LIMIT_PS - 1, jitter
    states, _ = host_states(make_payload("zeros", 8))
    worst_c, _ = check_wire_limits(jittered_schedule(states, nominal, 1_000_000, EXCESSIVE_JITTER_PS), nominal)
    assert worst_c >= 40_000, worst_c
    assert OUT_TOKEN[0] == 0xE1 and OUT_DATA[0] == 0xC3 and ACK == [0xD2] and NEXT_PACKET[0] == 0xC3
    for packet in (OUT_TOKEN, OUT_DATA, ACK, NEXT_PACKET):
        bits, _ = bit_stuff(lsb(0x80, 8) + [b for x in packet for b in lsb(x, 8)])
        cells = [J if b else K for b in nrzi_encode(bits)] + [SE0, SE0, J]
        assert cells[:8] == SYNC_CELLS
        assert decode_packet([c for c in cells for _ in range(4)]) == packet, packet
    # A correct field leaves USB's documented check residue in each LFSR.
    field = lsb(0x0A | (0x2 << 11), 11)
    c5 = 0x1F
    for b in field + lsb(crc5(field), 5):
        c5 ^= b
        c5 = (c5 >> 1) ^ 0x14 if c5 & 1 else c5 >> 1
    assert c5 == CRC5_RESIDUE, hex(c5)
    data = [b for x in (0x12, 0x34, 0x56, 0x78) for b in lsb(x, 8)]
    c16 = 0xFFFF
    for b in data + lsb(crc16(data), 16):
        c16 ^= b
        c16 = (c16 >> 1) ^ 0xA001 if c16 & 1 else c16 >> 1
    assert c16 == CRC16_RESIDUE, hex(c16)


@cocotb.test()
async def test_turnaround_scoreboard_rejects_early_and_late(dut):
    """FS-FRAME, "Response turnaround" negative controls. With a timely
    controller offer and a correctly framed reply, the pad scoreboard
    rejects a SOP before two response bit times and a SOP eight response
    bit times after the incoming EOP, and accepts both legal extremes."""
    bit = Fraction(83_334)  # a whole-picosecond bit period, so the limits land exactly
    t_eop = 5_000_000
    cases = [
        (Fraction(3, 2), "reply_before_two_bit_times"),
        (Fraction(199, 100), "reply_before_two_bit_times"),
        (RESPONSE_BITS_MIN, "ok"),
        (RESPONSE_BITS_MAX, "ok"),
        (Fraction(8), "reply_after_six_and_a_half_bit_times"),
    ]
    for sop_bits, expected in cases:
        cells = SYNC_CELLS + reply_cells(ACK[0])
        starts = [t_eop + (sop_bits * bit).__floor__() + round(i * bit) for i in range(len(cells))]
        trace = list(zip(starts, cells))
        ok, reason, _ = score_turnaround(t_eop, trace[0][0], bit, decode_packet([c for c in cells for _ in range(4)]), ACK)
        assert (ok, reason) == (expected == "ok", expected), (float(sop_bits), reason)
    ok, reason, _ = score_turnaround(t_eop, t_eop + 3 * bit, bit, [0x5A], ACK)
    assert not ok and reason == "reply_not_correctly_framed"


def score_turnaround(t_eop_ps, t_sop_ps, bit_ps, reply_bytes, expected):
    """Pad-level scoreboard of "Response turnaround" (IF-BYTE, FS-FRAME).

    `t_eop_ps` is the incoming EOP's SE0->J and `t_sop_ps` the reply's SOP
    J->K, both at the digital boundary; `bit_ps` is the response's actual
    bit period. The reply must be correctly framed, and its SOP must lie at
    least two and at most 6.5 response bit times after the EOP. A timely
    controller offer excuses neither violation.
    """
    gap = Fraction(t_sop_ps - t_eop_ps, bit_ps)
    if reply_bytes != expected:
        return False, "reply_not_correctly_framed", gap
    if gap < RESPONSE_BITS_MIN:
        return False, "reply_before_two_bit_times", gap
    if gap > RESPONSE_BITS_MAX:
        return False, "reply_after_six_and_a_half_bit_times", gap
    return True, "ok", gap


@cocotb.test()
async def test_if_clk_reference_periods(dut):
    """IF-CLK. "A single 48 MHz reference (+/-2500 ppm mean frequency
    error) ... each rising-edge period within Tref +/- 0.25 ns ... high
    time is 45-55% of each period." Record the periods the simulator ran
    at 47.88, 48.00 and 48.12 MHz with both duty extremes, and require
    them inside those bounds."""
    record = {}
    for label, hz in DEVICE_HZ.items():
        for duty_label, duty in DUTIES:
            await use_clock(dut, hz, duty)
            await RisingEdge(dut.clk_48m)
            periods, highs = [], []
            previous = None
            for _ in range(200):
                t = now_ps()
                if previous is not None:
                    periods.append(t - previous)
                previous = t
                await FallingEdge(dut.clk_48m)
                highs.append(now_ps() - t)
                await RisingEdge(dut.clk_48m)
            mean_hz = Fraction(PS_PER_SECOND * len(periods), 1) / sum(periods)
            ppm = float((mean_hz / 48_000_000 - 1) * 10**6)
            period = Fraction(PS_PER_SECOND, hz)
            entry = {
                "mean_hz": float(mean_hz),
                "mean_ppm": ppm,
                "period_min_ps": min(periods),
                "period_max_ps": max(periods),
                "high_min_ps": min(highs),
                "high_max_ps": max(highs),
            }
            record[f"{label} MHz high {duty_label}"] = entry
            dut._log.info(
                f"clk_48m {label} MHz high {duty_label}: mean {float(mean_hz) / 1e6:.6f} MHz "
                f"({ppm:+.1f} ppm), periods {min(periods)}-{max(periods)} ps, "
                f"high {min(highs)}-{max(highs)} ps"
            )
            # The requested rates sit inside +/-2500 ppm (47.88 MHz is the
            # bound itself); the measured mean is within 10 ppm of it.
            assert abs(ppm_off(hz)) <= 2500, entry
            assert abs(mean_hz - hz) * 10**6 <= hz * 10, entry
            assert all(abs(Fraction(p) - period) <= 1 for p in periods), entry
            assert all(abs(Fraction(h) - period * duty) <= 1 for h in highs), entry
    _write_json("reference_periods", record)


def _report_matrix(dut, results):
    cells = {}
    for r in results:
        key = (r["device"], r["host_rate"], r["jitter"], r["duty"])
        passed, total = cells.get(key, (0, 0))
        cells[key] = (passed + bool(r["pass"]), total + 1)
    lines, bad = [], []
    for key, (passed, total) in sorted(cells.items()):
        known = KNOWN_FAILING_CELLS.get(key)
        status = ("STALE" if known else "PASS") if passed == total else ("XFAIL" if known else "FAIL")
        if status in ("FAIL", "STALE"):
            bad.append((key, passed, total))
        reasons = sorted({r["reason"] for r in results if not r["pass"] and (r["device"], r["host_rate"], r["jitter"], r["duty"]) == key})
        lines.append(
            f"{key[0]:>5} MHz x {key[1]} Mb/s  jitter {key[2]:<8} high {key[3]:>3}: "
            f"{passed:3d}/{total:<3d} {status} {', '.join(reasons)}"
        )
    summary = "\n".join(["FS-CDR / IF-CLK clock, rate, jitter and duty matrix (cells: passed/total)"] + lines)
    dut._log.info(summary)
    print(summary)
    _write_json("clock_jitter_duty_matrix", {"cells": [list(k) + list(v) for k, v in sorted(cells.items())], "results": results})
    assert not bad, f"matrix cells not as KNOWN_FAILING_CELLS records them: {bad}"


@cocotb.test()
async def test_fs_cdr_clock_jitter_duty_matrix(dut):
    """FS-CDR with IF-CLK. "Recover valid packets at the wire jitter limits
    across the IF-CLK range, including opposite source and receiver
    frequency extremes", under IF-CLK's 45-55% high time: every combination
    of DUT clock, host rate, jitter pattern and duty cycle, swept over
    start phase and payload pattern, scored on transferred bytes, the RX
    handshake and packet status. Reports a pass count per cell; a failing
    cell stays in the table."""
    full = os.environ.get("USB_LIMITS_GRID") == "full"
    phases = PHASES_FULL if full else PHASES_REDUCED
    patterns = PATTERNS_FULL if full else PATTERNS_REDUCED
    results = []
    for dev_label, hz in DEVICE_HZ.items():
        for duty_label, duty in DUTIES:
            clock = await use_clock(dut, hz, duty)
            for host_label, host_bps in HOST_BPS.items():
                for jitter in JITTER_PS:
                    for phase in phases:
                        for pattern in patterns:
                            res = await run_rx_case(dut, clock, make_payload(pattern, 8), host_bps, phase, jitter)
                            res.update(device=dev_label, duty=duty_label, host_rate=host_label, pattern=pattern)
                            results.append(res)
    _report_matrix(dut, results)


@cocotb.test()
async def test_fs_cdr_jitter_beyond_limit_fails(dut):
    """FS-CDR negative control. Wire jitter well past the Table 7-9 receiver
    limits must not be received cleanly at the nominal clock. Consecutive
    intervals of `B +/- 40 ns` fail the scoreboard on an alternating stream
    (SYNC is no longer recognized) and, with SYNC left clean, on a long-run
    stream (the packet is received wrong or aborted), where the same frames
    at the +/-18.5 ns limit pass."""
    clock = await use_clock(dut, 48_000_000)
    beyond = {}
    for name, pattern_name, skip in (("sync", "zeros", 0), ("body", "ones", 8)):
        payload = make_payload(pattern_name, 8)
        inside = await run_rx_case(dut, clock, payload, 12_000_000, 2, "consec+", skip)
        assert inside["pass"], inside
        beyond[name] = await run_rx_case(dut, clock, payload, 12_000_000, 2, EXCESSIVE_JITTER_PS, skip)
        dut._log.info(
            f"jitter control ({name}): at the +/-18.5 ns limit {inside['reason']}; at "
            f"+/-{beyond[name]['consecutive_jitter_ps'] / 1000:.0f} ns {beyond[name]['reason']} "
            f"({beyond[name]['received_bytes']} of 8 bytes, RxError {beyond[name]['rx_error_seen']})"
        )
    _write_json("jitter_control", beyond)
    assert all(not res["pass"] for res in beyond.values()), beyond


# ------------------------------------------------- response turnaround


async def run_turnaround(dut, clock, host_bps, phase_eighths, offer_edges, jitter="none"):
    """One host DATA0 packet that requires an ACK, and the DUT's reply.

    The controller samples on rising edges. `done` is the first edge that
    observes `RxActive` low after the packet. It presents the ACK so that
    edge `done + offer_edges` is the first to sample the offer, holds it
    until accepted, then drops `TxValid`. Returns the three latency
    components of "Response turnaround" in picoseconds, and the reply
    decoded from the driven wire.
    """
    s = Sampler(dut, clock)
    await reset(dut)
    await RisingEdge(dut.clk_48m)
    anchor_ps = now_ps()
    states, _ = host_states(OUT_DATA)
    host_period_ps = Fraction(PS_PER_SECOND, host_bps)
    t0, _ = frame_times(clock, anchor_ps, host_period_ps, phase_eighths)
    trans = jittered_schedule(states, host_period_ps, t0, JITTER_PS[jitter])
    host = cocotb.start_soon(_host(dut, trans))
    dut.TxValid.value = 0
    dut.DataOut.value = 0
    seen_active = done = offered = accepted = None
    for _ in range(4000):
        n = await s.edge()
        if seen_active is None and s.active[n]:
            seen_active = n
        if seen_active is not None and done is None and not s.active[n]:
            done = n
        if accepted is not None and n == accepted + 1:
            # The accepting edge has passed; the one-byte reply is complete.
            dut.TxValid.value = 0
        if done is not None and offered is None and n == done + offer_edges:
            # The offer is on the interface for edge `done + offer_edges`.
            dut.TxValid.value = 1
            dut.DataOut.value = ACK[0]
            offered = n
        if offered is not None and accepted is None and n >= offered and s.ready[n]:
            accepted = n
        if accepted is not None and any(s.en[accepted:]) and not s.en[-1] and n > accepted + 4:
            break
    else:
        raise AssertionError("the reply did not complete")
    host.kill()
    packets = s.packets()
    assert len(packets) == 1, f"{len(packets)} packets on the wire"
    reply = decode_packet(packets[0])
    bit_ps = 4 * clock.period
    t_eop, t_done, t_offer = trans[-1][0], s.edges[done], s.edges[offered]
    t_sop = s.edges[s.en.index(1)]
    verdict, reason, gap = score_turnaround(t_eop, t_sop, bit_ps, reply, ACK)
    return {
        "device_hz": clock.hz,
        "device_period_ps": clock.period,
        "host_bps": host_bps,
        "phase_eighths": phase_eighths,
        "offer_edges": offer_edges,
        "t_eop_ps": t_eop,
        "t_done_ps": t_done,
        "t_offer_ps": t_offer,
        "t_sop_ps": t_sop,
        "completion_ps": t_done - t_eop,
        "offer_to_sop_ps": t_sop - t_offer,
        "pad_gap_ps": t_sop - t_eop,
        "pad_gap_ns": float(Fraction(t_sop - t_eop, 1000)),
        "completion_tmax": Fraction(t_done - t_eop, TMAX_PS),
        "offer_to_sop_tmax": Fraction(t_sop - t_offer, TMAX_PS),
        "pad_to_pad_tmax": Fraction(t_sop - t_eop, TMAX_PS),
        "pad_gap_bits": gap,
        "scoreboard": (verdict, reason),
        "reply": reply,
        "rx": s.result(OUT_DATA),
    }


def check_turnaround(res):
    assert res["rx"]["pass"] and res["rx"]["reason"] == "ok", res["rx"]
    assert res["rx"]["tx_ready_during_rx_active"] == 0, "TxReady high during RxActive"
    assert res["scoreboard"] == (True, "ok"), (res["scoreboard"], float(res["pad_gap_bits"]))
    assert 0 <= res["completion_ps"] <= COMPLETION_TMAX * TMAX_PS, res
    assert res["offer_to_sop_ps"] <= OFFER_TO_SOP_TMAX * TMAX_PS, res
    assert res["pad_gap_ps"] <= PAD_TO_PAD_TMAX * TMAX_PS, res


@cocotb.test()
async def test_fs_frame_if_byte_response_turnaround(dut):
    """IF-BYTE and FS-FRAME, "Response turnaround". From the incoming EOP
    SE0->J to the outgoing SOP J->K: the PHY reports completion within
    6 Tmax, and after the first edge that samples the controller's offer
    produces the SOP within 10 Tmax, with a pad gap of at least 2 and at
    most 6.5 response bit times and a correctly framed reply. Measured in
    nanoseconds at the slowest and the fastest device clock, with the
    earliest offer (the edge after completion) and the latest one the
    controller deadline allows (the eighth edge after it), at the three
    host rates and four EOP phases. Driver and receiver delays are not in
    this simulation."""
    results = []
    for dev_label in ("47.88", "48.12"):
        clock = await use_clock(dut, DEVICE_HZ[dev_label])
        for host_label, host_bps in HOST_BPS.items():
            for offer_edges in (1, CONTROLLER_OFFER_EDGES):
                for phase in PHASES_REDUCED:
                    res = await run_turnaround(dut, clock, host_bps, phase, offer_edges)
                    res.update(device=dev_label, host_rate=host_label)
                    check_turnaround(res)
                    results.append(res)
    table = {}
    for r in results:
        key = (r["device"], "earliest" if r["offer_edges"] == 1 else "latest")
        lo, hi = table.get(key, (r["pad_gap_ns"], r["pad_gap_ns"]))
        table[key] = (min(lo, r["pad_gap_ns"]), max(hi, r["pad_gap_ns"]))
    lines = [
        "Response turnaround at the digital boundary, EOP SE0->J to SOP J->K (ns):",
        *[
            f"  {k[0]} MHz, {k[1]:>8} offer: {v[0]:.1f} to {v[1]:.1f} ns "
            f"(2 response bit times = {float(Fraction(8 * PS_PER_SECOND, DEVICE_HZ[k[0]]) / 1000):.1f} ns)"
            for k, v in sorted(table.items())
        ],
    ]
    worst = {
        "completion_tmax": float(max(r["completion_tmax"] for r in results)),
        "offer_to_sop_tmax": float(max(r["offer_to_sop_tmax"] for r in results)),
        "pad_to_pad_tmax": float(max(r["pad_to_pad_tmax"] for r in results)),
        "min_gap_bits": float(min(r["pad_gap_bits"] for r in results)),
        "max_gap_bits": float(max(r["pad_gap_bits"] for r in results)),
    }
    dut._log.info("\n".join(lines) + f"\nworst allocations: {worst}")
    print("\n".join(lines) + f"\nworst allocations: {worst}")
    _write_json("turnaround", {"results": results, "pad_gap_ns_range": [list(k) + list(v) for k, v in sorted(table.items())], "worst": worst})


@cocotb.test()
async def test_if_byte_no_tx_ready_during_reception(dut):
    """IF-BYTE. The first TX byte requires synchronized idle J, and no
    packet may start while the PHY is receiving one: `TxReady` stays low
    on every controller edge with `RxActive` high."""
    clock = await use_clock(dut, 48_000_000)
    res = await run_rx_case(dut, clock, make_payload("mixed", 64), 12_000_000, 2, "none")
    assert res["pass"], res
    assert res["tx_ready_during_rx_active"] == 0, res


# ------------------------------------------------ minimum packet gap


async def run_back_to_back(dut, clock, packets):
    """Send `packets` back to back in loopback: each clock's wire is
    mirrored onto the receiver inputs, and `TxValid` is reasserted on the
    first clock that reads the bus released and `TxReady` high. Returns
    each pair's EOP SE0->J to next SOP gap in bit times and the idle
    clocks between the packets."""
    s = Sampler(dut, clock)
    await reset(dut)
    dut.TxValid.value = 0
    set_line(dut, J)
    pkt, byte_idx, ended = 0, 0, False
    for _ in range(6000):
        if pkt < len(packets) and not ended:
            dut.TxValid.value = 1
            dut.DataOut.value = packets[pkt][byte_idx]
        else:
            dut.TxValid.value = 0
            dut.DataOut.value = 0
        n = await s.edge()
        if s.ready[n] and int(dut.TxValid.value):
            byte_idx += 1
            if byte_idx == len(packets[pkt]):
                ended = True
        elif ended and not s.en[n] and s.ready[n]:
            pkt, byte_idx, ended = pkt + 1, 0, False
        set_line(dut, s.wire[n])
        if pkt == len(packets) and not ended and not any(s.en[n - 3 :]):
            break
    assert pkt == len(packets), "the last packet did not release the bus"
    for _ in range(12):
        n = await s.edge()
        set_line(dut, s.wire[n])
    on_wire = s.packets()
    assert [decode_packet(p) for p in on_wire] == packets, "loopback wire differs from the packets"
    assert s.rx.packets == packets, f"loopback received {s.rx.packets}"
    assert not s.err_seen, "RxError on loopback"
    sop = [s.edges[i] for i in range(1, len(s.en)) if s.en[i] and not s.en[i - 1]]
    eop = [s.edges[i] for i in range(1, len(s.en)) if s.en[i] and s.wire[i] == J and s.wire[i - 1] == SE0]
    idle, run, seen = [], 0, False
    for en in s.en:
        if en:
            if seen and run:
                idle.append(run)
            seen, run = True, 0
        elif seen:
            run += 1
    gaps = [Fraction(b - a, 4 * clock.period) for a, b in zip(eop, sop[1:])]
    assert len(gaps) == len(packets) - 1 == len(idle), (gaps, idle)
    return gaps, idle


@cocotb.test()
async def test_fs_frame_minimum_gap_between_packets(dut):
    """FS-FRAME. The minimum gap between packets the PHY itself sends back
    to back. The specification gives no number for a device's own
    back-to-back transmissions. Proposal under review: the one rule the PHY
    already keeps for a response, that the next SOP is at least two of its
    own bit times after the most recent EOP SE0->J it observed, its own
    included. The test records the gap in bit times and idle clocks at
    47.88, 48.00 and 48.12 MHz and requires it to meet the proposal."""
    record = {}
    for label, hz in DEVICE_HZ.items():
        clock = await use_clock(dut, hz)
        gaps, idle = await run_back_to_back(dut, clock, [OUT_TOKEN, OUT_DATA, ACK, NEXT_PACKET])
        assert all(g >= RESPONSE_BITS_MIN for g in gaps), [float(g) for g in gaps]
        record[label] = {"gaps_bit_times": [float(g) for g in gaps], "idle_clocks": idle}
        dut._log.info(
            f"minimum gap {label} MHz: EOP SE0->J to next SOP "
            f"{[f'{float(g):.2f}' for g in gaps]} bit times, {idle} idle clocks"
        )
    _write_json("minimum_gap", record)


# ------------------------------------------------ bus reset in TX


def offer(dut, byte):
    dut.TxValid.value = 1
    dut.DataOut.value = byte


@cocotb.test()
@cocotb.parametrize(controller=["drops_txvalid", "holds_txvalid"])
async def test_bus_reset_aborts_transmit_and_next_packet_is_correct(dut, controller):
    """BUS-RESET. "Detect continuous SE0 longer than 2.5 us ... Flush
    packet and codec state, release the driver and signal the controller."
    A host reset arrives while a packet is being transmitted: from the
    edge that reports `bus_reset` the driver stays released on every clock,
    no byte is accepted and `rpu_en` stays asserted (IF-CTRL). The packet
    after the reset is complete and bit-exact. A controller that holds
    `TxValid` through the reset has its held byte start that packet; one
    that drops it sends a fresh one. The release latency after `bus_reset`
    is recorded; BUS-RESET names none, so the test holds the design to
    PROPOSED_RELEASE_CLOCKS, a value offered for review in the pull request."""
    clock = await use_clock(dut, 48_000_000)
    s = Sampler(dut, clock)
    await reset(dut)
    accepted, data = 0, 0xC3
    first_en = None
    # Transmit until 48 bytes are on their way and the driver is active.
    while accepted < 48 or first_en is None:
        offer(dut, data)
        n = await s.edge()
        if s.en[n] and first_en is None:
            first_en = n
        if s.ready[n]:
            accepted += 1
            data = (data * 7 + 0x3C) & 0xFF
    # Mid-packet: the host asserts reset while the device is still driving.
    set_line(dut, SE0)
    if controller == "holds_txvalid":
        dut.DataOut.value = ACK[0]
    reset_edge = None
    while reset_edge is None:
        if controller == "drops_txvalid":
            offer(dut, data)
        n = await s.edge()
        if int(dut.bus_reset.value):
            reset_edge = n
    accepted_before = sum(1 for i in range(first_en, reset_edge) if s.ready[i])
    assert s.en[reset_edge - 1], "the packet had already ended when bus_reset was reported"
    if controller == "drops_txvalid":
        dut.TxValid.value = 0
    violations = []
    for _ in range(RESET_HOLD_CLOCKS):
        n = await s.edge()
        if s.en[n] or s.ready[n] or not int(dut.rpu_en.value):
            violations.append(n)
    assert not violations, f"driver active, byte accepted or attach dropped during reset at {violations[:4]}"
    # Clocks from the edge that reports bus_reset to the first with tx_en low.
    release = next(i for i in range(reset_edge, len(s.en)) if not s.en[i]) - reset_edge
    assert release <= PROPOSED_RELEASE_CLOCKS, f"tx_en released {release} clocks after bus_reset"
    set_line(dut, J)
    while True:
        n = await s.edge()
        if not int(dut.bus_reset.value):
            break
        assert not s.en[n] and not s.ready[n], "byte accepted or driver active while bus_reset is high"
    # The next packet after the reset.
    nxt = ACK if controller == "holds_txvalid" else NEXT_PACKET
    byte_idx = 0
    txvalid = controller == "holds_txvalid"
    for _ in range(600):
        n = await s.edge()
        if byte_idx == len(nxt):
            # The last accepting edge has passed.
            dut.TxValid.value = 0
            txvalid = False
        elif controller == "drops_txvalid":
            offer(dut, nxt[byte_idx])  # on the interface for the coming edge
            txvalid = True
        if s.ready[n] and txvalid:
            byte_idx += 1
        if byte_idx == len(nxt) and n > reset_edge + RESET_HOLD_CLOCKS and any(s.en[reset_edge + RESET_HOLD_CLOCKS :]) and not any(s.en[n - 7 :]):
            break
    else:
        raise AssertionError("the packet after the reset did not complete")
    after = s.packets(reset_edge)
    assert len(after) == 1, f"{len(after)} wire packets after the reset"
    assert decode_packet(after[0]) == nxt, decode_packet(after[0])
    dut._log.info(
        f"bus reset during TX ({controller}): tx_en released on the edge reporting bus_reset "
        f"({release} clocks after it); {accepted_before} bytes of the aborted packet had been accepted; "
        f"the next packet is {nxt}"
    )
    _write_json(f"bus_reset_{controller}", {"release_clocks": release, "accepted_before_reset": accepted_before, "next_packet": nxt})

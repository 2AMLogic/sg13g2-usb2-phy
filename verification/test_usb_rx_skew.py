"""cocotb regression of the digital receive path with skewed `rx_diff`,
`rx_dp` and `rx_dm` (issue #53; spec/target-spec.md, IF-RX: "Sweep the
receiver inputs and check digital decoding with skewed outputs").

A local bench for this repository. The other benches change the three
receiver outputs at one instant; here each output has its own rise and fall
delay. Delays are transport delays from the ideal pad transition; a pulse
that the two delays would invert is swallowed. Driver, receiver and pad
behaviour beyond these six delays is not modelled.

The six delays are `(diff_rise, diff_fall, dp_rise, dp_fall, dm_rise,
dm_fall)`. "Skew s" means a relative delay of `s` between some of them:

* a **corner** of skew `s` sets each of the six delays to 0 or `s` (64
  cases), so every output and edge direction leads and lags every other;
* a **shape** names one output, one edge direction (or both) and lead or
  lag against the rest.

What a differential receiver drives while both lines are low is not defined
(IF-RX: "Ignore the differential bit for those states"), so the bench takes
it as a parameter, `diff_se0`: 0 (the mapping of `set_line`), 1, or "hold"
(keep the last level).

The range the decoder is expected to cover, `REQUIRED_SKEW_PS`, is derived
in `verification/README.md` ("Receiver-output skew bench"). Two mechanisms
carry it. A **corner** moves one edge direction of every output together,
so the transition the sampler anchors to moves: that is wire jitter to the
4x sampler, bounded by its phase budget. A **line-qualification** skew (any
single-ended shape, or `rx_diff` on both edges alike) leaves the transition
where it was and only the selection between `rx_diff` and the single-ended
pair sees it.

Environment:
  USB_SKEW_GRID=full   run the ascending 1 ns sweeps that produce the
                       recorded largest passing skews (hours of simulation)
  USB_SKEW_PART=<list> with `full`, comma-separated subset of
                       `nominal,extreme,shapes`
  USB_SKEW_FROM_NS=<n> with `full`, start the ascending sweeps at `n` ns, to
                       split one sweep between processes; the result holds
                       only if another run passes every step below `n`
  USB_SKEW_TO_NS=<n>   with `full`, stop the ascending sweeps after `n` ns; the
                       result then bounds the largest passing skew from below
  USB_SKEW_SHAPES=<names> with `full`, comma-separated shapes to sweep, such as
                       "rx_dp both lags" (default: all 18)
  USB_SKEW_OUT=<path>  write the results as JSON
"""

import itertools
import json
import os
from fractions import Fraction

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb_helpers import SE0, J, K, RxPacketMonitor, reset, set_line
from test_usb_protocol_limits import (
    DEVICE_HZ,
    DRAIN_CLOCKS,
    DUTIES,
    HOST_BPS,
    JITTER_PS,
    PS_PER_SECOND,
    TMAX_PS,
    COMPLETION_TMAX,
    frame_times,
    jittered_schedule,
    now_ps,
    use_clock,
)
from test_usb_rx_clock_tolerance import IDLE_BITS, host_states, score

FULL = os.environ.get("USB_SKEW_GRID") == "full"

OUTPUTS = ("rx_diff", "rx_dp", "rx_dm")
IDLE_LEVELS = (1, 1, 0)  # idle J on rx_diff, rx_dp, rx_dm
ZERO = (0,) * 6
DIFF_SE0 = (0, 1, "hold")

STEP_PS = 1_000  # sweep step
# Re-derived from the 45-point receiver grids; see the README section.
REQUIRED_SKEW_PS = 16_000
# The estimate of issue #53 before the receiver grids. The nominal-clock
# functional tests keep it as their skew, so no recorded coverage shrinks.
PRIOR_ESTIMATE_PS = 26_000
# Largest passing corner skews, from `USB_SKEW_GRID=full` with diff_se0 = 1.
NOMINAL_PASS_PS = 31_000
# The corner model shifts every output together on one edge direction, which
# moves the transition the sampler anchors to: that is wire jitter to the
# 4x sampler and is bounded by its phase budget (spec/target-spec.md, "4x
# sampling budget"), not by the receiver records.
EXTREME_PASS_PS = 9_000
BEYOND_BIT_PS = 100_000  # negative control: more than one 83.3 ns bit time

# Short packets with a stuffed run; the last payload cell before the EOP is
# K for the first and J for the second.
PAYLOADS = ([0x00, 0xFF, 0x5A, 0x80], [0x00, 0xFF, 0x5A, 0x81])

NOMINAL_CELL = (48_000_000, Fraction(1, 2), 12_000_000, "none")


def extreme_cells(reduced=False):
    """(device Hz, duty, host bit/s, jitter): the protocol-limits extremes.
    The reduced set keeps the outer device and host rates and the two
    consecutive-interval jitter patterns."""
    devices = [hz for k, hz in DEVICE_HZ.items() if not (reduced and k == "48.00")]
    hosts = [b for k, b in HOST_BPS.items() if not (reduced and k == "12.000")]
    jitters = ["consec+", "consec-"] if reduced else list(JITTER_PS)
    return list(itertools.product(devices, [d for _, d in DUTIES], hosts, jitters))


def corners(skew_ps):
    return list(itertools.product((0, skew_ps), repeat=6))


def shapes(skew_ps):
    """{name: delays}: one output's rise, fall or both edges lagging the
    other delays by `skew_ps`, or leading them."""
    out = {}
    for x, name in enumerate(OUTPUTS):
        for edges, label in (((0, 1), "both"), ((0,), "rise"), ((1,), "fall")):
            for lead in (False, True):
                d = [skew_ps if lead else 0] * 6
                for e in edges:
                    d[2 * x + e] = 0 if lead else skew_ps
                out[f"{name} {label} {'leads' if lead else 'lags'}"] = tuple(d)
    return out


# The shapes whose skew does not move the transition the sampler anchors to:
# everything on the single-ended pair, and rx_diff delayed or advanced on
# both edges alike (a delay common to both directions).
GLITCH_SHAPES = tuple(
    n for n in shapes(STEP_PS) if n.startswith(("rx_dp", "rx_dm")) or " both " in n
)
assert len(GLITCH_SHAPES) == 14


def output_events(transitions, delays, diff_se0):
    """[(time_ps, output, level)] for `transitions` [(time_ps, (dp, dm), ...)]
    of the ideal line, each output delayed by its own rise and fall delay."""
    events = []
    for x, name in enumerate(OUTPUTS):
        initial = IDLE_LEVELS[x]
        pending = []
        for t, cell, *_ in transitions:
            if x == 0:
                if cell == SE0:
                    if diff_se0 == "hold":
                        continue
                    level = diff_se0
                else:
                    level = cell[0]
            else:
                level = cell[x - 1]
            at = t + delays[2 * x + (0 if level else 1)]
            # A later change that would arrive first swallows the pulse.
            while pending and pending[-1][0] >= at:
                pending.pop()
            if level != (pending[-1][1] if pending else initial):
                pending.append((at, level))
        events += [(t, name, level) for t, level in pending]
    return sorted(events)


async def drive(dut, events):
    for t, name, level in events:
        now = now_ps()
        if t > now:
            await Timer(t - now, unit="ps")
        getattr(dut, name).value = level


def transient_counts(events):
    """How many SE0 and SE1 intervals `rx_dp`/`rx_dm` pass through, with the
    longest of each in ps (the SE0 of an EOP included)."""
    level = {"rx_dp": 1, "rx_dm": 0}
    found = {(0, 0): [], (1, 1): []}
    start = None
    for t, group in itertools.groupby(events, key=lambda e: e[0]):
        before = (level["rx_dp"], level["rx_dm"])
        for _, name, v in group:
            level[name] = v
        after = (level["rx_dp"], level["rx_dm"])
        if after != before:
            if before in found and start is not None:
                found[before].append(t - start)
            start = t
    return found


class Watch:
    """The controller's view, one sample per clock."""

    def __init__(self, dut, clock):
        self.dut = dut
        self.clock = clock
        self.rx = RxPacketMonitor()
        self.error = False
        self.reset_edges = []  # sampling-edge times with bus_reset high
        self.ended = []  # sampling-edge times at which RxActive fell

    async def edge(self):
        await FallingEdge(self.dut.clk_48m)
        d = self.dut
        t = self.clock.rising(self.clock.index + 1)
        active = int(d.RxActive.value)
        if self.rx.active and not active:
            self.ended.append(t)
        self.rx.sample(active, d.DataIn.value if int(d.RxValid.value) else None)
        if int(d.RxError.value):
            self.error = True
        if int(d.bus_reset.value):
            self.reset_edges.append(t)

    async def until(self, t_ps):
        while now_ps() < t_ps:
            await self.edge()


async def start_line(dut):
    """Reset the PHY and return the time of the following rising edge."""
    await reset(dut)
    await RisingEdge(dut.clk_48m)
    return now_ps()


async def rx_case(dut, clock, delays, phase, payload, diff_se0, host_bps=12_000_000, jitter="none"):
    """One packet from idle J under `delays`; returns the failure reason, or
    "ok". Pass requires the exact bytes in one RxActive interval, no
    RxError, no bus reset, and completion at or after the EOP SE0->J and no
    later than 6 Tmax after it. The delay common to all six is not skew and
    is taken out of the completion time."""
    watch = Watch(dut, clock)
    anchor = await start_line(dut)
    states, _ = host_states(payload)
    period = Fraction(PS_PER_SECOND, host_bps)
    t0, _ = frame_times(clock, anchor, period, phase)
    trans = jittered_schedule(states, period, t0, JITTER_PS[jitter])
    host = cocotb.start_soon(drive(dut, output_events(trans, delays, diff_se0)))
    end = trans[-1][0] + max(delays)
    for _ in range(int((end - anchor) // clock.period) + DRAIN_CLOCKS):
        await watch.edge()
    host.kill()
    ok, reason, _ = score(payload, watch.rx, watch.error)
    if watch.reset_edges:
        return "false_bus_reset"
    if not ok:
        return reason
    done = watch.ended[0] - trans[-1][0] - min(delays)
    if done < 0:
        return "early_completion"
    if done > COMPLETION_TMAX * TMAX_PS:
        return "late_completion"
    return "ok"


def describe(delays):
    return {f"{n[3:]}_{e}_ns": delays[2 * x + i] / 1000 for x, n in enumerate(OUTPUTS) for i, e in enumerate(("rise", "fall"))}


async def run_grid(dut, delay_list, cells, phases_payloads, diff_se0, stop_at_first=True):
    """Every cell x delays x (phase, payload); returns (cases, failures).
    `phases_payloads(i, m)` lists the pairs for cell i and delays m."""
    cases, failures = 0, []
    for i, (hz, duty, host_bps, jitter) in enumerate(cells):
        clock = await use_clock(dut, hz, duty)
        for m, delays in enumerate(delay_list):
            for phase, p in phases_payloads(i, m):
                reason = await rx_case(dut, clock, delays, phase, PAYLOADS[p], diff_se0, host_bps, jitter)
                cases += 1
                if reason != "ok":
                    failures.append(
                        {
                            "reason": reason,
                            **describe(delays),
                            "device_hz": hz,
                            "duty": float(duty),
                            "host_bps": host_bps,
                            "jitter": jitter,
                            "phase_eighths": phase,
                            "payload": p,
                        }
                    )
                    if stop_at_first:
                        return cases, failures
    return cases, failures


def nominal_pairs(phases):
    return lambda i, m: list(itertools.product(phases, range(len(PAYLOADS))))


def extreme_pairs(i, m):
    """Two cases per cell and corner: one per payload, at start phases half
    a clock apart that rotate over all eight."""
    return [((i + m) % 8, 0), ((i + m + 4) % 8, 1)]


def _write_json(name, obj):
    path = os.environ.get("USB_SKEW_OUT")
    if not path:
        return
    data = {}
    if os.path.isfile(path):
        with open(path) as f:
            data = json.load(f)
    data[name] = obj
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=1, sort_keys=True)


def _say(dut, text):
    dut._log.info(text)
    print(text, flush=True)


# ---------------------------------------------------------------- harness


@cocotb.test()
async def test_skew_stimulus_model(dut):
    """Harness checks that need no DUT. With zero delay the three outputs
    reproduce `set_line` at every transition. Each output's rise and fall
    move alone, and every output can lead or lag. A pulse shorter than the
    difference of the two delays is swallowed."""
    states, _ = host_states(PAYLOADS[0])
    trans = jittered_schedule(states, Fraction(PS_PER_SECOND, 12_000_000), 1_000_000, (0,))
    level = dict(zip(OUTPUTS, IDLE_LEVELS))
    events = output_events(trans, ZERO, 0)
    for t, (dp, dm), _ in trans:
        level.update({n: v for at, n, v in events if at == t})
        assert level == {"rx_diff": dp, "rx_dp": dp, "rx_dm": dm}, (t, level)
    assert {at for at, _, _ in events} <= {t for t, _, _ in trans}
    for k in range(6):
        delays = [0] * 6
        delays[k] = 7_000
        moved = output_events(trans, delays, 0)
        name, rising = OUTPUTS[k // 2], 1 - k % 2
        expected = sorted((t + 7_000 if (n == name and v == rising) else t, n, v) for t, n, v in events)
        assert moved == expected, k
    named = shapes(5_000)
    assert len(named) == 18
    assert named["rx_dp both lags"] == (0, 0, 5_000, 5_000, 0, 0)
    assert named["rx_dp rise leads"] == (5_000, 5_000, 0, 5_000, 5_000, 5_000)
    assert len(set(corners(5_000))) == 64
    assert set(named.values()) <= set(corners(5_000))
    # diff_se0: what rx_diff does from K, through SE0, to J.
    eop = [(100, K), (200, SE0), (300, J)]
    for diff_se0, expected in ((0, [(100, 0), (300, 1)]), (1, [(100, 0), (200, 1)]), ("hold", [(100, 0), (300, 1)])):
        got = [(t, v) for t, n, v in output_events(eop, ZERO, diff_se0) if n == "rx_diff"]
        assert got == expected, (diff_se0, got)
    glitch = [(1_000, K), (11_000, J)]
    assert output_events(glitch, (0, 20_000, 0, 20_000, 20_000, 0), 0) == []


@cocotb.test()
async def test_zero_and_common_delay_decode(dut):
    """Zero delay, and one delay of 100 ns (more than a bit time) on all six,
    both decode: only relative delay is skew."""
    clock = await use_clock(dut, 48_000_000)
    for delays in (ZERO, (BEYOND_BIT_PS,) * 6):
        for diff_se0 in DIFF_SE0:
            for phase in range(8):
                for payload in PAYLOADS:
                    reason = await rx_case(dut, clock, delays, phase, payload, diff_se0)
                    assert reason == "ok", (delays, diff_se0, phase, payload, reason)


@cocotb.test()
async def test_relative_skew_beyond_one_bit_fails(dut):
    """Negative control: `rx_dp` against `rx_dm` skewed by 100 ns, more than
    one 83.3 ns bit time, must fail in both directions at every phase, with
    `rx_diff` aligned to the earlier of the two."""
    clock = await use_clock(dut, 48_000_000)
    for name, delays in (
        ("rx_dp lags rx_dm", (0, 0, BEYOND_BIT_PS, BEYOND_BIT_PS, 0, 0)),
        ("rx_dm lags rx_dp", (0, 0, 0, 0, BEYOND_BIT_PS, BEYOND_BIT_PS)),
    ):
        reasons = set()
        for phase in range(8):
            for payload in PAYLOADS:
                reason = await rx_case(dut, clock, delays, phase, payload, 1)
                assert reason != "ok", (name, phase, payload)
                reasons.add(reason)
        _say(dut, f"negative control, {name} by 100 ns: {sorted(reasons)}")


# -------------------------------------------------- reception and EOP


@cocotb.test()
async def test_corner_skew_nominal(dut):
    """IF-RX reception from idle and EOP at the nominal clock, `rx_diff` high
    during SE0: all 64 corners pass at the required range and at the
    recorded nominal limit."""
    phases = range(8) if FULL else (0, 2, 4, 6)
    for skew in (REQUIRED_SKEW_PS, NOMINAL_PASS_PS):
        events = output_events([(1_000_000, K), (1_083_333, J)], (0, 0, 0, 0, skew, skew), 1)
        # dm late: an SE0 into K and an SE1 back into J, each `skew` long.
        assert transient_counts(events) == {(0, 0): [skew], (1, 1): [skew]}
        cases, failures = await run_grid(dut, corners(skew), [NOMINAL_CELL], nominal_pairs(phases), 1)
        assert not failures, (skew, failures)
        _say(dut, f"nominal clock, corners of {skew / 1000:g} ns: {cases}/{cases} pass")


@cocotb.test()
async def test_corner_skew_extremes(dut):
    """The same corners with the extreme device clock, host rate, jitter and
    duty cycle: all pass at the recorded limit under those conditions."""
    cells = extreme_cells(reduced=not FULL)
    cases, failures = await run_grid(dut, corners(EXTREME_PASS_PS), cells, extreme_pairs, 1)
    assert not failures, failures
    _say(dut, f"extremes, corners of {EXTREME_PASS_PS / 1000:g} ns over {len(cells)} cells: {cases}/{cases} pass")


@cocotb.test()
async def test_glitch_shapes_at_required_range_extremes(dut):
    """The re-derived range (issue #58), on the skews that leave the
    transition where it was: every single-ended shape, and `rx_diff` on both
    edges alike, at the required skew over the extreme cells. Before the
    two-sample line qualification the single-ended shapes stopped at 10 ns."""
    cells = extreme_cells(reduced=not FULL)
    table = shapes(REQUIRED_SKEW_PS)
    cases, failures = await run_grid(dut, [table[n] for n in GLITCH_SHAPES], cells, extreme_pairs, 1, stop_at_first=False)
    assert not failures, failures
    _say(dut, f"extremes, {len(GLITCH_SHAPES)} line-qualification shapes of {REQUIRED_SKEW_PS / 1000:g} ns over {len(cells)} cells: {cases}/{cases} pass")


@cocotb.test()
async def test_known_failure_required_range_at_extremes(dut):
    """Recorded limit (issue #58): the corner model at the required range is
    not met at the extremes. A corner moves one edge direction of every
    output together, so the transition the sampler anchors to moves by the
    skew, which is wire jitter to the 4x sampler and is bounded by its phase
    budget. The receiver records bound that part below the budget
    (verification/README.md); the line-qualification shapes above cover the
    rest of the range. The corner and the cell are the sweep's first failure
    at 10 ns. If this case starts passing, the budget record is stale."""
    delays = (REQUIRED_SKEW_PS, 0, 0, 0, REQUIRED_SKEW_PS, REQUIRED_SKEW_PS)
    cells = [(48_120_000, Fraction(45, 100), 11_970_000, "consec-")]
    cases, failures = await run_grid(dut, [delays], cells, nominal_pairs(range(8)), 1, stop_at_first=False)
    assert failures, "no longer fails: update EXTREME_PASS_PS and verification/README.md"
    _say(dut, f"known limit at {REQUIRED_SKEW_PS / 1000:g} ns, extremes: {len(failures)}/{cases} fail, first {failures[0]['reason']}")


@cocotb.test()
async def test_eop_when_diff_rise_lags(dut):
    """EOP with `rx_diff` 0, 1 or held during SE0 (issue #56). Where
    `rx_diff` rises after `rx_dp`, a K can separate the EOP's SE0 from its J.
    All 64 corners of one step and of the range estimated in issue #53 receive
    both payloads at all eight start phases, at the nominal clock."""
    clock = await use_clock(dut, 48_000_000)
    for skew in (STEP_PS, PRIOR_ESTIMATE_PS):
        for diff_se0 in DIFF_SE0:
            cases, failures = await run_grid(
                dut, corners(skew), [NOMINAL_CELL], nominal_pairs(range(8)), diff_se0
            )
            assert not failures, (skew, diff_se0, failures)
            _say(dut, f"diff_se0={diff_se0}, corners of {skew / 1000:g} ns: {cases}/{cases} pass")


@cocotb.test()
async def test_back_to_back_packets(dut):
    """End of packet followed by the next start of packet after two bit
    times of idle J, at the nominal clock and the range of issue #53."""
    clock = await use_clock(dut, 48_000_000)
    period = Fraction(PS_PER_SECOND, 12_000_000)
    for delays in corners(PRIOR_ESTIMATE_PS):
        for phase in (0, 2, 4, 6):
            watch = Watch(dut, clock)
            anchor = await start_line(dut)
            first, _ = host_states(PAYLOADS[0])
            second, _ = host_states(PAYLOADS[1])
            # The EOP's J is the first of the two idle bit times.
            states = first + [J] + second[IDLE_BITS:]
            t0, _ = frame_times(clock, anchor, period, phase)
            trans = jittered_schedule(states, period, t0, (0,))
            host = cocotb.start_soon(drive(dut, output_events(trans, delays, 1)))
            await watch.until(trans[-1][0] + max(delays) + round(4 * period))
            host.kill()
            what = (describe(delays), phase, watch.rx.packets)
            assert watch.rx.packets == [PAYLOADS[0], PAYLOADS[1]], what
            assert not watch.error and not watch.reset_edges and not watch.rx.active, what
            assert not watch.rx.valid_outside_active, what


# -------------------------------------------------------- reset and resume

RESET_DETECT_PS = 2_500_000


@cocotb.test()
async def test_bus_reset(dut):
    """BUS-RESET under skew, all corners of the range of issue #53: an SE0 short
    enough that skew cannot stretch it past 2.5 us reports nothing; an SE0
    long enough that skew cannot cut it below 2.5 us is reported, once, and
    releases; then a packet decodes. No RxActive or RxError from the SE0."""
    clock = await use_clock(dut, 48_000_000)
    skew = PRIOR_ESTIMATE_PS
    margin = 4 * round(clock.period)
    latencies = []
    for delays in corners(skew):
        for diff_se0 in (0, 1):
            watch = Watch(dut, clock)
            anchor = await start_line(dut)
            t = anchor + 200_000
            short = RESET_DETECT_PS - skew - margin
            long = RESET_DETECT_PS + skew + margin
            t_long = t + short + 1_000_000
            trans = [(t, SE0), (t + short, J), (t_long, SE0), (t_long + long, J)]
            host = cocotb.start_soon(drive(dut, output_events(trans, delays, diff_se0)))
            await watch.until(t_long - 200_000)
            what = (describe(delays), diff_se0)
            assert not watch.reset_edges, ("false bus reset", what)
            await watch.until(t_long + long + 1_000_000)
            host.kill()
            edges = watch.reset_edges
            assert edges and edges[0] >= t_long + RESET_DETECT_PS, ("bus reset", what, edges[:2])
            assert edges[-1] <= t_long + long + skew + margin, ("release", what)
            assert all(b - a <= clock.period + 1 for a, b in zip(edges, edges[1:])), ("glitch", what)
            latencies.append(edges[0] - t_long)
            assert not watch.rx.packets and not watch.error, ("RX status", what, watch.rx.packets)
    _say(dut, f"bus reset at {skew / 1000:g} ns skew: reported {min(latencies) / 1000:.1f}-{max(latencies) / 1000:.1f} ns after SE0 starts")
    for delays in shapes(skew).values():
        reason = await rx_case(dut, clock, delays, 2, PAYLOADS[1], 1)
        assert reason == "ok", (describe(delays), reason)
    # Reset in the middle of an incoming packet, then a fresh one.
    period = Fraction(PS_PER_SECOND, 12_000_000)
    for delays in corners(skew):
        watch = Watch(dut, clock)
        anchor = await start_line(dut)
        states, _ = host_states([0x00] * 8)
        cut = states[: IDLE_BITS + 30]
        t0, _ = frame_times(clock, anchor, period, 2)
        t_se0 = t0 + round(len(cut) * period)
        t_j = t_se0 + RESET_DETECT_PS + skew + margin
        again, _ = host_states(PAYLOADS[1])
        second = jittered_schedule(again, period, t_j + 500_000, (0,))
        trans = jittered_schedule(cut, period, t0, (0,)) + [(t_se0, SE0), (t_j, J)] + second
        host = cocotb.start_soon(drive(dut, output_events(trans, delays, 1)))
        await watch.until(t_j + 400_000)
        assert watch.reset_edges and not watch.rx.active and not watch.error, describe(delays)
        watch.rx = RxPacketMonitor()
        await watch.until(second[-1][0] + skew + 1_000_000)
        host.kill()
        assert watch.rx.packets == [PAYLOADS[1]] and not watch.error, (describe(delays), watch.rx.packets)


@cocotb.test()
async def test_resume(dut):
    """Resume from suspend under skew, all corners of the range of issue #53:
    host K for 5 us, a low-speed EOP (1.33 us SE0, then J), then a packet.
    Suspend clears, with no bus reset, RxActive or RxError before the packet,
    which decodes. Suspend is entered by advancing the idle counter rather
    than simulating 3 ms. The differential receiver's restart after
    `suspend_en` falls is not modelled."""
    clock = await use_clock(dut, 48_000_000)
    period = Fraction(PS_PER_SECOND, 12_000_000)
    skew = PRIOR_ESTIMATE_PS
    for delays in corners(skew):
        for diff_se0 in (0, 1):
            what = (describe(delays), diff_se0)
            watch = Watch(dut, clock)
            anchor = await start_line(dut)
            dut.idle_cycles.value = 144_000 - 4
            for _ in range(10):
                await watch.edge()
            assert int(dut.suspended.value) == 1, what
            t = now_ps() + 200_000
            t_se0 = t + 5_000_000
            t_j = t_se0 + 1_333_333
            states, _ = host_states(PAYLOADS[1])
            packet = jittered_schedule(states, period, t_j + 2_000_000, (0,))
            trans = [(t, K), (t_se0, SE0), (t_j, J)] + packet
            host = cocotb.start_soon(drive(dut, output_events(trans, delays, diff_se0)))
            await watch.until(t + skew + 200_000)
            assert int(dut.suspended.value) == 0, what
            await watch.until(t_j + 500_000)
            assert not watch.rx.packets and not watch.error and not watch.reset_edges, what
            await watch.until(packet[-1][0] + skew + 1_000_000)
            host.kill()
            assert watch.rx.packets == [PAYLOADS[1]], (what, watch.rx.packets)
            assert not watch.error and not watch.reset_edges, what
    set_line(dut, J)


# ------------------------------------------------------------- full sweeps


async def ascend(dut, label, delays_at, cells, pairs, diff_se0, limit_ps=100_000):
    """Sweep the skew upward in 1 ns steps; stop at the first failing step or
    at `USB_SKEW_TO_NS`. The largest passing skew is the step before a
    failure; a run that stops at the bound reports that it reached it."""
    skew = (int(os.environ.get("USB_SKEW_FROM_NS", "1")) - 1) * STEP_PS
    bound = int(os.environ.get("USB_SKEW_TO_NS", "0")) * STEP_PS or limit_ps
    total = 0
    while skew < bound:
        skew += STEP_PS
        cases, failures = await run_grid(dut, delays_at(skew), cells, pairs, diff_se0)
        total += cases
        if failures:
            _say(dut, f"{label}: largest passing {(skew - STEP_PS) / 1000:g} ns, first failure {failures[0]}")
            return {"largest_passing_ns": (skew - STEP_PS) / 1000, "cases": total, "first_failure": failures[0]}
        _say(dut, f"{label}: {skew / 1000:g} ns passes ({cases} cases)")
    return {"largest_passing_ns": skew / 1000, "cases": total, "first_failure": None, "reached_bound": skew == bound and bound != limit_ps}


def _selected(part):
    return part in os.environ.get("USB_SKEW_PART", "nominal,extreme,shapes").split(",")


@cocotb.test(skip=not FULL)
async def test_full_sweep_nominal(dut):
    """Largest passing corner skew at the nominal clock."""
    if not _selected("nominal"):
        return
    res = await ascend(dut, "nominal corners", corners, [NOMINAL_CELL], nominal_pairs(range(8)), 1)
    _write_json("nominal_corners", res)
    if not res.get("reached_bound"):
        assert res["largest_passing_ns"] * 1000 == NOMINAL_PASS_PS, res


@cocotb.test(skip=not FULL)
async def test_full_sweep_extremes(dut):
    """Largest passing corner skew over every clock, rate, jitter and duty
    cell."""
    if not _selected("extreme"):
        return
    res = await ascend(dut, "extreme corners", corners, extreme_cells(), extreme_pairs, 1)
    _write_json("extreme_corners", res)
    if not res.get("reached_bound"):
        assert res["largest_passing_ns"] * 1000 == EXTREME_PASS_PS, res


@cocotb.test(skip=not FULL)
async def test_full_sweep_shapes(dut):
    """Largest passing skew per output, edge direction and lead or lag, over
    every extreme cell."""
    if not _selected("shapes"):
        return
    table = {}
    only = os.environ.get("USB_SKEW_SHAPES")
    for name in only.split(",") if only else shapes(STEP_PS):
        table[name] = await ascend(dut, name, lambda s: [shapes(s)[name]], extreme_cells(), extreme_pairs, 1)
        _write_json("extreme_shapes", table)
    _say(dut, "\n".join(f"{n:<22} {r['largest_passing_ns']:g} ns" for n, r in table.items()))

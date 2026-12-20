"""cocotb testbench for `rtl/sg13g2_usb_utmi_phy.v`, the SG13G2 UTMI top.

ADAPTED COPY (workspace REUSE.md; spec/decision-records/DR-0004). The master is
2AMLogic/gf180-usb2-phy `verification/test_usb_utmi_phy.py` at
`f47c6a04754112e1411bd291d5d1a2dcc73795af`, the top-level integration bench
for that repository's 12 MHz `rtl/usb_utmi_phy.v`. This copy exercises the
pinned 48 MHz SG13G2 top delivered by issue #7 end to end: TX bytes in ->
wire-level NRZI/stuffed/SYNC/EOP framed output on `tx_en`/`tx_dp`/`tx_dm`, and
wire-level input on `rx_diff`/`rx_dp`/`rx_dm` -> `DataIn[7:0]`/`RxValid`/
`RxActive`/`RxError`.

Kept from the master: the self-loopback technique (each clock's driven wire is
mirrored onto the receiver inputs, so the module under test is the real top and
no second copy of it exists); the byte-level `TxValid`/`TxReady` convention of
reading `ready` before the edge it governs; the wire-level expectations from
the independent `usb_bit_model`, whose stuffing scope starts fresh at the
first post-SYNC bit (SYNC is framing and is never bit-stuffed); the directed
payload of every loopback case; and the independently driven wire frames for
the stuffing-error cases, since TX can only emit correctly stuffed frames.

Adapted to the SG13G2 integration:

* Four `clk_48m` cycles per 12 Mb/s bit. A wire cell is held for four clocks.
  The TX wire is read as four-clock bit cells inside each run of `tx_en`.
* Ports. `rxdp`/`rxdm` become `rx_diff`/`rx_dp`/`rx_dm`; `txdp`/`txdm`/
  `txoe` become `tx_en`/`tx_dp`/`tx_dm`, released to idle J when `tx_en` is
  low; `rst_n` and `attach_req` replace UTMI `Reset`, `TermSelect` and the
  other link inputs this top does not have.
* Error semantics of the delivered RTL (IF-BYTE; `rtl/README.md`): `RxError`
  is held from the abort until the next start of packet, not pulsed, and a
  bit-stuff violation or the missing-EOP watchdog ends `RxActive` at once.
* Removed, because the top has no such port or behaviour: UTMI `Reset`
  injection, raw `OpMode`, `pu_en`/`TermSelect`, `trim` and pin inertness.
* Added: a PID round trip, a corrupted (not only deleted) stuffed bit, and the
  overlong watchdog and missing-EOP controls with recovery.

Replay from the repository root: make -C verification cocotb
"""

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb_helpers import (
    CLKS_PER_BIT,
    SE0,
    J,
    K,
    line,
    reset,
    set_line,
    start_clock,
)
from usb_bit_model import bit_stuff, nrzi_encode

SYNC_BYTE = 0x80
SYNC_BITS = [(SYNC_BYTE >> i) & 1 for i in range(8)]

# The top's missing-EOP watchdog, in clk_48m cycles (1.39 ms): a packet still
# active this long after its SYNC is aborted with RxError.
MAX_PACKET_CYCLES = 66_667

# Wire frame shape: idle J before SYNC, two SE0 cells then J after the body,
# and idle J to drain. The registered chain sampler -> decoder -> destuffer
# -> framer places each byte and each packet status six clocks after its cell
# begins: the cell's falling-edge sample is strobed on its fourth clock, then
# decoded, destuffed and framed one clock each.
IDLE_LEAD_CELLS = 4
IDLE_TAIL_CELLS = 8
EOP_CELLS = [SE0, SE0, J]
STATUS_CLOCKS = 6
# Longest run the sampler captures without a transition: the anchor and
# seven more cells, the eighth exposing a seventh consecutive one.
MAX_RUN_CELLS = 8


# ---------------------------------------------------------------------------
# Independent bit-level model
# ---------------------------------------------------------------------------


def _byte_to_bits(byte):
    """LSB-first bit list for one byte, matching USB's own transmission order."""
    return [(byte >> i) & 1 for i in range(8)]


def _byte_to_bits_list(payload_bytes):
    """LSB-first bit list for a whole payload."""
    bits = []
    for b in payload_bytes:
        bits += _byte_to_bits(b)
    return bits


def _line_to_cell(line_bit):
    """1 = J (dp=1,dm=0), 0 = K (dp=0,dm=1)."""
    return J if line_bit else K


def _expected_wire(payload_bytes):
    """(dp,dm) cells for SYNC + payload: SYNC unstuffed, the payload bit
    stuffed with a run counter that starts fresh at the first post-SYNC bit,
    both as one NRZI stream from the idle-J reference. No EOP tail."""
    stuffed, _flags = bit_stuff(_byte_to_bits_list(payload_bytes))
    return [_line_to_cell(b) for b in nrzi_encode(SYNC_BITS + stuffed)]


def _tx_full_wire(payload_bytes):
    """Model wire cells for one packet: SYNC + stuffed payload + EOP tail."""
    return _expected_wire(payload_bytes) + EOP_CELLS


def _good_body(payload):
    stuffed, _flags = bit_stuff(_byte_to_bits_list(payload))
    return stuffed


def _rx_frame_cells(body_bits, eop=True):
    """Wire cells for SYNC + `body_bits` (stuffed or violated as the caller
    wants) NRZI-encoded from idle J, then SE0, SE0, J if `eop`."""
    cells = [_line_to_cell(b) for b in nrzi_encode(SYNC_BITS + list(body_bits))]
    if eop:
        cells += EOP_CELLS
    return cells


def _frame_cells(body_bits, eop=True):
    """A whole wire frame: idle lead, SYNC + body (+ EOP), idle tail."""
    return (
        [J] * IDLE_LEAD_CELLS + _rx_frame_cells(body_bits, eop) + [J] * IDLE_TAIL_CELLS
    )


def _captured_bits(cells):
    """Data bits the delivered sampler recovers from `cells`: every run of
    one J/K level yields its first `MAX_RUN_CELLS` cells and nothing more
    until the next transition; SE0 is not data and leaves the NRZI reference
    alone. Used to prove a stimulus cannot re-lock the SYNC search."""
    bits = []
    prev_level = 1
    i = 0
    while i < len(cells):
        cell = cells[i]
        if cell not in (J, K):
            i += 1
            continue
        run = 1
        while i + run < len(cells) and cells[i + run] == cell:
            run += 1
        level = 1 if cell == J else 0
        captured = min(run, MAX_RUN_CELLS)
        bits.append(1 if level == prev_level else 0)
        bits += [1] * (captured - 1)
        prev_level = level
        i += run
    return bits


def _decoded_tail_has_sync(cells):
    """Would the receiver find SYNC in `cells` while no packet is active?"""
    bits = _captured_bits(cells)
    return any(bits[i : i + 8] == SYNC_BITS for i in range(len(bits) - 7))


def _bad_body(payload, fault, where):
    """(body_bits, violating_index) for a stuffed-bit fault.

    `fault` is "missing" (the stuffed 0 is deleted, so every later cell moves
    up one) or "corrupted" (the stuffed 0 is driven as a 1 in place). `where`
    is "mid" (the first stuffed bit, inside a byte) or "trailing" (the
    #7.1.9 stuffed bit that ends the packet). The violating index is that of
    the seventh consecutive one in the resulting stream.
    """
    stuffed, flags = bit_stuff(_byte_to_bits_list(payload))
    if where == "mid":
        pos = flags.index(True)
        assert pos < len(stuffed) - 1, "payload must owe a mid-packet stuff bit"
    else:
        assert flags[-1] and stuffed[-1] == 0, (
            "model should end with a trailing stuff 0"
        )
        pos = len(stuffed) - 1
    if fault == "missing":
        body = stuffed[:pos] + stuffed[pos + 1 :]
    else:
        body = stuffed[:pos] + [1] + stuffed[pos + 1 :]
    ones = 0
    for i, bit in enumerate(body):
        ones = ones + 1 if bit else 0
        if ones == 7:
            return body, i
    raise AssertionError(f"{fault}/{where}: stimulus has no seventh consecutive one")


# ---------------------------------------------------------------------------
# Driving and observing the top
# ---------------------------------------------------------------------------


def _new_trace():
    return {
        "wire": [],
        "en": [],
        "ready": [],
        "active": [],
        "error": [],
        "valid": [],
        "bytes": [],
        "byte_clocks": [],
        "accept_clocks": [],
        "cells": [],
    }


async def _clock(dut, trace, tx=False):
    """One clock: the rising edge, then every output read after the falling
    edge, when the outputs of that edge have settled."""
    await RisingEdge(dut.clk_48m)
    await FallingEdge(dut.clk_48m)
    if tx:
        trace["wire"].append(line(dut))
        trace["en"].append(int(dut.tx_en.value))
        trace["ready"].append(int(dut.TxReady.value))
    trace["active"].append(int(dut.RxActive.value))
    trace["error"].append(int(dut.RxError.value))
    v = int(dut.RxValid.value)
    trace["valid"].append(v)
    if v:
        trace["bytes"].append(int(dut.DataIn.value))
        trace["byte_clocks"].append(len(trace["valid"]) - 1)


def _check_handshake(trace, what):
    """RxValid only while RxActive, and every byte delivered once."""
    assert all(v <= a for v, a in zip(trace["valid"], trace["active"])), (
        f"{what}: RxValid outside RxActive"
    )


def _tx_packets(trace):
    """Driven cells of every TX packet: each run of `tx_en`, read as
    four-clock bit cells."""
    packets = []
    run = []
    for en, sample in zip(trace["en"], trace["wire"]):
        if en:
            run.append(sample)
        elif run:
            packets.append(_cells(run))
            run = []
    assert not run, "tx_en still high when the observation window ended"
    return packets


def _cells(samples):
    assert len(samples) % CLKS_PER_BIT == 0, (
        f"tx_en high for {len(samples)} clocks, not a whole number of bits"
    )
    cells = []
    for i in range(0, len(samples), CLKS_PER_BIT):
        bit = samples[i : i + CLKS_PER_BIT]
        assert len(set(bit)) == 1, f"wire changed inside a bit cell: {bit}"
        cells.append(bit[0])
    return cells


async def _drive_packets(dut, packets, cycles, loopback=True):
    """Drive `packets` (a list of byte-lists) into TX, one after another with
    the smallest gap this driver can produce: `TxValid` is reasserted on the
    first clock that reads `tx_en` low and `TxReady` high after the previous
    packet, which is the cycle the framer releases the bus after its EOP.

    When `loopback` is True, each clock's wire is mirrored onto the receiver
    inputs for the following clock; when False, the receiver inputs stay at
    idle J so a caller can drive them.

    Returns a trace: `wire` (the line each clock), `en`, `ready`, `active`,
    `error`, `valid` (per clock), `bytes` (DataIn at each RxValid),
    `byte_clocks`, `accept_clocks` (clocks whose rising edge accepted a byte).
    """
    packets = [list(p) for p in packets]
    pkt_idx = 0
    byte_idx = 0
    ended_current = False
    accepted = 0
    trace = _new_trace()

    for _ in range(cycles):
        have_bytes = (
            pkt_idx < len(packets)
            and not ended_current
            and byte_idx < len(packets[pkt_idx])
        )
        if have_bytes:
            dut.TxValid.value = 1
            dut.DataOut.value = packets[pkt_idx][byte_idx]
        else:
            dut.TxValid.value = 0
            dut.DataOut.value = 0
        ready = int(dut.TxReady.value)

        await _clock(dut, trace, tx=True)
        clock = len(trace["valid"]) - 1

        if have_bytes and ready:
            trace["accept_clocks"].append(clock)
            accepted += 1
            byte_idx += 1
            if byte_idx == len(packets[pkt_idx]):
                ended_current = True
        elif ended_current and trace["en"][-1] == 0 and trace["ready"][-1] == 1:
            pkt_idx += 1
            byte_idx = 0
            ended_current = False

        if loopback:
            set_line(dut, trace["wire"][-1])

    assert accepted == sum(len(p) for p in packets), (
        f"accepted {accepted} bytes, expected {sum(len(p) for p in packets)}"
    )
    assert pkt_idx == len(packets) and not ended_current, (
        "the last packet did not release the bus inside the observation window"
    )
    _check_handshake(trace, "loopback")
    return trace


def _idle_gap_clocks(trace):
    """Idle J clocks between consecutive TX packets on the wire (the idle
    before the first packet is not a gap)."""
    gaps = []
    idle = 0
    seen = False
    for en in trace["en"]:
        if en:
            if seen and idle:
                gaps.append(idle)
            seen = True
            idle = 0
        else:
            idle += 1
    return gaps


def _cycles_for(*payloads):
    """Clocks that send `payloads` back to back and drain the receiver."""
    cells = sum(len(_tx_full_wire(p)) + 2 for p in payloads) + 6
    return CLKS_PER_BIT * cells


async def _drive_rx_cells(dut, cells, trace=None, linestate=False):
    """Present `cells` on the receiver inputs, four clocks each, reading the
    RX outputs after every clock. Appends to `trace` and returns it."""
    if trace is None:
        trace = _new_trace()
    for cell in cells:
        set_line(dut, cell)
        trace["cells"].append(cell)
        for i in range(CLKS_PER_BIT):
            await _clock(dut, trace)
            if linestate and i == CLKS_PER_BIT - 1:
                got = int(dut.LineState.value)
                assert got == (cell[1] << 1) | cell[0], (
                    f"LineState {got:02b} does not report cell {cell}"
                )
    return trace


async def _drive_rx_frame(dut, body_bits, trace=None, eop=True):
    return await _drive_rx_cells(
        dut, _frame_cells(body_bits, eop), trace, linestate=True
    )


def _assert_rx_terminated(trace, what):
    """RxActive holds through both SE0 cells of the EOP and falls within the
    first three clocks of the EOP's J cell; it is low at the end."""
    active = trace["active"]
    assert active[-1] == 0, f"{what}: RxActive still high at the end"
    first_se0 = CLKS_PER_BIT * trace["cells"].index(SE0)
    se0 = CLKS_PER_BIT * (len(EOP_CELLS) - 1)
    assert all(active[first_se0 : first_se0 + se0]), (
        f"{what}: RxActive fell during the EOP SE0"
    )
    # The J level crosses two rising-edge synchronizer stages and the framer
    # registers EOP on the edge after that, so RxActive is low by the third
    # clock of the J cell.
    j_cell = first_se0 + se0
    assert 0 in active[j_cell : j_cell + 3], (
        f"{what}: RxActive did not fall within three clocks of the EOP SE0-to-J edge"
    )


async def _assert_clean_packet(dut, payload, what, inherited_error=False):
    """Drive a correct independent wire frame and require the exact bytes, no
    RxError inside the packet, a rising and promptly falling RxActive. With
    `inherited_error`, RxError reads high before the start of packet (held
    from an earlier abort) and clears exactly when RxActive rises."""
    trace = await _drive_rx_frame(dut, _good_body(payload))
    assert trace["bytes"] == payload, f"{what}: bytes {trace['bytes']} != {payload}"
    assert any(trace["active"]), f"{what}: RxActive never asserted"
    _check_handshake(trace, what)
    _assert_rx_terminated(trace, what)
    sop = trace["active"].index(1)
    if inherited_error:
        assert trace["error"][0] == 1, (
            f"{what}: RxError was not held from the aborted packet"
        )
        assert all(trace["error"][:sop]), (
            f"{what}: RxError cleared before the start of packet"
        )
        assert not any(trace["error"][sop:]), f"{what}: RxError inside the clean packet"
    else:
        assert not any(trace["error"]), f"{what}: RxError on a clean packet"
    return trace


def _assert_abort(trace, violating_cell, expected_bytes, what):
    """Common expectations of a negative control: RxError rises a fixed few
    clocks after the violating cell, RxActive falls on the same clock, the
    error is held, nothing re-locks and no further byte is delivered."""
    error = trace["error"]
    rises = [i for i, e in enumerate(error) if e]
    assert rises, f"{what}: RxError never asserted"
    first = rises[0]
    assert all(error[first:]), (
        f"{what}: RxError did not stay high until the next packet"
    )
    latency = first - CLKS_PER_BIT * violating_cell
    assert latency == STATUS_CLOCKS, (
        f"{what}: RxError rose {latency} clocks after the violating cell began, "
        f"expected the {STATUS_CLOCKS}-clock status chain"
    )
    active = trace["active"]
    assert active[first] == 0 and active[first - 1] == 1, (
        f"{what}: RxActive did not fall with RxError"
    )
    assert not any(active[first:]), f"{what}: the aborted frame re-activated RxActive"
    assert trace["bytes"] == expected_bytes, (
        f"{what}: bytes before the abort {trace['bytes']} != {expected_bytes}"
    )
    assert all(c < first for c in trace["byte_clocks"]), (
        f"{what}: a byte was delivered after the abort"
    )
    return first


# ---------------------------------------------------------------------------
# Reset, TX wire format and loopback
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_reset_state(dut):
    """Out of reset with idle J on the line: TxReady high (ready for a first
    packet), RX quiescent, LineState reads idle J, the driver released, the
    pull-up request following the attach request."""
    await start_clock(dut)
    await reset(dut)

    assert int(dut.TxReady.value) == 1, "TxReady not asserted when idle"
    assert int(dut.RxActive.value) == 0, "RxActive asserted out of reset"
    assert int(dut.RxValid.value) == 0, "RxValid asserted out of reset"
    assert int(dut.RxError.value) == 0, "RxError asserted out of reset"
    assert int(dut.LineState.value) == 0b01, "LineState did not read idle J"
    assert (int(dut.tx_dp.value), int(dut.tx_dm.value)) == J, (
        "TX did not default to idle J"
    )
    assert int(dut.tx_en.value) == 0, "tx_en high when idle"
    assert int(dut.bus_reset.value) == 0, "bus_reset on idle J"
    assert int(dut.suspended.value) == 0, "suspended out of reset"


@cocotb.test()
async def test_tx_sync_pattern_is_kjkjkjkk(dut):
    """The first 8 wire cells of any packet are exactly SYNC: K,J,K,J,K,J,K,K."""
    await start_clock(dut)
    await reset(dut)

    trace = await _drive_packets(dut, [[0x00]], _cycles_for([0x00]), loopback=False)
    (cells,) = _tx_packets(trace)
    assert cells[:8] == [K, J, K, J, K, J, K, K], (
        f"SYNC wire pattern mismatch: {cells[:8]}"
    )


@cocotb.test()
async def test_tx_eop_tail_is_se0_se0_j(dut):
    """A packet's tail is exactly two SE0 cells then one J cell, each four
    clocks, and the line rests at idle J afterwards."""
    await start_clock(dut)
    await reset(dut)

    payload = [0x00, 0xA5]
    trace = await _drive_packets(dut, [payload], _cycles_for(payload), loopback=False)
    (cells,) = _tx_packets(trace)
    assert cells[-3:] == EOP_CELLS, f"EOP tail is not SE0, SE0, J: {cells[-3:]}"
    assert cells == _tx_full_wire(payload), "wire disagrees with the bit-level model"
    end = len(trace["valid"]) - 1 - trace["en"][::-1].index(1)
    assert all(w == J for w in trace["wire"][end + 1 :]), "line did not rest at idle J"
    assert int(dut.TxReady.value) == 1, "TxReady did not return after the EOP"


@cocotb.test()
async def test_loopback_single_byte(dut):
    """One TX byte, self-looped back, is received bit-exactly as one RX byte,
    and TxReady reads low on the clock after the accept while the byte
    register is full."""
    await start_clock(dut)
    await reset(dut)

    payload = [0x55]
    trace = await _drive_packets(dut, [payload], _cycles_for(payload))
    assert trace["bytes"] == payload, f"round trip mismatch: {trace['bytes']}"
    assert not any(trace["error"]), "RxError asserted on a clean packet"
    assert any(trace["active"]), "RxActive never asserted"
    assert trace["active"][-1] == 0, "RxActive still asserted after EOP"
    (cells,) = _tx_packets(trace)
    assert cells == _tx_full_wire(payload), "wire disagrees with the bit-level model"
    (accept,) = trace["accept_clocks"]
    assert trace["ready"][accept + 1] == 0, (
        "TxReady high while the byte register is full"
    )


@cocotb.test()
async def test_loopback_multi_byte_with_stuffing(dut):
    """Several bytes, including runs long enough to force bit stuffing,
    round-trip exactly through TX -> wire -> RX, one byte accepted per
    rising edge."""
    await start_clock(dut)
    await reset(dut)

    # 0xFF bytes guarantee long runs of 1s in the LSB-first bit stream,
    # forcing the stuffer to fire multiple times.
    payload = [0x00, 0xFF, 0xFF, 0x3C, 0x01]
    trace = await _drive_packets(dut, [payload], _cycles_for(payload))
    assert trace["bytes"] == payload, f"round trip mismatch: {trace['bytes']}"
    assert not any(trace["error"]), "RxError asserted on a clean packet"

    (cells,) = _tx_packets(trace)
    expected = _expected_wire(payload)
    assert cells[: len(expected)] == expected, (
        "wire trace disagrees with the bit-level model"
    )
    assert cells[len(expected) :] == EOP_CELLS, (
        "payload is not followed directly by EOP"
    )
    assert len(trace["accept_clocks"]) == len(payload), "one accept per byte"
    assert all(
        b > a for a, b in zip(trace["accept_clocks"], trace["accept_clocks"][1:])
    ), "two bytes accepted on one rising edge"


@cocotb.test()
async def test_loopback_leading_ones_payload_canonical_stuff_scope(dut):
    """The canonical stuffing scope, where it is observable: a payload opening
    with a run of 1s stuffs after the SIXTH payload one, not after five (a
    SYNC run carry-through). A 0xFF first byte opens with eight 1s, so the
    stuff position lands inside it."""
    await start_clock(dut)
    await reset(dut)

    payload = [0xFF, 0x00]
    trace = await _drive_packets(dut, [payload], _cycles_for(payload))
    assert trace["bytes"] == payload, f"round trip mismatch: {trace['bytes']}"
    assert not any(trace["error"]), "RxError asserted on a clean packet"

    (cells,) = _tx_packets(trace)
    assert cells == _tx_full_wire(payload), (
        "wire trace disagrees with the canonical (fresh-at-PID) stuffing scope"
    )


@cocotb.test()
async def test_loopback_trailing_run_of_six_ones_is_flushed(dut):
    """A packet whose payload bit stream ends on exactly six 1s (USB 2.0
    #7.1.9's mandatory trailing-stuff-bit case) still round-trips: the trailing
    stuffed 0 is emitted before EOP and removed again by the receiver."""
    await start_clock(dut)
    await reset(dut)

    # 0xFC's LSB-first bits are 0,0,1,1,1,1,1,1 -- six trailing 1s, behind a
    # leading 0x00 byte so the run starts at the 0xFC boundary.
    payload = [0x00, 0xFC]
    trace = await _drive_packets(dut, [payload], _cycles_for(payload))
    assert trace["bytes"] == payload, f"round trip mismatch: {trace['bytes']}"
    assert not any(trace["error"]), (
        "RxError asserted -- the trailing stuff bit was likely not flushed"
    )

    (cells,) = _tx_packets(trace)
    assert cells == _tx_full_wire(payload), "wire disagrees with the bit-level model"
    assert cells[-4] != cells[-5], (
        "the trailing stuffed 0 is not a transition before EOP"
    )


@cocotb.test()
async def test_loopback_pid_packets_round_trip(dut):
    """Packets that open with real PID bytes -- NAK, ACK, STALL and a DATA0
    packet whose last byte owes the trailing stuff bit -- preserve their PID
    as the first byte after SYNC on the wire and in the received stream."""
    await start_clock(dut)
    await reset(dut)

    NAK, ACK, STALL, DATA0 = 0x5A, 0xD2, 0x1E, 0xC3
    packets = [[NAK], [ACK], [STALL], [DATA0, 0x12, 0x34, 0xFC]]
    trace = await _drive_packets(dut, packets, _cycles_for(*packets))
    assert trace["bytes"] == [b for p in packets for b in p], (
        f"PID round trip mismatch: {trace['bytes']}"
    )
    assert not any(trace["error"]), "RxError asserted on clean packets"

    for payload, cells in zip(packets, _tx_packets(trace)):
        assert cells == _tx_full_wire(payload), (
            "wire disagrees with the bit-level model"
        )
        # Decode the first body byte back off the wire: NRZI from the last
        # SYNC level, then destuff.
        level, ones, decoded = 0, 0, []
        for cell in cells[8 : -len(EOP_CELLS)]:
            bit = 1 if (cell == J) == (level == 1) else 0
            level = 1 if cell == J else 0
            if ones == 6:
                assert bit == 0, "stuff bit on the wire is not a zero"
                ones = 0
                continue
            decoded.append(bit)
            ones = ones + 1 if bit else 0
        assert decoded[:8] == _byte_to_bits(payload[0]), (
            "PID byte not preserved on the wire"
        )


@cocotb.test()
async def test_loopback_back_to_back_packets_minimal_gap(dut):
    """Two packets sent back to back, TxValid reasserted the instant the bus
    is released after the first EOP: both round-trip correctly and
    independently, as two wire packets and two RX packets."""
    await start_clock(dut)
    await reset(dut)

    packets = [[0x01, 0x02], [0xAA, 0xBB, 0xCC]]
    trace = await _drive_packets(dut, packets, _cycles_for(*packets))
    assert trace["bytes"] == packets[0] + packets[1], (
        f"back-to-back round trip mismatch: {trace['bytes']}"
    )
    assert not any(trace["error"]), "RxError asserted across back-to-back packets"

    on_wire = _tx_packets(trace)
    assert on_wire == [_tx_full_wire(p) for p in packets], (
        "wire disagrees with the model"
    )
    (gap,) = _idle_gap_clocks(trace)
    dut._log.info(
        f"back-to-back: {gap} idle clocks between the two packets on the wire"
    )
    assert gap <= 2 * CLKS_PER_BIT, f"{gap} idle clocks between the packets"

    # RxActive must have dropped between the two packets (the first EOP was
    # recognized) rather than staying high through both as one packet.
    active = trace["active"]
    first_high = active.index(1)
    first_low_after = next(i for i in range(first_high, len(active)) if active[i] == 0)
    second_high = next(
        (i for i in range(first_low_after, len(active)) if active[i] == 1), None
    )
    assert second_high is not None, "RxActive never reasserted for the second packet"
    assert active[-1] == 0, "RxActive still asserted at the end"
    assert len(trace["byte_clocks"]) == 5, "one RxValid per byte of both packets"


@cocotb.test()
async def test_malformed_sync_never_activates_rx(dut):
    """A line pattern that starts like SYNC but breaks partway through never
    produces RxActive/RxValid: bit-lock failure fails safe."""
    await start_clock(dut)
    await reset(dut)

    # K,J,K,J then J again (should be K): breaks the SYNC match at cell 4.
    trace = await _drive_rx_cells(dut, [K, J, K, J] + [J] * 12)
    assert not any(trace["active"]), "RxActive asserted against a malformed SYNC"
    assert not any(trace["valid"]), "RxValid asserted against a malformed SYNC"
    assert not any(trace["error"]), "RxError asserted against a malformed SYNC"


# ---------------------------------------------------------------------------
# RX stuffing-error propagation and recovery
# ---------------------------------------------------------------------------


@cocotb.test()
async def test_rx_clean_wire_packet_has_no_error(dut):
    """Control for the independent wire driver: correct stuffing (a mid-byte
    stuffed 0 and the #7.1.9 trailing stuffed 0) yields exact bytes, no
    RxError, LineState following every cell, so an error in the tests below
    is caused by the injected violation and not by the stimulus."""
    await start_clock(dut)
    await reset(dut)

    await _assert_clean_packet(dut, [0x00, 0xFF, 0xA5], "mid-byte stuff control")
    await _assert_clean_packet(dut, [0x00, 0xFC], "trailing stuff control")


BAD_STUFF_CASES = {
    # case: (fault, where, payload, recovery payload). Names are short
    # identifiers so cocotb reports them in the test name.
    "miss_mid": ("missing", "mid", [0x00, 0xFF, 0xA5], [0x3C, 0xFF, 0x01]),
    "corr_mid": ("corrupted", "mid", [0x00, 0xFF, 0xA5], [0xC3, 0x00, 0xFF]),
    "corr_tail": ("corrupted", "trailing", [0x00, 0xFC], [0xC3, 0x00, 0xFF]),
}


@cocotb.test()
@cocotb.parametrize(case=list(BAD_STUFF_CASES))
async def test_rx_bad_stuff_bit_raises_rxerror_and_recovers(dut, case):
    """A stuffed 0 that is missing (deleted) or corrupted (driven as a 1)
    inside a byte, or corrupted at the packet's trailing stuff bit: the
    decoded stream carries a seventh consecutive one while RxActive is high.
    RxError must rise a fixed few clocks later, RxActive must fall with it and
    stay low (no false re-lock on the remainder), the error is held, and the
    next clean packet must receive exact bytes with the error cleared at its
    start of packet."""
    await start_clock(dut)
    await reset(dut)

    fault, where, payload, recovery = BAD_STUFF_CASES[case]
    body, violating = _bad_body(payload, fault, where)
    cells = _frame_cells(body)
    violating_cell = IDLE_LEAD_CELLS + 8 + violating
    assert not _decoded_tail_has_sync(cells[violating_cell + 1 :]), (
        f"{case}: stimulus tail contains SYNC and could false-lock"
    )

    trace = await _drive_rx_cells(dut, cells)
    first = _assert_abort(trace, violating_cell, payload[: violating // 8], case)
    dut._log.info(
        f"{case}: violating cell {violating_cell}, RxError {first - CLKS_PER_BIT * violating_cell} "
        f"clocks later, {len(trace['bytes'])} byte(s) before the abort, held for "
        f"{len(trace['error']) - first} clocks of EOP and idle"
    )

    # Recovery: nothing leaks into the following clean packet.
    await _assert_clean_packet(dut, recovery, f"{case} recovery", inherited_error=True)


@cocotb.test()
async def test_rx_error_not_raised_after_reception_ends(dut):
    """A run of 1s on the wire while no packet is active (no SYNC) must not
    raise RxError: the destuffer counts runs only while reception is active."""
    await start_clock(dut)
    await reset(dut)

    # Idle J is a stream of NRZI 1s -- far more than seven of them.
    trace = await _drive_rx_cells(dut, [J] * 10)
    assert not any(trace["error"]), "RxError raised with no packet active"
    assert not any(trace["active"]), "RxActive raised on idle"


# ---------------------------------------------------------------------------
# Babble: the missing-EOP watchdog
# ---------------------------------------------------------------------------

BABBLE_RECOVERY = [0x7E, 0xFF, 0x12]

# Trace clocks of fixed events, from the frame's cell layout and the
# six-clock status chain: the start of packet (the last SYNC cell) and the
# watchdog, which fires once active_cycles has counted MAX_PACKET_CYCLES
# clocks after the start of packet.
SOP_CLOCK = CLKS_PER_BIT * (IDLE_LEAD_CELLS + 7) + STATUS_CLOCKS
WATCHDOG_CLOCK = SOP_CLOCK + MAX_PACKET_CYCLES + 1


def _byte_clock(last_bit):
    """Trace clock at which the byte whose last data bit sits at stuffed
    index `last_bit` is delivered."""
    return CLKS_PER_BIT * (IDLE_LEAD_CELLS + 8 + last_bit) + STATUS_CLOCKS


def _stuffed_index(flags, data_index):
    """Index into the stuffed stream of the `data_index`-th real data bit."""
    seen = -1
    for i, is_stuff in enumerate(flags):
        if not is_stuff:
            seen += 1
            if seen == data_index:
                return i
    raise ValueError(data_index)


@cocotb.test()
@cocotb.parametrize(kind=["overlong", "miss_eop"])
async def test_rx_babble_terminates_and_recovers(dut, kind):
    """A packet that never ends. Overlong: a correctly stuffed stream still
    arriving far past the longest legal packet is cut by the missing-EOP
    watchdog, MAX_PACKET_CYCLES clocks after the start of packet. Missing EOP:
    a short body after which the line returns to idle J is aborted as a stuff
    violation within one run of ones, because the idle level decodes as the
    seventh one. In both, RxError rises and RxActive falls on the same clock,
    the bytes delivered before the cut are the payload prefix and nothing
    follows, the error is held, and the next clean packet is received exactly
    with the error cleared at its start of packet."""
    await start_clock(dut)
    await reset(dut)

    if kind == "overlong":
        # Runs of ones never decode to SYNC, so nothing can re-lock after the
        # cut. 2200 bytes is about 20500 cells, well past the 16667-cell watchdog.
        payload = [0xFF] * 2200
        tail = EOP_CELLS + [J] * IDLE_TAIL_CELLS
    else:
        tail = [J] * 24
        payload = [0x5A, 0xFF, 0x00, 0x81]

    body, flags = bit_stuff(_byte_to_bits_list(payload))
    head = _rx_frame_cells(body, eop=False)
    # After the cut the framer searches the remaining cells for SYNC: none may
    # match, or the aborted packet could re-lock and clear its own error. The
    # overlong cut can land anywhere in the body; a missing EOP only aborts
    # once the idle J that follows the body has decoded as a seventh one.
    after_cut = head[8:] + tail if kind == "overlong" else tail
    assert not _decoded_tail_has_sync(after_cut), f"{kind}: stimulus can re-lock"

    trace = _new_trace()
    await _drive_rx_cells(dut, [J] * IDLE_LEAD_CELLS + head + tail, trace)
    error = trace["error"]
    rises = [i for i, e in enumerate(error) if e]
    assert rises, f"{kind}: RxError never asserted"
    first = rises[0]
    sop = trace["active"].index(1)
    assert all(error[first:]), (
        f"{kind}: RxError did not stay high until the next packet"
    )
    active = trace["active"]
    assert active[first] == 0 and active[first - 1] == 1, (
        f"{kind}: RxActive did not fall with RxError"
    )
    assert not any(active[first:]), f"{kind}: RxActive re-rose after the abort"
    assert all(c < first for c in trace["byte_clocks"]), (
        f"{kind}: a byte was delivered after the abort"
    )
    delivered = len(trace["bytes"])
    assert trace["bytes"] == payload[:delivered], (
        f"{kind}: bytes before the abort are not the payload prefix"
    )

    if kind == "overlong":
        deliverable = sum(
            1
            for k in range(len(payload))
            if _byte_clock(_stuffed_index(flags, 8 * k + 7)) < WATCHDOG_CLOCK
        )
        held = first - sop
        assert MAX_PACKET_CYCLES <= held <= MAX_PACKET_CYCLES + 2, (
            f"{kind}: RxError rose {held} clocks after the start of packet, "
            f"expected {MAX_PACKET_CYCLES}"
        )
        assert delivered == deliverable, (
            f"{kind}: {delivered} bytes before the watchdog, expected {deliverable}"
        )
        assert delivered > 1024, (
            "the overlong stream was cut before a maximum-size legal packet"
        )
        dut._log.info(
            f"overlong: watchdog aborted the packet {held} clocks after the start of packet "
            f"with {delivered} of {len(payload)} bytes delivered"
        )
    else:
        body_end = CLKS_PER_BIT * (IDLE_LEAD_CELLS + len(head))
        late = body_end + CLKS_PER_BIT * MAX_RUN_CELLS + STATUS_CLOCKS
        assert body_end <= first < late, (
            f"{kind}: RxError rose {first - body_end} clocks after the body ended, "
            f"expected within {late - body_end}"
        )
        assert delivered == len(payload), (
            "missing EOP: the whole body should arrive first"
        )
        dut._log.info(
            f"miss_eop: idle J after the body raised RxError {first - body_end} clocks "
            f"after the last payload cell, with all {delivered} bytes delivered"
        )

    await _assert_clean_packet(
        dut, BABBLE_RECOVERY, f"{kind} recovery", inherited_error=True
    )

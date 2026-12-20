"""Shared cocotb helpers for the SG13G2 `verification/test_usb_*.py` benches.

ADAPTED COPY (workspace REUSE.md; spec/decision-records/DR-0004). The master is
2AMLogic/gf180-usb2-phy `verification/cocotb_helpers.py` at
`f47c6a04754112e1411bd291d5d1a2dcc73795af`, whose clock is GF180's 12 MHz
bit-time interface clock. Every per-module bench there drives its DUT off that
clock and starts it the same way, so the pattern lives in one place. This copy
keeps that structure for the two benches that exercise the SG13G2-facing top
`rtl/sg13g2_usb_utmi_phy.v`: `test_usb_utmi_phy.py` and
`test_usb_rx_clock_tolerance.py`.

What differs from the master, and why:

* The clock is `clk_48m`, the single 48 MHz reference of the SG13G2 partition.
  One 12 Mb/s bit is four of its cycles, so the bit period is four clock
  periods (`BIT_PERIOD_PS`). The RX path samples each bit on a falling edge
  between rising edges and re-anchors on every line transition, so a wire cell
  is held for `CLKS_PER_BIT` clocks, not one.
* `start_clock` starts the clock by its port name on this top.
* `reset` drives this top's reset and attach ports and waits until the PHY is
  awake: `TxReady` returns only after the reset release is synchronized and two
  real pad samples have qualified the idle J line, which is the contract for a
  first TX byte. The master's `_reset` helpers are deliberately not
  consolidated (they differ per DUT); here both benches share one DUT and one
  reset, so it is.
* `set_line` writes the receiver inputs together: `rx_diff` carries the data
  level, `rx_dp`/`rx_dm` qualify SE0 and SE1, and the top selects the
  differential bit only while the single-ended pair differs. Driving
  `rx_diff` with the D+ level is the translated receiver's normal-operation
  mapping.
"""

from cocotb.clock import Clock
from cocotb.triggers import FallingEdge

# 48 MHz is 20833.33 ps. 20834 ps is 48 MHz to within 0.004% (47.99846 MHz),
# chosen over 20833 ps so the half period is a whole number of picoseconds at
# this simulator's 1 ps precision; the Clock driver requires an even period.
# The Icarus smoke bench `tb_sg13g2_usb_utmi_phy_smoke.v` runs the same
# 10417 ps half period. Four clocks give the packet bench a bit period of
# 83336 ps. The clock-tolerance bench derives its independent host period
# from nominal 12 Mb/s.
CLK_PERIOD_PS = 20834
CLKS_PER_BIT = 4
BIT_PERIOD_PS = CLK_PERIOD_PS * CLKS_PER_BIT

# Cycles `rst_n` is held low, and the bound on the wait for `TxReady` after
# release. The PHY needs about five: reset synchronizer 2, pad-sample
# qualification 2, flag clear 1.
RESET_CYCLES = 3
READY_WAIT_CYCLES = 16

J = (1, 0)
K = (0, 1)
SE0 = (0, 0)


class RxPacketMonitor:
    """Collect one byte list per uninterrupted RxActive interval, even if empty."""

    def __init__(self):
        self.packets = []
        self.active = False
        self.valid_outside_active = False

    def sample(self, active, data):
        """Observe one controller clock. Pass None when RxValid is low."""
        if active and not self.active:
            self.packets.append([])
        self.active = active
        if data is not None:
            if active:
                self.packets[-1].append(int(data))
            else:
                self.valid_outside_active = True


async def start_clock(dut):
    """Start the 48 MHz reference on `dut.clk_48m`."""
    return Clock(dut.clk_48m, CLK_PERIOD_PS, unit="ps").start()


def set_line(dut, cell):
    """Present `cell`, a `(dp, dm)` pair, to the receiver inputs."""
    dp, dm = cell
    dut.rx_dp.value = dp
    dut.rx_dm.value = dm
    dut.rx_diff.value = dp


async def reset(dut):
    """Hold `rst_n` low, then release and wait until the PHY is awake.

    Leaves the line at idle J, the attach request asserted and the TX
    interface idle. Returns on a falling edge with `TxReady` and `rpu_en` high.
    """
    dut.rst_n.value = 0
    dut.attach_req.value = 1
    dut.TxValid.value = 0
    dut.DataOut.value = 0
    set_line(dut, J)
    for _ in range(RESET_CYCLES):
        await FallingEdge(dut.clk_48m)
    dut.rst_n.value = 1
    for _ in range(READY_WAIT_CYCLES):
        if int(dut.TxReady.value) == 1 and int(dut.rpu_en.value) == 1:
            break
        await FallingEdge(dut.clk_48m)
    assert int(dut.TxReady.value) == 1, "TxReady did not return after reset release"
    assert int(dut.rpu_en.value) == 1, "rpu_en did not follow the attach request"


def line(dut):
    """The `(dp, dm)` pair the TX interface presents on the wire.

    With `tx_en` low both drivers release, and the idle bus settles at J; with
    it high the driven pair is the wire. A loopback mirror of this value is the
    line a second PHY on the same bus would receive.
    """
    if int(dut.tx_en.value):
        return (int(dut.tx_dp.value), int(dut.tx_dm.value))
    return J

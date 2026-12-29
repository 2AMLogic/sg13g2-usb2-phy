# tx-powerup — released state while VDD33 ramps with VDD absent

The interface section of `spec/target-spec.md` gives the analog macro "a
high-impedance default during power-up". `tx-off` ramps both rails together
with the pads forced by ideal sources, so it cannot see a driver that turns
on while the 1.2 V rail is still down. This bench does.

VDD is held at 0 V and VDD33 ramps from zero to the grid value in 1 µs,
1 ms and 100 ms. D+ and D− carry 15 kΩ and 50 pF to ground, and D+ also
1.5 kΩ to a 3.3 V source. A released driver leaves D− at ground and D+ at
3.0 V. The limits are the TX-DC levels: D− at most 0.3 V and D+ at least
2.8 V over the whole ramp. The grid is the five MOS corners, three
temperatures and three VDD33 values. The reverse supply order, with VDD up
first and the host pull-up present while VDD33 is off, remains untested.

Replay, from `sim/`: `python3 -m sg13g2.campaign run tx-powerup`.

## Records

| Record | DUT | Result |
|---|---|---|
| [`20261228-205650-d7a5cee`](records/20261228-205650-d7a5cee.md) | `688824b8`, with the supply detector | **pass**, 45/45: D− at most 63 mV, D+ at least 2.9997 V |
| [`20261228-204117-a634505`](records/20261228-204117-a634505.md) | `86a9716a`, the netlist before this change | **error**: fails at SF / 125 °C on the 100 ms ramp (D− 2.00 V at 3.0 V, 2.76 V at 3.3 V); the 3.6 V point did not converge |
| [`20261228-203823-ce7e1a0`](records/20261228-203823-ce7e1a0.md) | `ac0019ab`, `XNC` gate buffer without the detector | **error**: D− up to 3.59 V, failing at 36, 35 and 23 points on the three ramps; one point did not converge |

The last two are the negative controls. The bench runs nominal devices
only; it has not run with mismatch draws.

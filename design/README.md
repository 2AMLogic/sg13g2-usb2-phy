# design

Transistor-level schematics (xschem) and the netlists the `sim/` records were
taken on. The xschem capture of the TX and receiver slices is not drawn yet:
the committed SPICE subcircuits below are the simulated source of every
record, and the schematic sheets are a follow-up (see "Open items").

## SG13G2 USB 2.0 Full-Speed line driver — `usb2_fs_tx.spice`

Status: schematic-level simulation only (no layout, no extraction).

### Pin map (spec rows IF-TX and IF-PAD)

| Pin | Domain | Role |
|---|---|---|
| `dp`, `dm` | 3.3 V `sg13_hv`, pad side of the series termination | D+ and D− pads |
| `tx_dp`, `tx_dm`, `tx_en` | 1.2 V `sg13_lv` inputs referenced to `vss` | With `tx_en` = 1 the pads carry J = (1,0), K = (0,1) and SE0 = (0,0) in (`tx_dp`, `tx_dm`) order; with `tx_en` = 0 both pads are released whatever the data pins hold |
| `vdd33`, `vdd`, `vss` | supplies | 3.0–3.6 V analog rail, 1.08–1.32 V digital rail, common ground |

The interface forbids driving SE1 = (1,1). The TX-OFF bench keeps `tx_en`
low. It sets the data pins to (1,1) for the D+ sweep, (0,0) for the D−
sweep, and (1,1) for rail sequencing.

Instance parameters `mm_en` (1 draws mismatch, 0 forces every instance to
its nominal point), `rser_scale` (scales the series termination) and
`ramp_scale` (scales the gate-ramp bias resistors) exist for the Monte-Carlo
parameter check and the negative controls; a production instance leaves them
at their defaults.

### Blocks

| Block | Instances | What it does |
|---|---|---|
| `usb2_fs_lvlshev` | `XLS_P`, `XLS_M`, `XLS_EN` | Balanced LV-to-HV level shifter: an `sg13_lv` inverter makes the complement of the input, two `sg13_hv` NMOS pull down the two output nodes and two cross-coupled `sg13_hv` PMOS latch them. Both phases come from identical halves, so the D+/D− data skew is mismatch only. |
| `usb2_fs_tx_slewstage` | `XDRV_P`, `XDRV_M` | One line: tri-state NAND gates, two current-limited gate drivers and the complementary output stage. |
| Bias | `XRBP`, `XBP`, `XRBN`, `XBN` | Two resistor-referenced current sources (`rhigh` + diode-connected device) that set the gate-ramp currents. |

### Output stage and slew control

Each output device is turned on by a gate that ramps linearly at
`I_bias / C_gate` and reaches its rail about 35 ns later. The current-limited
inverter that drives it (a switch in series with a current source, with a
plain switch for the opposite edge) gives a linear ramp, so the device
delivers most of the edge in saturation with a current that rises as the
square of the ramp. The pad swing is then cubic in time and its 10–90 % width
scales as the cube root of drive strength and ramp rate, which keeps
rise/fall matching and the D+/D− crossover near mid-scale when the NMOS and
PMOS drives differ by a corner.

The low side is a two-device series stack whose pad-side gate is the
level-shifted enable; the high side is one PMOS. Gate logic on the 3.3 V
rails: `gn = ~tx_dp & tx_en` (low side on) and `gp = ~(tx_dp & tx_en)` (PMOS
on when `gp` = 0), so with `tx_en` = 0 both output gates rest at their off
rails whatever the data pins hold. The high-side logic path carries a
capacitive load (`XN3C`) on the inverter input `n3` that delays it onto the
low-side start time. Without the load the crossover sits about 0.2 V above
mid-scale.

### Transistor sizing

| Devices | Size | Why |
|---|---|---|
| `XND`, `XNC` (low-side stack) | 360 µm / 0.45 µm, 36 fingers each | About 4.1 Ω each at `VDD33` = 3.3 V, 8.2 Ω in series. The poly resistor supplies most of the nominal output impedance. |
| `XPD` (high side) | 630 µm / 0.45 µm, 63 fingers | About 8.2 Ω, matched to the stack at the typical corner. |
| `XGNB`, `XGPB` (ramp current sources) | 2 µm and 5.0 µm | Mirror ratios that put the PMOS gate ramp (about 1.8 pF) on the same duration as the NMOS ramp (about 1 pF). |
| `XRBP`, `XRBN` | `rhigh`, 0.93 µm × 14 µm | About 21 kΩ, roughly 100 µA of ramp bias. |
| `XGNS`, `XGND`, `XGPS`, `XGPP` | 6 µm / 0.45 µm | Fast OFF-edge switches. |
| `XN3C` | 1500 µm / 0.45 µm | Drain at `n3` with gate, source and body tied to VSS. The drain capacitance delays the high-side path. |
| Logic | 2 µm / 0.45 µm | NAND, inverter and level-shifter devices. |

### Series termination

`XRS_P` and `XRS_M` are `rppd` poly resistors, 10.0 µm wide and 0.77 µm long,
in series with each pad. With `rsh_rppd` = 260 Ω/□ the body is
260 × 0.77 / 10.006 = 20.0 Ω; the PDK subcircuit's end resistance
(`rc = rz = 35 µm² / w` = 3.5 Ω) shows up twice in the simulated value, so a
lonely resistor measures 27.0 Ω (checked at the typical resistor section).
The resistor corners are 234 Ω/□ (best) and 286 Ω/□ (worst), so the body
moves ±10 %. Including both fixed ends gives 25.01–29.01 Ω at the
reference temperature.
With the driver at 8.2 Ω nominal that gives the TX-Z budget
28 Ω < 25.01 + R_drv,min … 29.01 + R_drv,max < 44 Ω, with per-corner verification pending the corrected grid.

### HV stress topology

The 3.3 V `sg13_hv` devices that face the pads are the low-side stack
(`XNC` pad-side, `XND` rail-side) and the high-side PMOS `XPD`. No cascode
bias is available to them in the released state, so this design does **not**
claim to bound a 3.6 V pad: the TX-OFF record (`sim/tx-off/records/`) is the
per-device terminal-stress evidence for rows SUP and TX-OFF, taken in the
disabled state, across a forced pad sweep to 3.6 V, and during rail
sequencing with the pads held at 3.6 V. Two facts it records rather than
assumes:

- with both gates at ground the stack does not split the pad voltage — the
  pad-side device takes nearly all of it, because its source is off ground
  (body effect) while the rail-side device sees only the leakage drop;
- a pad above `VDD33` forward-biases the `XPD` drain-body junction, which is
  the back-power path into `vdd33` (the bench reports that current next to
  the driver leakage).

Row SUP stays open on this evidence; the assembled pad-ring path (IF-PAD) is
not owned here.

## SG13G2 USB 2.0 Full-Speed single-ended receivers — `usb2_fs_rx_se.spice`

Status: schematic-level simulation only (no layout, no extraction).

### Pin map (spec rows IF-RX and IF-PAD)

| Pin | Domain | Role |
|---|---|---|
| `dp`, `dm` | 3.3 V `sg13_hv`, pad side | D+ and D− pads; they drive gates only |
| `rx_dp`, `rx_dm` | 1.2 V `sg13_lv` outputs referenced to `vss` | Non-inverting: a high pad gives a high `rx_dp` / `rx_dm`; both low is SE0 |
| `vdd33`, `vdd`, `vss` | supplies | 3.0–3.6 V analog rail, 1.08–1.32 V digital rail, common ground |

The leaf has no `suspend_en` pin. Row IF-CTRL asks `suspend_en` to disable
the transmitter and the *active* receiver bias while single-ended sensing is
retained; these receivers carry no bias to disable, so nothing in them
changes between active and suspend, and the PHY's `suspend_en` has no path
into the cell. Instance parameters `mm_en` (1 draws mismatch, 0 forces every
instance to its nominal point) and `n_scale` (multiplies the input NMOS
width; the negative control of the mismatch campaign) exist for the
Monte-Carlo checks; a production instance leaves them at their defaults.

### Blocks

| Block | Instances | What it does |
|---|---|---|
| `usb2_fs_rx_se_chan` | `XCH_P`, `XCH_M` | One receiver channel: an HV Schmitt trigger on `vdd33` (`XN1`/`XP1` input inverter, `XNF`/`XPF` feedback devices gated by the restored output phase `st`, `XN2`/`XP2` restoring it), an HV-device inverter on the 1.2 V rail that translates the result down (`XSN`/`XSP`), and an `sg13_lv` latch and output buffer (`XKN`, `XKP`, `XK`, `XON`, `XOP`). |

Both channels are identical, so the D+ / D− threshold offset is mismatch
only.

### Thresholds and hysteresis

With `st` low, `XPF` is on: the pad must rise until `XN1` sinks more than
`XP1` and `XPF` together before the first-stage output `a` falls. With `st`
high, `XNF` is on: the pad must fall until `XP1` sources more than `XN1` and
`XNF` before `a` rises. The rising and falling trip voltages differ by the
hysteresis; both are recorded at half the output rail and must lie inside
the 0.8 V / 2.0 V window of row RX-SE over the grid. The spec sets no
minimum hysteresis, so the benches report it and gate nothing on it.

### Level translation

`XSN` / `XSP` form an inverter on the 1.2 V rail built from `sg13_hv`
devices: their gates take the full `vdd33` swing of `a`, and their drain
`al` never leaves the 1.2 V rail, so no `sg13_lv` gate sees more than `vdd`.
`XSP` is driven with only |V_GS| = `vdd` (1.08 V at the low rail), so it is
wide and `XKN` / `XK` latch `al` once it has crossed `XKN`'s threshold:
the weak pull-up only starts the rise, the latch completes it. When `a`
goes high, `XSN` (|V_GS| = `vdd33`) overcomes the latch's keeper `XK` and
pulls `al` low.

### Transistor sizing

| Devices | Size | Why |
|---|---|---|
| `XN1` (input NMOS) | 1.0 µm / 0.45 µm | With `XP1`, sets the centre of the trip window near 1.45 V at 3.3 V. |
| `XP1` (input PMOS) | 2.0 µm / 0.45 µm | Twice the NMOS width: the HV PMOS is the weaker device per micron, so this balances the pair. |
| `XNF`, `XPF` (feedback) | 0.3 µm / 1.35 µm, 0.45 µm / 1.35 µm | Long-channel devices about a fifth of the input pair's strength, inside the model's valid 0.3–10 µm width range; they set about 0.18 V of hysteresis. |
| `XN2`, `XP2` (restore `st`) | 1.0 / 2.0 µm, 0.45 µm | Same ratio as the input pair, so `st` switches where `a` has already decided. |
| `XSN`, `XSP` (translator) | 2.0 µm and 10 µm, 0.45 µm | The NMOS has full `vdd33` gate drive; the PMOS has 1.08–1.32 V, hence five times the width. |
| `XKN` / `XKP`, `XON` / `XOP` | 0.5 / 1.0 µm and 1.0 / 2.0 µm, 0.13 µm | `sg13_lv` inverter and output buffer. |
| `XK` (keeper) | 0.5 µm / 0.50 µm | Long-channel keeper: far weaker than `XSN`, strong enough to hold `al`. |

### Operating states

| State | What the cell does |
|---|---|
| Active | Complementary paths only; the sole current beyond leakage is the crowbar current of a transition. |
| Suspend (`suspend_en` at the PHY) | Identical to active: the cell has no bias to remove, so resume K and reset SE0 reach `rx_dp` / `rx_dm` as in active operation. |
| Power-up, both rails from zero | Until `vdd33` passes the HV logic's threshold region (about 0.6–1 V) the outputs are high; a low pad then drives its output low. With the bus bias of an attached device the pads sit at J, so the outputs settle at (`rx_dp`, `rx_dm`) = (1, 0). |
| Partial rail: `vdd` present, `vdd33` at zero | Both translators see `a` at zero, so both outputs are high: the digital partition reads SE1, which is not a legal line state and raises no attach, reset or packet event (`rtl/sg13g2_usb_utmi_phy.v` decodes SE1 as LineState 11 only). |

### Receiver stress topology

The pad-facing `sg13_hv` devices are the input pair `XN1` / `XP1` of each
channel. The pad drives their gates only: no pad-facing drain, no pad-facing
junction, no DC path from the pad into either rail. That is the topology
that bounds the receiver's terminal stress: every pad-facing terminal
voltage is the pad voltage itself or the pad referred to `vdd33` or to `a`.
A 3.6 V pad therefore puts 3.6 V on the input NMOS gate (`V_GS`, and `V_GD`
while `a` is low) and 3.6 V of `V_GD` on the input PMOS when `a` is low,
above the 3.3 V maximum the HV model quotes; with `vdd33` at zero and the
pad at 3.6 V the PMOS also sees 3.6 V of `V_DS`. These excesses are
recorded as failures under `sim/rx-se-stress/`; bounding them at the pad is
the integrator's connector-path protection (IF-PAD), not this leaf. The
translator devices `XSN` / `XSP` are not pad-facing: their gates are driven
by `a`, whose swing is `vdd33`.

## Recorded results

The single-ended receivers are recorded under `sim/rx-se/` and
`sim/rx-se-stress/`; the line driver under `sim/tx-*/`.

At TT / 25 °C / 3.3 V the single-ended receivers pass the RX-SE bench on
both pads: rising and falling trip voltages of 1.55 V and 1.37 V (hysteresis
0.18 V), valid levels at 0.8 V and 2.0 V, both outputs low at SE0, resume K
and reset SE0 at the outputs within 1 ns, and 0.1–0.5 nA of rail current at
J, K and SE0. [Nominal record](../sim/rx-se/records/20261224-160030-e0479fb.md)
The mismatch-disabled unit reproduces that point and two enabled seeds move
its transfer curve. [Parameter check](../sim/rx-se/records/20261224-160035-e0479fb.parameter-check.txt)
The 45-point grid, the opposing-rail record and the 400-seed populations are
not recorded: the fleet refused every launch on 2026-12-24.
[Pending records](../sim/rx-se/README.md#recorded-results)

The pad-facing receiver gates see the pad voltage itself: at a 3.6 V pad the
input NMOS has V_GS = V_GD = 3.60 V and the input PMOS V_GD = 3.60 V, above
the HV model's 3.3 V, at VDD33 = 3.3 V and at 3.0 V. Row SUP stays open on
this evidence. [Stress record, VDD33 = 3.0 V](../sim/rx-se-stress/records/20261224-155831-e0479fb.md)

The corrected TT / 25 °C / 3.3 V line-drive run passes TX-DC, TX-Z and
TX-EDGE at this point. On both pads, VOH/VOL are 3.2922/0.0814 V under
the nominal loads and 3.2918/0.0856 V under the table-note loads. The
isolated high/low slopes are 35.50/34.76 Ω. All four normalized I–V
traces stay inside the Fig. 7-4 envelope. [Nominal record](../sim/tx-line-drive/records/20261220-044840-6df87bb.md)

The original 45-point fleet grid used mixed loads. Its TX-DC and TX-Z
coverage claims are withdrawn pending a corrected fleet grid. Re-extracting
the retained TX-EDGE waveforms finds zero reversal and compliant edge
durations and crossover voltages at all 45 points. On the second J→K
transition the D+ falls take 6.88–8.01 ns and the D− rises take 6.22–7.64 ns.
Rise/fall matching passes at 24/45 points. The limiting ratios
are 1.26130 at SS / −40 °C / 3.0 V and 0.869437 at FS / +125 °C / 3.0 V.
[Grid correction](../sim/tx-line-drive/records/20261220-040132-1c2a9a2-correction.md)

At a released 3.6 V pad with VDD33 at 3.0 V, the minimum incremental
impedance on each pad is **103.36 Ω**, below the 300 kΩ requirement.
One forced pad draws 1.492 mA, of which 1.344 mA flows back into VDD33.
With both pads held at 3.6 V during rail sequencing, peak current into
each pad is 65.648 mA.
The released-pad grid and the assembled protection path remain open.
[TX-OFF record](../sim/tx-off/records/20261220-051154-43477ef.md)

The original nominal mismatch population completed 399 of 400 seeds.
Under its frozen fixture and limits, 371 passed, 28 violated rise/fall
matching and seed 10119 errored. Replaying its archived deck reproduced
the simulator error. Corrected-fixture population yield is pending.
[Per-seed reconciliation](../sim/tx-mismatch/records/20261220-040517-1c2a9a2-reconciliation.md)

The updated [mismatch parameter check](../sim/tx-param-check/README.md)
passes the PVT-to-disabled comparison with the reference resistor substrate
grounded. At SS / 125 °C / 3.0 V the reference measures 271.768 Ω and
the two enabled seeds differ by 70.17 mV. The records still report the
observed rise/fall-matching failures.

## Open items

- Rise/fall matching over temperature (24 / 45 points pass): a
  temperature-stable per-side ramp bias.
- A pad-facing receiver input that bounds the gate stress of a pad above
  VDD33: the pad-facing `sg13_hv` gates see the pad voltage itself (see the
  receiver stress section below).

- xschem sheets for the three subcircuits (the netlist is the source today).
- A pad-facing topology that bounds the released-state stress: a cascoded
  low side with a mid-rail gate bias, or an isolated-well high side.
- Extracted-view repetition of the affected measurements once a layout exists.

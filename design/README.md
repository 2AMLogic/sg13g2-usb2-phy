# design

Transistor-level schematics (xschem) and the netlists the `sim/` records were
taken on. The xschem capture of the TX slice is not drawn yet: the committed
SPICE subcircuits below are the simulated source of every TX record, and the
schematic sheets are a follow-up (see "Open items").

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

## Recorded results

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

- xschem sheets for the three subcircuits (the netlist is the source today).
- A pad-facing topology that bounds the released-state stress: a cascoded
  low side with a mid-rail gate bias, or an isolated-well high side.
- Extracted-view repetition of the affected measurements once a layout exists.

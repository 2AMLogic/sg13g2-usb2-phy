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

SE1 = (1,1) is never driven: the interface forbids it, and the TX-OFF bench
holds those data pins at (1,1) with `tx_en` = 0 to show they are ignored.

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
gate-capacitor load (`XN3C`) that delays it onto the low-side start time;
without it the crossover sits about 0.2 V above mid-scale.

### Transistor sizing

| Devices | Size | Why |
|---|---|---|
| `XND`, `XNC` (low-side stack) | 360 µm / 0.45 µm, 36 fingers each | About 4.1 Ω each at `VDD33` = 3.3 V, 8.2 Ω in series. Small enough that the poly resistor dominates the output impedance, large enough that the corner spread of the driver stays inside the TX-Z budget. |
| `XPD` (high side) | 630 µm / 0.45 µm, 63 fingers | About 8.2 Ω, matched to the stack at the typical corner. |
| `XGNB`, `XGPB` (ramp current sources) | 2 µm and 5.0 µm | Mirror ratios that put the PMOS gate ramp (about 1.8 pF) on the same duration as the NMOS ramp (about 1 pF). |
| `XRBP`, `XRBN` | `rhigh`, 0.93 µm × 14 µm | About 21 kΩ, roughly 100 µA of ramp bias. |
| `XGNS`, `XGND`, `XGPS`, `XGPP` | 6 µm / 0.45 µm | Fast OFF-edge switches. |
| `XN3C` | 1500 µm / 0.45 µm, gate only | Gate-capacitor load (about 3 pF) that delays the high-side path onto the low-side start time; without it the crossover sits 0.2-0.5 V above mid-scale. |
| Logic | 2 µm / 0.45 µm | NAND, inverter and level-shifter devices. |

### Series termination

`XRS_P` and `XRS_M` are `rppd` poly resistors, 10.0 µm wide and 0.77 µm long,
in series with each pad. With `rsh_rppd` = 260 Ω/□ the body is
260 × 0.77 / 10.006 = 20.0 Ω; the PDK subcircuit's end resistance
(`rc = rz = 35 µm² / w` = 3.5 Ω) shows up twice in the simulated value, so a
lonely resistor measures 27.0 Ω (checked at the typical resistor section).
The resistor corners are 234 Ω/□ (best) and 286 Ω/□ (worst), so the body
moves ±10 % while the end resistance does not: 24.3 Ω to 29.7 Ω in total.
With the driver at 8.2 Ω nominal that gives the TX-Z budget
28 Ω < 24.3 + R_drv,min … 29.7 + R_drv,max < 44 Ω, and the record under
`sim/tx-line-drive/records/` shows where the corners actually land.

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

## Recorded results (schematic level, the record names the netlist hash)

`sim/tx-line-drive/records/20261220-040132-1c2a9a2.md` is the 45-point grid
(five MOS sections × −40 / 25 / 125 °C × 3.0 / 3.3 / 3.6 V, taken on the EDA
batch fleet, ngspice 47, IHP-Open-PDK 0.3.0). All 45 points completed.

| Row | Limit | Grid range | Points inside |
|---|---|---|---|
| TX-DC | V_OH 2.8–3.6 V, 15 kΩ and 14.25 kΩ to ground | 3.007–3.592 V | 45 / 45 |
| TX-DC | V_OL ≤ 0.3 V, 1.5 kΩ and 1.425 kΩ to 3.6 V | 0.077–0.095 V | 45 / 45 |
| TX-Z | 28–44 Ω per line, both driven states | 32.1–40.5 Ω | 45 / 45 |
| TX-EDGE | 10–90 % rise and fall 4–20 ns into 50 pF | 6.2–9.6 ns | 45 / 45 |
| TX-EDGE | monotonic edges | no reversal | 45 / 45 |
| TX-EDGE | D+/D− crossover 1.3–2.0 V | 1.40–1.94 V | 45 / 45 |
| TX-EDGE | rise/fall match 0.90–1.11 | 0.87–1.26 | 24 / 45 |

The record's verdict is **fail** on the last row. The mismatch is a
temperature trend: at −40 °C the D+ rise is up to 26 % slower than its fall,
at 125 °C the D− rise is up to 13 % faster than its fall, and at 25 °C every
point passes. Each side's ramp current is referenced to the other
polarity's diode (`XGNB` mirrors the PMOS reference, `XGPB` the NMOS one),
so the ramp-rate ratio drifts with temperature independently of the output
devices. Closing it needs a per-side bias whose ratio is
temperature-stable; that is the first open item below.

Mismatch, nominal population (`sim/tx-mismatch/records/20261220-040517-1c2a9a2.md`,
400 seeds at TT / 25 °C / 3.3 V on `mos_tt_mismatch` + `res_typ_mismatch`):
372 of 400 trials meet every TX-DC / TX-Z / TX-EDGE limit; 28 fail only the
rise/fall match (26 on D−, 2 on D+) and 2 errored in the simulator, so the
400/400 gate is not met. Impedance (34.4–35.5 Ω), levels and edge times
(7.1–8.1 ns) stay well inside their limits; crossover reaches 1.93 V. The
per-trial values are in the bundle's `metrics.csv`. The binding-corner
population (400 seeds at ss / 125 °C / 3.0 V) did not run: the batch fleet
refused its launch for capacity after the nominal population. The parameter
check and the negative control (scale 1.6, one seed) are recorded beside it.

`sim/tx-off/records/` holds the released-pad evidence at the 3.6 V pad with
VDD33 = 3.0 V (leakage, rail currents, back-power, per-device terminal
stress, the input-impedance grade); its 45-point grid did not run for the
same fleet reason. Each record's own status line is its verdict.

## Open items

- Rise/fall matching over temperature (24 / 45 points pass): a
  temperature-stable per-side ramp bias.

- xschem sheets for the three subcircuits (the netlist is the source today).
- A pad-facing topology that bounds the released-state stress: a cascoded
  low side with a mid-rail gate bias, or an isolated-well high side.
- Extracted-view repetition of the affected measurements once a layout exists.

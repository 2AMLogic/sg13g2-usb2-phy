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
`I_bias / C_gate` (a current-limited inverter: a switch in series with a
current source, with a plain switch for the opposite edge). The pad swing is
then cubic in time and its 10–90 % width scales as the cube root of drive
strength and ramp rate.

The opposite device of the line stays on until that ramp is under way, so
both edges start from a held pad:

- high side: `n3` falls through `XN3C` discharged by the small `XNB6`, so
  `XGPP` releases the pmos only after the low-side stack has begun to ramp;
- low side: `na3` falls fast (`XNA8`) and rises through `XRA3` into
  `XNA3C` (`XNA7` is the switch), so the stack releases only after the pmos
  ramp has begun.

The D+ pull-up can then charge the pad during no dead time ahead of a rise,
and the rise/fall ratio no longer follows temperature: before this change the
ratio tracked the ramp-start asymmetry between the single pmos and the
cascoded stack and passed at 24 of 45 points. `XNB5` (the `n3` rise) sets
where the two edges of a differential transition cross. Gate logic on the
3.3 V rails: `gn = ~tx_dp & tx_en` (low side on) and `gp = ~(tx_dp & tx_en)`
(pmos on when `gp` = 0), so with `tx_en` = 0 both output gates rest at their
off rails whatever the data pins hold.

### Transistor sizing

| Devices | Size | Why |
|---|---|---|
| `XND`, `XNC` (low-side stack) | 360 µm / 0.45 µm, 36 fingers each | About 4.1 Ω each at `VDD33` = 3.3 V, 8.2 Ω in series. The poly resistor supplies most of the nominal output impedance. |
| `XPD` (high side) | 630 µm / 0.45 µm, 63 fingers | About 8.2 Ω, matched to the stack at the typical corner. |
| `XGNB`, `XGPB` (ramp current sources) | 2 µm and 5.0 µm | Mirror ratios that put the PMOS gate ramp (about 1.8 pF) on the same duration as the NMOS ramp (about 1 pF). |
| `XRBP`, `XRBN` | `rhigh`, 0.93 µm × 14 µm | About 21 kΩ, roughly 100 µA of ramp bias. |
| `XGNS`, `XGND`, `XGPS`, `XGPP` | 6 µm / 0.45 µm | OFF-edge switches and the ON-edge switch of each current-limited inverter. |
| `XN3C`, `XNB6` | 1200 µm / 0.45 µm; 0.5 µm | The `n3` load and its small pull-down: the pmos release waits for the low-side ramp (high-side hold). |
| `XNA3C`, `XRA3`, `XNA7`, `XNA8` | 600 µm / 0.45 µm; `rhigh` 0.93 µm × 20 µm; 2 µm; 6 µm | The `na3` RC release: `na3` falls fast through `XNA8` and rises through `XRA3`, so the stack release waits for the pmos ramp (low-side hold). |
| `XWP`, `XWV` | `rhigh`, 0.93 µm × 3076 µm and 0.93 µm × 127 µm | 4.7 MΩ from the pad to the pmos well and 200 kΩ from the well to VDD33 (see "HV stress topology"). |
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
28 Ω < 25.01 + R_drv,min … 29.01 + R_drv,max < 44 Ω, with the historical per-corner simulation results below.

### HV stress topology

The 3.3 V `sg13_hv` devices that face the pads are the low-side stack
(`XNC` pad-side, `XND` rail-side) and the high-side PMOS `XPD`. `XPD` sits
in its own n-well `wp`, which `XWP` ties to the pad and `XWV` to VDD33. The
TX-OFF record (`sim/tx-off/records/`) is the per-device terminal-stress
evidence for rows SUP and TX-OFF, taken in the disabled state, across a
forced pad sweep to 3.6 V, and during rail sequencing with the pads held at
3.6 V. Two facts the records show rather than assume:

- with both gates at ground the stack does not split the pad voltage — the
  pad-side device takes nearly all of it, because its source is off ground
  (body effect) while the rail-side device sees only the leakage drop;
- the resistor-tied well leaves a substantial released-pad current and
  back-power into VDD33. At TT / 25 °C, with VDD33 at 3.0 V and D+ at
  3.6 V, the measured currents are 1.380 mA into D+ and 1.232 mA into
  VDD33. Even the full 0.6 V differential across the nominal 200 kΩ
  `XWV` would give only 3 µA. The saved pad and rail currents establish
  the failure, but cannot resolve the contributions of the PMOS channel
  and body junctions. Branch-current measurements are needed to identify
  the path.

The assembled pad-ring path (IF-PAD) is not owned here.

## Recorded results

The 45-point fleet grid recorded at `87e9c04` passes TX-DC, TX-Z and
TX-EDGE at every point
([Grid record](../sim/tx-line-drive/records/20261220-074033-87e9c04.md)).
VOH spans 2.992–3.592 V, and VOL spans 0.077–0.091 V under the nominal
state-dependent loads and reaches 0.0954 V under the table-note loads.
The isolated output impedances are 32.8–40.6 Ω, every normalized I–V
trace stays inside the Fig. 7-4 envelope, the edges (including SE0
transitions) take 5.949–7.756 ns with zero reversal, the rise/fall ratios
are 0.918–1.101 on D+ and 0.937–1.085 on D−, and the crossovers are
1.325–1.788 V. It supersedes the earlier grids, whose rise/fall matching
passed at 24 of 45 points
([Earlier correction](../sim/tx-line-drive/records/20261220-040132-1c2a9a2-correction.md)).
The grid predates the removal of unused slewstage parameters and the
comment corrections. Its frozen DUT differs byte-for-byte from the
current netlist, so a superseding fleet grid is required before selecting
mismatch binding corners with `--binding-grid`.

At a released 3.6 V pad with VDD33 at 3.0 V the current into D+ is
1.380 mA at TT / 25 °C, with 1.232 mA returned to VDD33. At FF / 125 °C
the pad current reaches 2.206 mA and the back-power current reaches
2.024 mA. The minimum incremental impedance on each pad in the grid is
91.76 Ω, far below the 300 kΩ requirement. Row TX-OFF and the released-pad
part of SUP therefore stay open.
[TX-OFF record](../sim/tx-off/records/20261220-074211-87e9c04.md)

The nominal mismatch population of the earlier fixture completed 399 of 400
seeds with 28 rise/fall matching failures; it predates this design change
and has not been re-run.
[Per-seed reconciliation](../sim/tx-mismatch/records/20261220-040517-1c2a9a2-reconciliation.md)

## Open items

- TX-OFF: identify the released-pad current path, evaluate a switched or
  isolated well or another high-side isolation topology, then re-record
  leakage, incremental impedance (> 300 kΩ) and back-power.
- A low-side bias that splits the released-pad voltage between `XNC` and
  `XND`.
- xschem sheets for the three subcircuits (the netlist is the source today).
- The 400-seed mismatch populations, the opposing-rail extremes and the
  resistor corners on this design.
- Extracted-view repetition of the affected measurements once a layout exists.

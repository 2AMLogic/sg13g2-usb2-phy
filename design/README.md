# design

Transistor-level schematics (xschem) and the netlists the `sim/` records were
taken on. The xschem capture of the TX and pull-up slices is not drawn yet: the
committed SPICE subcircuits below are the simulated source of every record,
and the schematic sheets are a follow-up (see "Open items").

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

## SG13G2 USB 2.0 Full-Speed switched D+ pull-up — `usb2_fs_rpu.spice`

Status: schematic-level simulation only (no layout, no extraction). Row
ATTACH, issue #32.

### Pin map (spec rows ATTACH, IF-CTRL and IF-PAD)

| Pin | Domain | Role |
|---|---|---|
| `dp` | 3.3 V `sg13_hv` | D+ terminal of the pull-up |
| `rpu_en` | 1.2 V input | 1 connects the pull-up, 0 releases it (row IF-CTRL; `rtl/` already drives it) |
| `t4`…`t0` | 1.2 V inputs | trim code, `t4` the MSB: 0 is the highest resistance (all trim branches open), 31 the lowest |
| `vdd33`, `vdd`, `vss` | supplies | 3.0–3.6 V termination rail, 1.08–1.32 V digital rail, common ground |

**Trim at the macro boundary (assumption).** The pin table does not say how
trim bits are supplied or stored. This design takes them as five static
1.2 V inputs: the integrator (or the test program) calibrates the die once,
drives the code and holds it. Nothing is stored on the die and no fuse or
latch is modelled. Each pin is level-shifted inside the block.

Instance parameter `mm_en` (1 draws mismatch, 0 forces every instance to its
nominal point) exists for the Monte-Carlo parameter check; a production
instance leaves it at its default.

### Decision note: a trimmed resistor, not a regulated source

Row ATTACH wants the branch current, switch included, inside the envelope of
a 1.425–1.575 kΩ resistor at every D+ voltage from 0 V to the termination
rail. The `rppd` sheet resistance is 234 / 260 / 286 Ω/□ (−10 % / +10 %), so
no untrimmed resistor meets it.

- **A regulated source** would have to deliver that current from D+ = 0 V up
  to the rail. A current source runs out of headroom near the rail, which is
  the failure the row names ("a regulated source that limits current
  fails"), and it would still need a reference resistor with the same
  corner spread. Rejected.
- **A trimmed resistor** with a switch meets the row with the calibration
  the specification already prescribes: one code per die at 25 °C, held over
  the whole grid. Chosen.

### Topology

`vdd33 — XSW — nsw — [XRB ‥ (XS4‖XR4) … (XS0‖XR0)] — dp`. `XSW` is the main
switch: a 800 µm / 0.45 µm `sg13_hv` PMOS with its source at the rail and
its gate driven below the rail by `XLS_EN`, so its gate-source voltage is
the full `VDD33` whatever D+ does (an NMOS switch would lose its overdrive
as D+ rose and fall outside the envelope near the rail). The resistor
network hangs on `nsw`: a base resistor `XRB` and five binary-weighted trim
branches, each a resistor in series with a small PMOS switch. Branch k adds
the conductance g·2^k with g = 7.085 µS, so the current rises monotonically
with the code and the trim switches carry at most 1/8 of the current each.

Six copies of `usb2_fs_rpu_lvlshev` (the `usb2_fs_tx` level shifter,
copied so each design netlist stays self-contained) convert `rpu_en` and
`t4…t0` to 3.3 V gate drives. Their cross-coupled pair draws no DC current
in either steady state, and with the LV rail absent both outputs rise to
`vdd33`, so every switch rests off through power-up and reset.

### Trim range and step

| Element | Value | Why |
|---|---|---|
| Base `XRB` | `rppd` 1.5 µm × 10.16 µm, 1800 Ω | code 0: +20 % of 1.5 kΩ |
| LSB branch `XR0` | 1.5 µm × 817 µm, 141.1 kΩ | g = 7.085 µS |
| `XR1`…`XR4` | 70.6 / 35.3 / 17.6 / 8.82 kΩ | binary weighting, 2^k·g |
| Trim switches | 4 / 8 / 15 / 30 / 60 µm | on-resistance near 1 % of the resistor each selects, so the branch ratios stay binary |
| Code 31 | 1290 Ω | −14 % of 1.5 kΩ |

The network therefore spans 0.86–1.20 of 1.5 kΩ. A `res_bcs` die (×0.90)
needs a nominal 1.667 kΩ and a `res_wcs` die (×1.10) a nominal 1.364 kΩ:
both sit several codes inside the range (margin stated per die in the
calibration record). The step is g·VDD33 = 23.4 µA at 3.3 V, which is 1.5 %
of 1.5 kΩ at code 0 and 0.8 % at code 31, so the quantization error left
after calibration is at most 0.76 %. With the `rppd` temperature
coefficients of the model (`tc1` 170 ppm/°C, `tc2` 0.4 ppm/°C² about
27 °C) the resistance moves +2.1 % at 125 °C and −0.9 % at −40 °C from its
25 °C value; the envelope is ±5 %, which leaves about 2 % for the switch.

Only `rppd` is used, so the range does not depend on `rhigh`, whose corners
differ between the PDK copies: `rsh_rhigh` is 1160 / 1360 / 1560 Ω/□ (±14.7 %)
at the pinned commit `e73adb4` and 1020 / 1360 / 1700 Ω/□ (±25 %) in the
installed release 0.3.0 that `sim/toolchain.json` pins. `rsh_rppd` is
234 / 260 / 286 Ω/□ in both.

### Calibration (declared before the sweep)

25 °C, VDD33 3.3 V, VDD 1.2 V, `rpu_en` high, D+ forced to 0 V. The code
whose branch current is nearest 3.3 V / 1.5 kΩ = 2.200 mA is selected (a tie
takes the lower code) and then held, with the die's device parameters,
through every supply, temperature and D+ voltage point. `sim/rpu-cal/` is
that sweep; `sim/rpu-attach/` holds the code.

### HV stress topology

The pad-facing `sg13_hv` devices are the main switch `XSW` and the five trim
switches; every other `sg13_hv` device is a level shifter that sees no more
than `vdd33`.

- **Enabled.** `XSW` is in triode with a few millivolts across it and
  |Vgs| = |Vgd| = VDD33, up to 3.6 V at the top of the window. The trim
  switches that are on see the same gate drive.
- **Disabled with D+ low.** `XSW` is off and its drain falls to the pad
  through the resistor network, so it holds VDD33: 3.6 V at the top of the
  window, against the 3.3 V maximum drain-source voltage
  `cornerMOShv.lib` quotes. **This exceeds the model's figure at
  VDD33 > 3.3 V and is reported as a failure**, not bounded: a 3.3 V device
  on a 3.0–3.6 V rail cannot be spared by this topology, and the row forbids
  narrowing the window.
- **D+ at 3.6 V with VDD33 at 3.0 V.** The `XSW` drain-body diode is
  forward-biased through the network and feeds current back into `vdd33`:
  a few microamperes at 25 °C. Reported as back-power.
- **Power-up and sequencing with a 3.6 V pad.** While `vdd33` is still low
  the same diode conducts through the network: about 2.3 mA peak into the
  rail at TT / 25 °C. `rpu_en` is held low through reset (row IF-CTRL), so
  the block never drives the pad on its own during sequencing, but it
  cannot stop the diode. The TX driver's `XPD` is the same path.

Row SUP stays open on this evidence, as it does for the TX.

### Recorded results

Schematic level, IHP-Open-PDK 0.3.0 (`rsh_rppd` 234 / 260 / 286 Ω/□), ngspice
47 on the batch fleet. The records are append-only under
`sim/rpu-cal/records/` and `sim/rpu-attach/records/`; replay with
`python3 -m sg13g2.campaign attach` from `sim/`.

**Calibration** ([record](../sim/rpu-cal/records/20261224-133514-9c5072b.md),
15 dies). Codes are monotonic on every die (smallest step 20.8 µA, at ss /
`res_wcs`). The selected code is 16 on all five `res_typ` dies, 7 on all five
`res_bcs` dies and 25 on all five `res_wcs` dies: the resistor corner picks
the code, the MOS corner does not. The setting extremes bracket the envelope
as designed: code 0 measures 1624 Ω (`ff_res_bcs`) to 1977 Ω (`ss_res_wcs`),
code 31 1168 Ω to 1424 Ω. The `res_bcs` dies sit 7 codes above the bottom of
the range and the `res_wcs` dies 6 codes below the top.

**ATTACH over the 45-point grid at each resistor section**
([record](../sim/rpu-attach/records/20261224-140057-9c5072b.md), 135 points,
code held): **pass, 15 of 15 dies.** The worst envelope margin over every
D+ sweep is 1.457 % of the nominal current (ss / `res_wcs`, 125 °C, 3.0 V);
the best is 5.001 %. The effective resistance from the sweeps spans
1480.1 Ω (`ff_res_bcs`, −40 °C, 3.6 V) to 1551.3 Ω (`ss_res_wcs`, 125 °C,
3.0 V). The margin is smallest at 125 °C, where the resistor has risen 2 %
from its calibrated value, and largest at −40 °C. D+ reaches 2.0 V 0.073 to
0.108 µs after `rpu_en` rises (limit 2.5 µs) and idles at 2.719 V
(`ss_res_wcs`, 125 °C, 3.0 V) to 3.277 V (`ff_res_bcs`, −40 °C, 3.6 V).

**Disabled state and stress.** With `rpu_en` low the pad leakage is at most
236 µA at a 3.6 V pad with VDD33 at 3.0 V (ff / `res_bcs`, 125 °C): that is
the `XSW` body diode feeding the rail through the network, and it is also the
back-power into VDD33 (236.2 µA). At VDD33 = 3.6 V the leakage is below
0.1 µA everywhere. During sequencing with a 3.6 V pad the back-power peaks
at 2.08–2.60 mA while `vdd33` is low. `XSW` in the enabled state holds at
most 23 mV drain-source with |Vgs| = |Vgd| = VDD33; disabled with D+ low it
holds VDD33, **3.60 V at the top of the window against the 3.3 V figure of
`cornerMOShv.lib`**; during sequencing its drain-source reaches 3.68 V. The
level shifters' PMOS devices reach 3.995 V drain-source and gate-source
while the rails collapse. These exceed the library's figure at VDD33 above
3.3 V and are recorded as failures against it, not bounded. The trim
switches never hold more than 58 mV drain-source disabled, with |Vgs| up to
3.65 V during sequencing.

**Capacitance and control current.** The block adds 581–595 fF (about
0.59 pF) at its D+ pin when released and 169–314 fF when attached at idle J,
at 1 MHz; at 100 MHz 429–449 fF released and 169–198 fF attached. Most of it
is the `rppd` parasitic of the 0.0016 mm² trim network, and it counts against
RX-CAP. The control circuitry's DC current with attach enabled is 0–15 nA
over the grid (`i_static_dc`), separately from the 181–218 µA pull-up branch
current into the 15 kΩ host pull-down.

### Open items

- The mismatch populations of the "Mismatch" paragraph (400 seeds at TT /
  25 °C / nominal and 400 at the binding corner, with calibration per seed)
  are not run yet; row ATTACH stays unmet until they are. The `rppd`
  mismatch model draws `rsh` independently per instance (`smm_rsh` 1.5 %),
  so the binary ratios of the trim branches move by about ±1 % per die;
  monotonicity needs the MSB branch within 3.2 % of the sum of the lower
  branches, which leaves margin but should be confirmed by the population.
- A topology that bounds the disabled-state drain-source stress of `XSW`
  at VDD33 above 3.3 V (for example a switch that rests with both terminals
  at the rail), the 0.59 pF the released network adds at D+, and the cost of
  the 0.0016 mm² of `rppd`.
- xschem sheets and the extracted-view repetition once a layout exists.


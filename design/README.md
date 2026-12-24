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
J, K and SE0. [Nominal record](../sim/rx-se/records/20261224-162205-9059168.md)
The mismatch-disabled unit reproduces that point and two enabled seeds move
its transfer curve. [Parameter check](../sim/rx-se/records/20261224-162210-9059168.parameter-check.txt)
The 45-point grid, the opposing-rail record and the 400-seed populations are
not recorded: the fleet refused every launch on 2026-12-24.
[Pending records](../sim/rx-se/README.md#recorded-results)

The pad-facing receiver gates see the pad voltage itself: at a 3.6 V pad the
input NMOS has V_GS = V_GD = 3.60 V and the input PMOS V_GD = 3.60 V, above
the HV model's 3.3 V, at VDD33 = 3.3 V and at 3.0 V. Row SUP stays open on
this evidence. [Stress record, VDD33 = 3.0 V](../sim/rx-se-stress/records/20261224-161244-279df8d.md)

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

## SG13G2 USB 2.0 Full-Speed differential receiver — `usb2_fs_rx.spice`

Status: schematic-level simulation only (no layout, no extraction).

### Pin map (spec rows IF-RX, IF-CTRL and IF-PAD)

| Pin | Domain | Role |
|---|---|---|
| `dp`, `dm` | 3.3 V `sg13_hv`, gate-only load | D+ and D− pads; they drive the input-pair gates and nothing else |
| `rx_diff` | 1.2 V `sg13_lv` output referenced to `vss` | High for D+ > D− and low for the reverse at the RX-DIFF decision limits; low in suspend |
| `suspend_en` | 1.2 V `sg13_lv` input | Active high; disables the active receiver bias and forces `rx_diff` low |
| `vdd33`, `vdd`, `vss` | supplies | 3.0–3.6 V analog rail, 1.08–1.32 V digital rail, common ground |

Instance parameter `mm_en` (1 draws mismatch, 0 forces every instance to its
nominal point) exists for the Monte-Carlo parameter check; a production
instance leaves it at its default.

### Blocks

| Block | Instances | What it does |
|---|---|---|
| Input stage | `XNN_D`, `XNN_DP` (NMOS, gates `dm`, `dp`), `XNP_D`, `XNP_DP` (PMOS, gates `dm`, `dp`), tails `XTN`, `XTP` | Complementary pair. The NMOS pair works where the PMOS pair is starved (common mode above about `VDD33 − 1.2 V`) and the PMOS pair where the NMOS tail is starved (common mode below about 0.9 V); over 0.8–2.5 V at least one pair is active at every rail. |
| Folds | `XF1`, `XF2`, `XMF1`, `XMF2` (PMOS, supplied from `vx`), `XQD1`, `XQD2`, `XQM1`, `XQM2` (NMOS, returned to `mg`) | Both pairs drain diode nodes only (`n1`/`n2`, `q1`/`q2`) and are mirrored 1:1 onto the output nodes `p1`/`p2`, with the signs added: D+ > D− pulls `p2` low. `XQU1`, `XQU2` hold `q1`/`q2` one diode drop above ground when an input device is off. |
| Mirror load | `XMN1` (diode at `p1`), `XMN2` (output `p2`) | Single-ended comparator output with the gain that makes the trip point sharp. |
| Bias | `XS`, `XR`, `XBN`, `XPBN`, `XPB` | One resistor-referenced leg (`vdd33 → XS → XR → vn → XBN`) sets `vn`; `XPBN`/`XPB` derive `vp` from the same current. `XS` is gated by `act_h`, the 3.3 V complement of `suspend_en`. |
| Suspend | `XSWP`, `XS2`, `XKTN`, `XKTP` | `act_h` low: `XSWP` (PMOS on `sus_h`) opens the PMOS fold supply, `XS2` opens the common return of the NMOS fold and the mirror load, and two PMOS hold `tn` and `tp` at `vdd33`. No comparator node then has a path between the rails. |
| Output | `XUP1`, `XUP2`, `XUN1`, `XUN2`, `XLVN`, `XRPO`, `XLO1P`, `XLO1N` | `rx33 = p2 NOR sus_h` on 3.3 V; an open-drain `sg13_hv` NMOS with a poly pull-up to the 1.2 V rail (HV-to-LV); one `sg13_lv` inverter gives `rx_diff`. In suspend the NOR holds `rx33` low whatever `p2` does, so the HV-to-LV stage carries no current and `rx_diff` is low. |
| `usb2_fs_rx_lvlshev` | `XACT` | LV-to-HV shifter for `suspend_en`, the same cell as `usb2_fs_lvlshev` in the transmitter. Repeated so each DUT netlist is self-contained; the integrated macro keeps one copy. |

### Operating states

| State | `act_h` | Bias | `p2` | `rx33` | `rx_h` | `rx_diff` | VDD33 current |
|---|---|---|---|---|---|---|---|
| Receive, D+ > D− | `vdd33` | on | low | high | low | **1** | active current |
| Receive, D− > D+ | `vdd33` | on | high | low | `vdd` | **0** | active current |
| Suspend, any pads | 0 | cut | floating | 0 | `vdd` | **0** | leakage only |

Suspend is thus the same output state as "D− > D+" with the bias gone; the
digital macro ignores the differential bit whenever it qualifies SE0/SE1 or
suspend (row IF-RX).

### Transistor sizing

| Devices | Size | Why |
|---|---|---|
| `XNN_D`, `XNN_DP` | 16 µm / 0.6 µm, 4 fingers | Gate length meets the HV-NMOS condition of the process-specification 3.3 V gate limit (LG ≥ 0.6 µm); area keeps σ(VT) near 2 mV (`delvto_mm` 7 mV·µm in `sg13g2_moshv_mismatch.lib`). |
| `XNP_D`, `XNP_DP` | 32 µm / 0.5 µm, 8 fingers | LG ≥ 0.5 µm for the HV-PMOS limit; twice the NMOS width for a similar overdrive at the same current. |
| `XTN`, `XTP` | 16 µm / 0.6 µm, 6 µm / 0.6 µm | 4× and 1.5× the 4 µm reference devices: about 26 µA and 14 µA. The NMOS pair must supply more than the PMOS pair sinks, because its mirrored current also feeds the mirror load (balance below). |
| `XF1`, `XF2`, `XMF1`, `XMF2` | 16 µm / 0.6 µm | 1:1 fold of the NMOS pair; PMOS to match the diode-connected devices' own type. |
| `XQD1`, `XQD2`, `XQM1`, `XQM2`, `XMN1`, `XMN2` | 8 µm / 0.6 µm | 1:1 fold of the PMOS pair and the mirror load; 0.6 µm gates for output resistance. |
| `XQU1`, `XQU2` | 0.15 µm / 20 µm | About 0.6 µA each: enough to keep an off input device's drain at a diode drop, small against the 14 µA pair current and common to both sides, so it adds no offset. |
| `XSWP`, `XS2`, `XS` | 32 µm / 0.45 µm, 16 µm / 0.45 µm, 4 µm / 0.45 µm | Switches in the supply and return paths; triode drops of a few millivolts at the operating currents. |
| `XKTN`, `XKTP` | 2 µm / 0.45 µm | Suspend keepers for the input pairs' source nodes; no current path exists in suspend, so their size only sets how fast the nodes settle. |
| `XR` | `rhigh`, 1 µm × 140 µm | 190 kΩ, about 7 µA in the reference leg at 3.3 V. |
| `XRPO` | `rhigh`, 1 µm × 73.5 µm | 100 kΩ pull-up to the 1.2 V rail; 12 µA only while the HV-to-LV stage is on (never in suspend). |
| `XUP*`, `XUN*`, `XLVN`, `XLO1*` | 4–8 µm / 0.45 µm, 1–2 µm / 0.13 µm | Logic and the 1.2 V buffer (25 fF load in the bench). |

Current balance at the output nodes: each side receives `I_N/2` from the NMOS
fold and sinks `I_P/2` (PMOS fold) plus `I_qu`; the remainder
`(I_N − I_P)/2 − I_qu ≈ 5 µA` flows through the mirror load, so the load stays
in saturation and the output gain is set by the long-gate 8 µm devices.

### HV stress topology

Only the four input-pair gates touch the pads. Each input device drains a
diode node (`n*` is a PMOS diode, `q*` an NMOS diode held one drop above
ground), and its source sits on a tail node that tracks the common mode in
receive and is held at `vdd33` in suspend. Over pads from 0 to 3.6 V, with
the other pad anywhere in that range:

- in receive, `tn` and `tp` track the pads, so every input terminal pair
  sees at most `vdd33` across it, or 3.6 V minus a diode drop for the gate
  of a device whose pad is above the rail;
- in suspend, `tn = tp = vdd33`, so a 3.6 V pad sees `3.6 V − vdd33` and a
  0 V pad sees exactly `vdd33`;
- during rail sequencing with the pads at 3.6 V and the rails at zero the
  input gates see the full pad voltage, which the 3.3 V devices do not
  bound; that case needs the pad-ring clamps the integrator owns.

The `rx-diff` bench records these stresses per device (`st_*`, `td_*`) and
grades the pad-coupled maximum `st_pad_max_v` against 3.3 V, the drain-source
limit quoted in `cornerMOShv.lib` and the gate limit of the process
specification (§§2.4–2.5, 27 °C). Internal devices see at most `vdd33`, so
at a 3.6 V rail they are over the 3.3 V limit like every `sg13_hv` device on
that rail (`st_int_max_v`). Row SUP stays open until the assembled
connector path has stress and recovery evidence (DR-0001).

### Recorded results

The nominal TT / 25 °C / 3.3 V / 1.2 V point passes every graded check of
the `rx-diff` bench. [Nominal record](../sim/rx-diff/records/20261224-140731-c9ec1f9.md)
(it supersedes the first nominal run, taken before the trip-point metrics
were defined as signed effort; fixture and design are unchanged)

- **RX-DIFF.** The rising trip point is −5.5 mV at every one of the 18
  common modes from 0.8 to 2.5 V and the falling one −5.5 mV: the high
  decision is already made at zero differential and the low decision needs
  **5.5 mV**, of the 200 mV allowed. Hysteresis is below 0.1 µV. At ±200 mV
  `rx_diff` is within 5 × 10⁻⁸ of the rail. The mean-common-mode endpoints at full differential — (0.9, 0.7),
  (0.7, 0.9), (2.6, 2.4) and (2.4, 2.6) V — give valid high and low.
- **Suspend.** `rx_diff` is below 6 × 10⁻⁸ of VDD for J, K, SE0 and a
  3.6 V / 0 V pair. VDD33 and VDD current are 5 × 10⁻¹³ A and 1.5 × 10⁻¹⁰ A
  (1.5 × 10⁻¹⁰ A summed, 3 × 10⁻⁶ of the 50 µA whole-PHY budget). The tail
  and reference currents fall to 1.5 × 10⁻⁸ of their active values.
- **Active current.** 86.5 µA from VDD33 and 10.9 µA from VDD in the J
  state (`rx_diff` high: the HV-to-LV pull-up draws VDD / 100 kΩ), 62.1 µA
  and 0.13 nA in the K state.
- **Terminal stress at 3.3 V.** The pad-coupled maximum is 3.30 V with the
  pads anywhere from 0 to 3.6 V, active or suspended: the gate of an NMOS
  input whose pad is at 0 V against its source held at `vdd33` in suspend,
  and the drain of an NMOS input whose pad is at 0 V against its diode load
  at `vdd33`. A 3.6 V pad against a 0 V partner leaves 2.99 V on the PMOS
  gate-drain overlap and 2.33 V on the NMOS gate-source. Internal devices
  reach 3.30 V. During rail sequencing with both pads at 3.6 V the input
  gates see the full 3.60 V (`st_seq_max_v`, reported): beyond the 3.3 V
  limit and bounded only by the pad-ring clamps the integrator owns.
- **Delay.** 4.3 ns rise and 5.8 ns fall at 1.65 V common mode from ±200 mV
  steps, into 25 fF.

The 45-point grid ran on the fleet (IHP-Open-PDK 0.3.0, ngspice 47, all 45
points completed). [Grid record](../sim/rx-diff/records/20261224-140820-35c1768.md)

- **RX-DIFF.** The rising trip point is −7.5 to −3.5 mV and the falling
  effort 4.5 to 14.5 mV over the grid, so the worst magnitude needed for
  either decision is **14.5 mV** (SS / −40 °C / 3.6 V) of the 200 mV
  allowed. `rx_diff` at ±200 mV and at the four endpoint pad pairs is within
  2 × 10⁻⁵ of the rail; hysteresis is below 0.5 µV.
- **Suspend.** `rx_diff` in suspend is at most 2 × 10⁻⁵ of VDD; the summed
  VDD33 + VDD current is at most **50.3 nA** (FF / 125 °C / 3.6 V), 0.1 %
  of the 50 µA budget and 0.34 % of the 15 µA stretch. The tail and
  reference currents fall below 1.9 × 10⁻⁵ of their active values.
- **Active current.** 54–141 µA from VDD33 and 8.5–15.2 µA from VDD in the
  J state over the grid.
- **Terminal stress.** With the pads from 0 to 3.6 V, active or suspended,
  the pad-coupled maximum is 3.00–3.17 V at the 3.0 V rail and 3.30 V at the
  3.3 V rail: within the 3.3 V limit, including the 3.6 V pad with VDD33 =
  3.0 V. At the 3.6 V rail it is 3.60 V — a pad at 0 V against a source held
  at `vdd33` in suspend, and a diode load pulled to `vdd33` — as for every
  `sg13_hv` device on that rail (`st_int_max_v` 3.60 V too). The grid record
  therefore reads FAIL on `st_pad_max_v` alone: at the fifteen 3.6 V-rail
  points, and at SS / 125 °C / 3.3 V by 3.5 nV of solver noise on a quantity
  that equals `vdd33`. Sequencing with the pads at 3.6 V leaves 3.60 V on the
  input gates (`st_seq_max_v`, reported).
- **Delay.** 3.3–6.0 ns rise and 4.3–8.3 ns fall over the grid into 25 fF.

The two mismatch populations and the negative control ran on the fleet
through the `rx-mismatch` bench
([records](../sim/rx-mismatch/README.md#records)).

- **Mismatch, nominal condition.** 400 seeds at TT / 25 °C / 3.3 V / 1.2 V:
  400 of 400 within every RX-DIFF, suspend, current and stress limit
  ([record](../sim/rx-mismatch/records/20261224-171643-1e53a21.md)). The
  rising trip point is −17.5 to +5.5 mV and the falling effort −3.5 to
  +18.5 mV, so the worst magnitude needed for either decision is
  **18.5 mV** of the 200 mV allowed; hysteresis is below 0.7 mV. Suspend
  current is at most 0.19 nA summed, active VDD33 current 73–100 µA, rise
  3.9–5.0 ns and fall 5.3–6.6 ns.
- **Mismatch, binding condition.** The 400-seed population at SS / −40 °C /
  3.6 V / 1.32 V is within every RX-DIFF, suspend and current limit at 400
  of 400 (worst effort 33.5 mV falling); its record reads FAIL on
  `st_pad_max_v` alone, the 3.6 V-rail stress that point carries
  ([record](../sim/rx-mismatch/records/20261224-142716-72c51e3.md)).
- **Negative control.** An ideal 220 mV offset in series with D− fails the
  gate on the row's own limits: trip point 209.5–220.5 mV against 200 mV,
  and the valid high at +200 mV and at both endpoint highs about
  5 × 10⁻⁸ of VDD against 0.7, at 8 of 8 seeds
  ([record](../sim/rx-mismatch/records/20261224-180727-c101b4a.md)). It
  leaves `st_pad_max_v` at 3.30 V, so that limit does not contribute. The
  first run of the control read ERROR instead of FAIL: the same offset
  holds `rx_diff` low through the ±200 mV delay steps, and the gate then
  failed every point on the delays it could not derive. The gate now grades
  the level such a step leaves, and the FAIL record supersedes it.

The opposing rail extremes ran on the fleet too: five MOS sections ×
−40 / 25 / 125 °C with VDD forced to the far end of its window
([3.0 V / 1.32 V record](../sim/rx-diff/records/20261224-181143-6b6cfd8.md),
[3.6 V / 1.08 V record](../sim/rx-diff/records/20261224-181415-8673dc7.md)).

- **RX-DIFF.** The worst magnitude needed for either decision is 7.5 mV
  at (3.0, 1.32) V and 14.5 mV at (3.6, 1.08) V, of the 200 mV allowed;
  `rx_diff` at ±200 mV and at the four endpoint pad pairs is within
  2.1 × 10⁻⁵ of the rail.
- **Suspend and active current.** The summed suspend current is at most
  48.8 nA (3.0 V rail) and 43.4 nA (3.6 V rail), both at FF / 125 °C.
  Active VDD33 current is 54–104 µA and 79–141 µA.
- **Terminal stress.** The pad-coupled maximum is 3.00–3.17 V at the 3.0 V
  rail and 3.60 V at the 3.6 V rail, the stress every `sg13_hv` device on
  that rail sees. The (3.0, 1.32) V record passes every graded check at 15
  of 15; the (3.6, 1.08) V record reads FAIL on `st_pad_max_v` alone, at
  all 15 points.
- **Delay.** Rise 3.9–6.0 ns and 3.3–4.7 ns, fall 4.8–8.0 ns and
  4.4–7.2 ns, into 25 fF.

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
- xschem sheets for the receiver subcircuits, and one shared copy of the
  LV-to-HV shifter once the TX and RX slices are integrated.
- A pad-facing bound during rail sequencing with the pads above the local
  supply: the receiver relies on the integrator's pad-ring clamps there.

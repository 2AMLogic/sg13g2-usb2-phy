# design

Transistor-level schematics (xschem) and the netlists the `sim/` records were
taken on. The transmitter is captured in xschem (`usb2_fs_tx.sch` and its two
sub-sheets, below); the hand-written `usb2_fs_tx.spice` stays the netlist of
record and `design/netlist.py --check` holds the sheets to it. The xschem
capture of the receiver and pull-up slices is not drawn yet: their committed
SPICE subcircuits are the simulated source of every record, and the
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
| `usb2_fs_tx_slewstage` | `XDRV_P`, `XDRV_M` | One line: tri-state NAND gates, two current-limited gate drivers, the complementary output stage with its released-state midpoint pull-down, and the pad-referenced rail `mx` = max(VDD33, pad) that its gate pull-up and released well sit on. |
| Bias | `XRBP`, `XBP`, `XRBN`, `XBN` | Two resistor-referenced current sources (`rppd` + diode-connected device) that set the gate-ramp currents. |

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
| `XNPD` (midpoint pull-down) | 12 µm / 0.45 µm | Holds the stack midpoint `nmid` at `vss` while the TX is released (gate on `nen`, the enable shifter's complement). With both stack devices off `nmid` floats, and the release edges left it 0.25 V below `vss`, 3.8 V across `XNC` from a 3.6 V pad. Off while the TX drives; its drain then sits on `nmid`, at most 3.293 V. |
| `XPD` (high side) | 630 µm / 0.45 µm, 63 fingers | About 8.2 Ω, matched to the stack at the typical corner. |
| `XGNB`, `XGPB` (ramp current sources) | 2 µm and 5.42 µm | Mirror ratios that put the PMOS gate ramp (about 1.8 pF) on the same duration as the NMOS ramp (about 1 pF). |
| `XRBP`, `XRBN` | `rppd`, 0.93 µm × 73 µm | About 21 kΩ, roughly 100 µA of ramp bias. |
| `XGNS`, `XGND`, `XGPS`, `XGPP` | 6 µm / 0.45 µm | OFF-edge switches and the ON-edge switch of each current-limited inverter. |
| `XN3C`, `XNB6` | 1200 µm / 0.45 µm; 0.5 µm | The `n3` load and its small pull-down: the pmos release waits for the low-side ramp (high-side hold). |
| `XNA3C`, `XRA3`, `XNA7`, `XNA8` | 600 µm / 0.45 µm; `rppd` 0.93 µm × 100 µm; 2 µm; 6 µm | The `na3` RC release: `na3` falls fast through `XNA8` and rises through `XRA3`, so the stack release waits for the pmos ramp (low-side hold). |
| `XWP`, `XWV`, `XWVX` | `rhigh`, 0.93 µm × 3076 µm and 0.93 µm × 127 µm; 24 µm / 0.45 µm, 12 fingers | 4.7 MΩ from the pad to the pmos well and 200 kΩ from the well to VDD33 through `XWVX`, which is on while the TX is enabled: the divider rests the well at 0.96 of VDD33 in drive. `XWVX` opens the divider when the TX is released so the well can follow the pad. |
| `XMX1`, `XMX2`, `XMX2B` | 24 µm, 36 µm, 36 µm / 0.45 µm (12, 18, 18 fingers) | The crossed pmos passes that build `mx`: `XMX2` (gate `enp`) ties it to VDD33 while enabled, `XMX2B` (gate on the pad) while the pad is a threshold below VDD33, `XMX1` (gate on VDD33) to the pad while the pad is a threshold above VDD33. `XMX2` and `XMX2B` are six times `XGPP` so the gate pull-up sees a stiff rail. |
| `XWPX` | 24 µm / 0.45 µm, 12 fingers | Ties the XPD well to `mx` while the TX is released. |
| `XMP`/`XMN`, `XMP2`/`XMN2` | 2 µm; 4 µm, 2 fingers | Two `mx`-referenced inverters that copy the enable into the pad domain (`enp`, `enx`), so no pass or well switch needs a VDD33-powered control; unpowered they rest as released. |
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

### xschem sheets

`usb2_fs_tx.sch`, `usb2_fs_lvlshev.sch` and `usb2_fs_tx_slewstage.sch`, each
with a symbol whose pin order is the committed `.subckt` port order, are the
transistor-level capture of the three subcircuits. Connectivity is
label-driven, as in the sibling SG13G2 canaries: a `lab_pin` on every
terminal names the net, the ports are `ipin`/`opin`/`iopin` symbols, and the
devices are the PDK's own `sg13g2_pr` symbols. The PDK symbols carry
`spiceprefix=X`, so a device is named `ND` on the sheet and netlists as
`XND`; each device instance sets a `format` that adds `mm_ok={mm_en}` to the
PDK's own card, which is the only departure from the stock symbols.

`design/usb2_fs_tx.spice` is not generated from the sheets. It is
hand-written and every TX record depends on its bytes: the 45-point grid
bundle freezes it, and `resolve_bindings` refuses a binding grid whose copy
differs from the current file. The sheets are therefore checked against the
netlist instead, and the netlist is edited by hand when the design changes:

```sh
source sim/env.sh
python3 design/netlist.py --check
```

This netlists `usb2_fs_tx.sch` through `klt netlist` (headless, bounded,
xschem's ERC on, the PDK resolved through `sim/pdk.json`) and compares every
`.subckt` with the committed file: the same ports, parameters and instances
(name, nets, model or value, instance parameters), ignoring comments, `+`
continuations and instance order. Every device card counts, not only `X`
cards, and a repeated instance name, a card outside any subcircuit or an
unbalanced `.subckt`/`.ends` fails the check. Each symbol's `format` must
pass every template parameter to the argument of the same name. One xschem limit is handled explicitly:
`top_is_subckt` writes the top sheet's `.subckt` without parameters, so the
`usb2_fs_tx` parameters are read from its symbol's `template`, the values an
instantiation receives. `--export FILE` writes the xschem netlist for a
side-by-side diff (it refuses to write over `usb2_fs_tx.spice`), and `python3 -m unittest discover -s design -p
'test_*.py'` covers the comparison (offline) and the live check (where klt
and the PDK are installed).

On the current sheets the check passes, ERC is clean, and the netlist
reproduces all 55 instances (11 + 6 + 38) of the committed
`usb2_fs_tx.spice` (sha256 `86a9716a…`). Six negative controls on the real
sheets each fail the gate: a device width, a `lab_pin` moved to another net,
a deleted device, a symbol whose pin direction disagrees with its sheet
(xschem ERC), a template default and a symbol `format` that drops a
parameter.

### HV stress topology

The 3.3 V `sg13_hv` devices that face the pads are the low-side stack
(`XNC` pad-side, `XND` rail-side), the high-side PMOS `XPD`, the pmos
passes `XMX1` (source on the pad) and `XMX2B` (gate on the pad), and the
drain-gate of `XGPP`/`XMN` on `gp`/`enp`, which follow the pad when it is
released above VDD33. `XPD` sits in its own n-well `wp`: the `XWP`/`XWV`
divider (through `XWVX`) rests it at 0.96 of VDD33 while the TX drives, and
`XWPX` moves it to the pad-referenced rail `mx` while the TX is released.
`mx` = max(VDD33, pad) is also the pull-up rail of the XPD gate, so with a
released pad above VDD33 the XPD gate and well both follow the higher
pad-side diffusion. The gate-to-pad voltage approaches zero. The gate
can still be 0.6 V above the drawn source on VDD33. The terminal names
below follow the SPICE D/G/S pin order.

On the earlier high side (`1b38d745`), zero-volt sources in series with
the XPD terminals resolve the released current. With a 3.6 V external
pad and 3.0 V supply, the TT / 25 °C drain and source carry 1.380 mA
and the well returns 9.56 nA. At FF / 125 °C the internal drain is at
3.541 V and the well is at 3.112 V. Its net well return is 0.582 µA.
In a separate FF device test, fixing D/G/S/B at 3.6/3.6/3.0/3.02 V gives
34.1 µA into the well supply. Raising B to 3.6 V gives −1.23 nA. These
defined biases replace the earlier unsupported 100 µA junction estimate.
[Diagnostic deck generator](../sim/tx-off/diagnostics/xpd_release.py)
and [terminal-current log](../sim/tx-off/diagnostics/xpd-release-20261228.txt).

Two earlier attempts explain the switched divider and the pad-side gate
on XMX2B. Holding the well stiff at VDD33 changed the XPD body bias and
shifted the crossover to 2.3 V. Gating the rail pass at a fixed low voltage
pulled a released low pad up toward VDD33.

**Terminal stress on the revised TX.** Each entry is the peak absolute
VDS / VGS / VGD in volts, taken over both signed extrema on both lines and
over every unit of the three line-drive grids (paired, opposing-rail and
resistor-corner, 180 decks) and the three TX-OFF grids (180 decks) on
`86a9716a`. The drive transient includes enable and the released tail; the
DC sweeps are the released-pad sweeps and the supply ramps the sequencing
transient to 1.0 µs. From `sim/`, regenerate the table from the retained
logs with

```sh
python3 -m sg13g2.tx_stress --drive tx-line-drive/corners/*-081697c --off tx-off/corners/*-081697c
```

| Device | Drive transient (180 units) | Released DC sweep (180 units) | Rail sequencing (180 units) |
|---|---|---|---|
| `XND` | 3.293 / 3.608 / 3.608 | 0.000 / 0.000 / 0.000 | 0.080 / 0.080 / 0.080 |
| `XNPD` | 3.293 / 3.619 / 3.633 | 0.000 / 3.600 / 3.600 | 0.080 / 3.600 / 3.600 |
| `XNC` | 3.612 / 4.503 / 4.503 | 3.600 / 0.000 / 3.600 | 3.601 / 0.058 / 3.600 |
| `XPD` | 3.601 / 3.606 / 3.604 | 3.600 / 0.600 / 3.600 | 3.600 / 3.600 / 0.220 |
| `XMP` | 3.605 / 3.626 / 4.507 | 0.000 / 3.600 / 3.600 | 0.000 / 3.820 / 3.820 |
| `XMN` | 3.607 / 4.507 / 4.507 | 3.600 / 0.000 / 3.600 | 3.820 / 0.044 / 3.820 |
| `XMP2` | 3.626 / 3.605 / 3.611 | 3.600 / 0.000 / 3.600 | 3.820 / 0.000 / 3.820 |
| `XMN2` | 3.611 / 3.607 / 3.611 | 0.000 / 3.600 / 3.600 | 0.000 / 3.820 / 3.820 |
| `XMX1` | 3.601 / 3.601 / 0.830 | 3.600 / 3.600 / 0.600 | 0.220 / 3.600 / 3.600 |
| `XMX2` | 0.830 / 3.602 / 3.605 | 0.600 / 0.600 / 0.000 | 3.600 / 3.600 / 0.000 |
| `XMX2B` | 0.830 / 3.601 / 3.601 | 0.600 / 3.600 / 3.600 | 3.600 / 3.600 / 0.220 |
| `XWPX` | 0.480 / 3.626 / 3.604 | 0.000 / 3.600 / 3.600 | 0.000 / 3.820 / 3.820 |
| `XWVX` | 0.393 / 3.602 / 3.602 | 0.600 / 0.600 / 0.000 | 3.600 / 3.600 / 0.004 |
| `XGPP` | 3.605 / 3.603 / 3.620 | 0.000 / 3.600 / 3.600 | 0.001 / 3.820 / 3.820 |

During drive, the shifted enable `en_h` drives the gate of grounded-source
XMN: its VGS and VGD reach 4.507 V and XMP's VGD 4.507 V, at SS where the
shifter's pull-up is weakest, worst in the `res_bcs` decks whose ramp bias
is highest (the mechanism is below). During sequencing
XMN's drain (`enp`) reaches 3.820 V while the forced VDD33 source peaks
at 3.600 V, and XMP / XMP2 / XMN2 / XWPX / XGPP reach 3.820 V on `mx`.
With the pad swept down to zero, XPD reaches −3.600 V drain-to-source.
XNC's VGS / VGD peak at 4.503 V in drive, on the same `en_h` kick.

`XNPD` bounds the released `XNC` voltage but does not remove all of the
excess over the pad. With both stack devices off, `nmid` was a floating
node: the release edges of `en_h` and `gn` left it 0.25 V below `vss`, so
the drive bench's released tail put 3.815 V across `XNC` from a 3.6 V pad,
and the released DC sweep read 3.548 V with `nmid` adrift at 0.05 V.
`XNPD` (gate `nen`) holds `nmid` at `vss` while released: the steady
released sweep now reads 3.600 / 0.000 / 3.600 and sequencing 3.601 /
0.058 / 3.600. The drive transient still peaks at 3.612 V, just after
disable and not at the enable edge. In a replay of FS / −40 °C / 3.6 V
(`tx-line-drive/corners/20261228-160649-081697c`), at 1003.336 ns the
external D− pad is at 3.589 V, the `XNC` drain (the node behind the series
resistor) at 3.598 V and `nmid` at −13.8 mV. The peak is therefore 23 mV
above the instantaneous external pad and 12 mV above 3.6 V; this transient
excess stays in the SUP assessment below.

**`XNPD` and `XNC` conduct together at release.** The enable shifter flips
`nen` before `en_h` in both directions. On enable that turns `XNPD` off
before `XNC` turns on; on release it turns `XNPD` on while `XNC` is still
on, a brief path from a high pad to `vss`. (The netlist comment above
`XNPD` says the two never conduct together. That is wrong for release. The
file is left byte-identical here because the recorded grids freeze its
sha256; correct the comment with the next DUT change.) Local replays of
the released-high D− line:

| Replay | Both above 0.1 mA | Peak `XNC` / `XNPD` current | Charge through `XNPD` |
|---|---|---|---|
| FS / −40 °C / 3.6 V | 1002.73–1003.17 ns | 2.10 / 1.85 mA | 0.54 pC |
| SS / `res_bcs` / 25 °C / 3.6 V | 1004.00–1005.12 ns | 1.84 / 1.89 mA | 1.41 pC |

On D+, released low, the smaller of the two currents stays under 40 µA. In
the FS replay, tying the `XNPD` gate to `vss` as a diagnostic changes the
pad waveforms from 999 to 1099 ns by at most 2.7 mV on D− and 0.6 mV on D+
(50 pF bench load). The overlap was measured on these two units only. The
gating is unchanged: no spec row bounds this current.

Every graded TX-DC / TX-Z / TX-EDGE metric moved by less than 1e-3
relative on the three line-drive grids against `436e59d3`; the largest
change is `rf_ratio_m_min` at SS / −40 °C / 3.6 V, 1.073365 to 1.072391
(9.1e-4), passing both times.

**Why `en_h` overshoots, and what was tried.** A local probe of the worst
unit (SS / `res_bcs` / 25 °C / 3.6 V, `tx-line-drive/corners/20261228-123022-d153ac8`)
shows the kick at the single-ended SE0→J and SE0→K edges only: the rising
line's `nmid` climbs about 3 V while `XNC` is still on at its fixed gate,
and the gate-to-channel capacitance of that 360 µm device (0.84 pF,
measured with a 1 V/µs gate ramp) lifts `en_h` from 3.600 V to 4.507 V
against the 0.85 pF of the other line's `XNC`. On a differential J↔K edge
the two lines' kicks partly cancel and `en_h` reaches 3.871 V. Moving
`XNC`'s gate to `gn` so that `XNC` is off whenever its stack is off
removes the kick (XMN VGS 3.615 V) but the low-side turn-on loses the
fixed-gate cascode: on four local replays the falls stretch to 10.0–11.3 ns
(from 5.5–6.8 ns) against rises of 5.3–5.9 ns, so rise/fall drops to
0.48–0.57 (limit 0.9–1.11) and the crossover moves to 2.75–3.00 V (limit
1.3–2.0 V) at every corner. Re-tuning the ramps around a re-gated stack is
a redesign of the edge timing, not a bound. A clamp is not ruled out. The
charge to absorb is small (0.84 pF over about 3 V in 5 ns averages about
0.5 mA). A replay of the same unit with an ideal diagnostic clamp on
`en_h`, drawing max(V(`en_h`) − V(`vdd33`), 0) / 100 Ω into `vdd33`, lowers
the peak from 4.507 V to 3.657 V with 0.57 mA peak clamp current (about
2.0 pC). That is within 0.1 V of the rail at this corner. The clamp is an
equation, not a circuit: no transistor-level clamp or shifter resizing has
been replayed, so its physical feasibility (including loading of the
ratioed shifter, whose 12 µm HV NMOS is driven at VGS = 1.08 V, and the
other corners) is open. A capacitor on `en_h` only scales the kick,
C_XNC / (C_enh + C_add): about 2.2 pF gives roughly 0.3 V (3.9 V at the
3.6 V rail) and slows the enable and release edges from about 3 ns to
10–20 ns. The kick is a 5 ns event, once per SE0 exit (end of packet), and
is listed as a failing SUP item.

**Other devices on `en_h`.** The stress probes cover the output-path and
pad-domain devices, not every gate on the enable. The kick also reaches:
`XLS_EN.XHN2` (drain on `en_h`, source on `vss`: VDS 4.507 V); `XNA4` and
`XNB4` on both lines (VGS and VGD 4.507 V); `XNA2` and `XNB2` on both lines
(VGD 4.507 V, when `n1` / `n2` is low); and `XLS_EN.XHP1` / `XHP2` (VGD
4.507 V, `en_h` against `nen`). The `XHN2` VDS and `XNA4` / `XNB4` VGS are
the `en_h` node voltage itself; the rest come from the replay of the same
unit. That replay also reads 3.76 V and 3.68 V drain-to-source on `XNA2`
and `XNB2`.

**Why `mx` overshoots in sequencing, and what was tried.** With the pad
held at 3.6 V, `XMX1` releases `mx` once VDD33 is within |Vtp| of the pad
(2.8 V at SS / −40 °C); `mx` then floats and follows the VDD33 ramp at a
ratio that rises from 0.07 to 0.32 as the XPD source-to-well junction (the
630 µm source in the well that `XWPX` ties to `mx`) loses its reverse
bias. At the worst unit the injected charge corresponds to about 0.58 pF
of coupling into about 1.55 pF of pad-domain capacitance. A pmos
capacitor from `mx` to the pad (gate on the pad, 60 × 4 µm, about 1 pF in
inversion and 0.4 pF near flat-band) lowers the peak from 3.820 V to
3.750 V and a 120 × 4 µm one to 3.715 V; staying within 0.05 V of the pad
would need about 7 pF, some 1700 µm². A resistive or always-on tie to the
pad is ruled out: it would leak into a released pad that sits below the
rail (TX-OFF needs more than 300 kΩ), which is why `XMX1` is gated on
VDD33 in the first place. The peak scales with the rail and is worst at
VDD33 = 3.6 V (3.75–3.82 V), 3.64–3.73 V at 3.3 V and 3.60–3.63 V at
3.0 V; it is a power-up event and is listed as a failing SUP item.

**SUP verdict on this table.** The limits are the 3.3 V maximum
drain-source voltage `cornerMOShv.lib` quotes for both HV devices, the
process-specification 3.3 V gate limits (§§2.4–2.5), and the model card's
own `VGS_MAX = VGD_MAX = VDS_MAX = 3.0 V` note in `sg13g2_moshv_parm.lib`,
read as for the pull-up below. No device is within all three. Against
the 3.3 V figures, `XNC` (4.503 V VGS / VGD), `XMN`, `XMP`,
`XLS_EN.XHN2`, `XLS_EN.XHP1` / `XHP2`, and `XNA2`, `XNA4`, `XNB2`, `XNB4`
on both lines (4.507 V) fail in drive through the `en_h` kick; with the released pad at 3.6 V,
`XPD`, `XNC`, `XMP`, `XMN`, `XMP2`, `XMN2`, `XMX1`, `XMX2B`, `XWPX` and
`XGPP` each take 3.600 V between two terminals, which is the 3.0–3.6 V
window the row forbids narrowing; in sequencing `XMX1`, `XMX2`, `XMX2B`
and `XWVX` take 3.600 V and `XMP`, `XMP2`, `XMN2`, `XWPX` and `XGPP` reach
3.820 V on `mx`; and at VDD33 = 3.6 V every internal `sg13_hv` device
sits on a 3.6 V rail. The 3.0 V model-card figure is exceeded on every
row. These are reported as
**failing SUP items, not waived**. The design bounds the released pad
current (above) and, since `XNPD`, the released `XNC` drain-to-source
voltage to the pad in the steady released state (the release transient
reaches 3.612 V, above); it does not bound the terminal voltages: a 3.3 V
device on a pad that may be 0.6 V above the local supply cannot be spared
at the leaf, and the connector-path clamp that bounds it is the
integrator's (IF-PAD). The two internal overshoots that remain above the
rail and the pad, `en_h` (XMN / XMP at 4.5 V) and `mx` in sequencing
(3.82 V), are characterised above with the fixes that were evaluated.
Neither has a demonstrated transistor-level fix, and both stay open.
[Grid records](../sim/tx-line-drive/README.md#grid-records-on-the-released-midpoint-pull-down-86a9716a)
and [TX-OFF records](../sim/tx-off/README.md#grid-records-on-the-released-midpoint-pull-down-86a9716a).

**Recovery after the pad stress.** The TX-OFF bench now ramps each forced
pad from 3.6 V back to VDD33 at 1.0 µs and runs to 3.0 µs. The pad-domain
rail `mx`, the XPD gate and well and the measured D+ `enp` are 0.10–0.43 V
above VDD33 at 1.06 µs and 0.02–0.31 V above it at 2.99 µs. Current from
the driver into each pad reaches 193 nA at 1.06 µs and 40 nA at 2.99 µs.
VDD33 continues to supply the bias load. An enable ties `mx` to VDD33
through `XMX2`. The specification sets no recovery bound. The corrected
fixture also measured D− `enp` at SS / −40 °C / 3.0 V. It was 0.432 V
above VDD33 at 1.06 µs and 0.286 V above VDD33 at 2.99 µs.
[Recovery grids](../sim/tx-off/README.md#grid-records-on-the-revised-slew-bias-436e59d3)
and [corrected replay](../sim/tx-off/records/20261228-133228-af538e1.md).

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

At TT / 25 °C / 3.3 V the single-ended receivers pass on the revised wake
fixture. Both pads trip at 1.55 V rising and 1.37 V falling, give valid
levels at 0.8 V and 2.0 V, and read low at SE0. The six wake delays are
0.978–1.491 ns and settled receiver current is at most 0.264 nA on either
rail. [Nominal record](../sim/rx-se/records/20261226-130217-917ce04.md)
The earlier nominal fixture also has a mismatch-disabled comparison and
two enabled draws. [Parameter check](../sim/rx-se/records/20261224-162210-9059168.parameter-check.txt)

On the revised wake fixture, recorded on the fleet from `73ac5cf`, the
receivers complete all 45 grid points inside every RX-SE limit: trip
voltages 1.15–1.79 V over the grid, the least clearance being the rising
trip at SF / 125 °C / 3.6 V, 0.21 V under the 2.0 V ceiling, and at most
92 nA of rail current. At the opposing rail extremes, (3.0 V, 1.32 V) and
(3.6 V, 1.08 V), all 30 points complete inside every limit with trips of
1.13–1.79 V and no smaller RX-SE margin than the grid's least. All 400
nominal mismatch seeds complete inside every limit, and the negative control
fails as required: rising trips of 2.01–2.03 V above the 2.0 V limit on D+
at all eight seeds and on D− at six. The binding corner, SF / 125 °C / 3.6 V,
is derived from the grid; there the mismatch-disabled unit reproduces the
grid point and two enabled draws move its first-stage transfer curve. Its
400-seed population completes inside every limit at all 400 seeds, and the
six that stopped the earlier fixture in the wake transient are among them.
[Grid record](../sim/rx-se/records/20261226-135218-73ac5cf.md),
[opposing rail extremes](../sim/rx-se/records/20261226-135432-73ac5cf.md),
[nominal population](../sim/rx-se/records/20261226-135434-73ac5cf.md),
[binding population](../sim/rx-se/records/20261226-141342-73ac5cf.md),
[parameter check](../sim/rx-se/records/20261226-143402-73ac5cf.parameter-check.txt),
[negative control](../sim/rx-se/records/20261226-145118-73ac5cf.md) and
[all records](../sim/rx-se/README.md#recorded-results)

The `a44f251` fleet records took the same grid, opposing-rail and nominal
results on the earlier wake timing. Their binding population completed 394
of 400 seeds because six stopped in the wake transient, which the 50 ps
solver breakpoints around the four wake transitions fixed (#73).
[Earlier binding population](../sim/rx-se/records/20261226-110700-a44f251.md)
and [replay results](../sim/rx-se/README.md#timestep-collapses-73)

The pad-facing receiver gates see the pad voltage itself: at a 3.6 V pad the
input NMOS has V_GS = V_GD = 3.60 V and the input PMOS V_GD = 3.60 V, above
the HV model's 3.3 V, at VDD33 = 3.3 V and at 3.0 V. Row SUP stays open on
this evidence. [Stress record, VDD33 = 3.0 V](../sim/rx-se-stress/records/20261224-161244-279df8d.md)

The 45-point fleet grid on the first pad-referenced netlist (`e608f56d`) passes TX-DC,
TX-Z and TX-EDGE at every point
([Grid record](../sim/tx-line-drive/records/20261228-082116-922a212.md)).
VOH spans 2.992–3.592 V, and VOL spans 0.077–0.091 V under the nominal
state-dependent loads and reaches 0.0954 V under the table-note loads.
The isolated output impedances are 32.8–40.6 Ω, every normalized I–V
trace stays inside the Fig. 7-4 envelope, the edges (including SE0
transitions) take 5.951–7.754 ns with zero reversal, the rise/fall ratios
are 0.926–1.109 on D+ and 0.946–1.089 on D−, and the crossovers are
1.316–1.823 V. Compared point by point to the preceding design, the largest
edge-width change is −0.11445 ns in `t_p_jk` at SS / 25 °C / 3.0 V.
The largest crossover change is +0.05288 V in `xc_jk2` at SS / 125 °C /
3.6 V. The preceding grid had already corrected the earlier 24/45 rise/fall
result. [Preceding paired grid](../sim/tx-line-drive/records/20261228-034913-1294caf.md)
and [earlier fixture correction](../sim/tx-line-drive/records/20261220-040132-1c2a9a2-correction.md).

On `e608f56d`, the released-pad impedance criterion passed all 45 paired
points (883 kΩ–3.10 MΩ against 300 kΩ). At a powered 3.6 V pad, the largest
pad current was 65.9 nA into the DUT and VDD33 supplied a net 128–234 µA.
During sequencing the signed current into each pad ranged from −1.317 µA
to +98.2 nA. The signed net return into VDD33 ranged from −236.9 µA
to +173.8 nA, with the positive peak before the supplies rose.
Both pads are still forced when the bench ends. Post-stress recovery
and the assembled clamp path keep TX-OFF open.
[Paired TX-OFF record](../sim/tx-off/records/20261228-081949-922a212.md)
and [earlier failing high side](../sim/tx-off/records/20261220-074211-87e9c04.md).

The opposing-rail grid on `e608f56d` passed impedance at 45/45 points
and line drive at 44/45. Its SS / −40 °C / (3.0, 1.32) V J→K crossover
was 1.277 V. Across the 90 resistor corners, the minimum impedance was
755 kΩ and all TX-DC and TX-Z checks passed. Twelve rise/fall checks
failed across ten points. Four SS / `res_bcs` points passed on
`15f57f96` and regressed with the first pad rail.
[Opposing rails, TX-OFF](../sim/tx-off/records/20261228-082543-922a212.md),
[opposing rails, line drive](../sim/tx-line-drive/records/20261228-082316-922a212.md),
[resistor corners, TX-OFF](../sim/tx-off/records/20261228-083018-922a212.md),
[resistor corners, line drive](../sim/tx-line-drive/records/20261228-082738-922a212.md).

**Revised slew control (`436e59d3`).** The two ramp-bias resistors and
the low-side release delay now use `rppd`. Its 234/260/286 Ω/□ sections
vary by ±10% in PDK 0.3.0. The earlier `rhigh` values were
1020/1360/1700 Ω/□ (±25%). The longer resistors retain approximately
the nominal bias resistance. XGPB sets the high-side turn-on ramp and
XNB5 sets its start time. The four regressed points now pass all
line-drive checks, with D+ maximum ratios of 1.07352–1.10629 against
1.1111. The previously limiting FF released-impedance point gives
883 kΩ, and the opposing-rail crossover replay gives 1.375 V.
[Four resistor-corner replays](../sim/tx-line-drive/README.md#resistor-corner-regression)
and [released-pad replays](../sim/tx-off/README.md#grid-records-on-the-revised-slew-bias-436e59d3).

On `436e59d3`, with the line-drive fragment's ramp-bias `.nodeset`, the
six TX grids ran on the fleet and pass at every point: line drive at the
45 points (TX-DC, TX-Z and TX-EDGE complete, crossovers 1.423–1.921 V,
rise/fall 0.923–1.084), at the opposing rail extremes (44 of 45 in the
earlier netlist; 45 of 45 now, the SS / −40 °C / (3.0, 1.32) V J→K
crossover at 1.375 V) and at the PDK resistor corners (90 points; the
twelve rise/fall failures of the earlier netlist are gone, 0.902–1.106);
and TX-OFF at the same three selections (least impedance 755 kΩ, every
sequencing reading inside the earlier bounds). The first attempt on this
DUT stopped at TT / 125 °C / 3.0 V with no transient operating point and
is kept as an error record. [Line-drive records](../sim/tx-line-drive/README.md#grid-records-on-the-revised-slew-bias-436e59d3),
[TX-OFF records](../sim/tx-off/README.md#grid-records-on-the-revised-slew-bias-436e59d3)
and [error record](../sim/tx-line-drive/records/20261228-121349-aea9fc6.md).
The `436e59d3` 45-point line-drive bundle resolves the mismatch bindings to
FF / −40 °C / 3.6 V (TX-DC), SS / 125 °C / 3.0 V (TX-Z), SS / −40 °C / 3.6 V
(TX-EDGE upper) and FF / 125 °C / 3.6 V (TX-EDGE lower)
([`sim/tx-mismatch`](../sim/tx-mismatch/README.md)).

**Released midpoint pull-down (`86a9716a`).** `XNPD` holds the low-side
stack midpoint at `vss` while the TX is released. The six TX grids ran
again on the fleet and pass at every point with every graded metric
within numerical noise of the `436e59d3` grids: line drive at the 45
points (V_OH 2.992–3.592 V, V_OL 0.077–0.091 V, 32.8–40.6 Ω, edges
5.462–7.604 ns, rise/fall 0.923–1.084 on D+ and 0.940–1.083 on D−,
crossovers 1.423–1.921 V), at the opposing rails (crossovers 1.375–1.980 V,
rise/fall 0.924–1.086) and at the PDK resistor corners (90 points;
30.9–42.6 Ω, V_OL at most 0.1003 V under the note loads, rise/fall
0.902–1.106, crossovers 1.415–1.937 V); TX-OFF at the same selections
(least impedance 868 kΩ at FF / 125 °C / 3.6 V, 745 kΩ at the resistor
corners, against 300 kΩ). The released `XNC` drain-to-source voltage is
the pad on every unit (3.600 V in the released sweep and 3.601 V in
sequencing; 3.548 V and 3.549 V before), and the drive maximum, in the
release transient, is 3.612 V (3.815 V before), 23 mV above the
instantaneous pad; `XNPD` and `XNC` conduct together briefly there. The `en_h` (4.507 V) and sequencing `mx`
(3.820 V) overshoots are unchanged and remain failing SUP items.
[Line-drive records](../sim/tx-line-drive/README.md#grid-records-on-the-released-midpoint-pull-down-86a9716a),
[TX-OFF records](../sim/tx-off/README.md#grid-records-on-the-released-midpoint-pull-down-86a9716a).
The `86a9716a` 45-point bundle resolves the four mismatch bindings to the
same corners as `436e59d3`, with margins 0.00789 (TX-DC), 0.0657 (TX-Z),
0.0242 (TX-EDGE upper) and 0.0256 (TX-EDGE lower); `sim/tx-mismatch/campaign.json`
carries them.

The nominal mismatch population on this DUT (TT / 25 °C / 3.3 V, seeds
10001–10400, resistor counts re-centred under DR-0006) passes 400 of 400
seeds within every TX-DC, TX-Z and TX-EDGE limit
([record](../sim/tx-mismatch/records/20270102-193812-ebbe6b8.md)). It
supersedes the earlier fixture's population, which completed 399 of 400 seeds
with 28 rise/fall matching failures and one simulator error
([per-seed reconciliation](../sim/tx-mismatch/records/20261220-040517-1c2a9a2-reconciliation.md));
the DUT and the fixture both changed in between, so the two populations are
not like-for-like.

The earlier [mismatch parameter check](../sim/tx-param-check/README.md)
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
specification (§§2.4–2.5, 27 °C). The bench reports the internal and
sequencing maxima (`st_int_max_v` and `st_seq_max_v`) without grading them.
Internal stress exceeds 3.3 V at the 3.6 V rail and can also exceed 3.3 V
at the nominal rail under mismatch. Row SUP stays open until the assembled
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

- **Mismatch, nominal condition.** With resistor counts re-centred under
  DR-0006, [all 400 seeds](../sim/rx-mismatch/records/20270102-190858-ebbe6b8.md)
  at TT / 25 °C / 3.3 V / 1.2 V passed every graded check, including
  RX-DIFF, suspend, current and the 3.3 V pad-coupled stress limit
  (`st_pad_max_v`). Both ungraded stress measurements exceeded 3.3 V.
  Stress during rail sequencing reached 3.60 V at every seed, and internal
  stress peaked at 3.30225 V at seed 10271. Row SUP remains open.
  The rising trip point is −17.5 to +5.5 mV and the falling effort −3.5 to
  +18.5 mV, so the worst magnitude needed for either decision is
  **18.5 mV** of the 200 mV allowed. Hysteresis is below 0.6 µV. Suspend
  current is at most 0.19 nA summed, active VDD33 current 73.5–100.3 µA,
  rise 3.9–4.9 ns and fall 5.3–6.5 ns.
- **Mismatch, binding condition.** The 400-seed population at SS / −40 °C /
  3.6 V / 1.32 V, resistor counts re-centred under DR-0006, is within every
  RX-DIFF, suspend and current limit at 400 of 400 (worst effort 33.5 mV
  falling); its record reads FAIL on `st_pad_max_v` alone, the 3.6 V-rail
  stress that point carries
  ([record](../sim/rx-mismatch/records/20270102-192331-ebbe6b8.md)).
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

- Bound the two TX-leaf terminal stresses that still exceed the rail and
  the pad: the shifted-enable gate overshoot (`XMN` / `XMP` at 4.5 V,
  XNC's gate and the other enable-driven devices with it) and the `mx`
  overshoot in sequencing (3.82 V against a 3.60 V pad). Both are
  characterised in the stress section with the fixes evaluated; neither has
  a demonstrated transistor-level fix (a clamp on `en_h` is untried as a
  circuit). `XNPD` bounds the steady released `XNC` drain-to-source voltage
  to the pad; the 3.612 V release transient and the brief `XNC` / `XNPD`
  overlap remain, and the netlist comment denying the overlap needs
  correcting with the next DUT change. The pad-facing
  3.6 V stresses stay failing SUP items until the assembled connector
  clamp path is qualified (TX-OFF, SUP and IF-PAD). Recovery after
  removing the pad stress is recorded; a faster return of `mx` to the
  rail is a design option, not a row.
- A low-side bias that splits the released-pad voltage between `XNC` and
  `XND`.
- A pad-facing receiver input that bounds the gate stress of a pad above
  VDD33: the pad-facing `sg13_hv` gates see the pad voltage itself (see the
  receiver stress section below).
- Finish the mismatch qualification at the four binding points resolved on
  the `86a9716a` grid, under #4: the 400-seed `binding-*` populations at all
  four points, and the parameter check with enabled draws at the remaining
  three, each at its own corner — TX-DC (FF / −40 °C / 3.6 V) and the two
  TX-EDGE points (SS / −40 °C / 3.6 V and FF / 125 °C / 3.6 V). The [TX-Z parameter check and two enabled draws](../sim/tx-param-check/README.md#tx-z-binding-point-on-dut-86a9716a)
  are complete and pass at SS / 125 °C / 3.0 V on this DUT, and so is the
  `nominal` TT / 25 °C / 3.3 V population with re-centred resistors (#64);
  the `binding-*` populations are what remains.
- Extracted-view repetition of the affected measurements once a layout exists.
- xschem sheets for the receiver subcircuits, and one shared copy of the
  LV-to-HV shifter once the TX and RX slices are integrated (the TX sheets
  are drawn and checked against `usb2_fs_tx.spice` by `design/netlist.py`).
- A pad-facing bound during rail sequencing with the pads above the local
  supply: the receiver relies on the integrator's pad-ring clamps there.
- RX-SE wake-transient cost. The revised fixture, qualified on the fleet
  (#73), takes 50 ps steps around each pad slew and returns to 2 ns during
  idle; at the nominal point it retains 7,015 rows and a fleet unit takes
  14.9–17.1 s. Once the fleet includes ngspice commit `8c9d6cb7a6`, coarser
  steps can be evaluated with the solver retrying from the last accepted
  solution.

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
after calibration is at most 0.76 % (0.52 % measured over the fifteen
dies). Over temperature the effective resistance moves +1.9 % at 125 °C and
−0.8 % at −40 °C from its 25 °C value; the envelope is ±5 %, and the
measured worst margin of 2.4 % is what remains of it there.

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

The bench writes the trim switches' gate drives with every sweep and reads
the setting actually reached back; a point whose reached code differs from
the intended one is refused, never graded, as the row requires ("the setting
actually reached by the implemented calibration"). The first grid did not
have this check and graded 24 of its 135 points one code low (see the
results).

### HV stress topology

The pad-facing `sg13_hv` devices are the main switch `XSW` and the five trim
switches; the other twenty are the four devices of each of the six level
shifters, which see no more than `vdd33` once the rails are up. The limits
are the 3.3 V maximum drain-source voltage `cornerMOShv.lib` quotes and the
gate limit of the process specification, which the PDK does not carry. The
model card in `sg13g2_moshv_parm.lib` also notes `VGS_MAX = VGD_MAX =
VDS_MAX = 3.0 V` for both HV devices; the results are read against both.

- **Enabled.** `XSW` is in triode with a few millivolts across it and
  |Vgs| = |Vgd| = VDD33. The trim switches that are on see the same gate
  drive. Against the 3.3 V drain-source figure this is inside the limit;
  against the model card's 3.0 V gate figure the switch is over it over the
  whole 3.0–3.6 V window, at nominal included.
- **Disabled with D+ low.** `XSW` is off and its drain falls to the pad
  through the resistor network, so it holds VDD33: 3.6 V at the top of the
  window. **This exceeds both figures at VDD33 above 3.0 V and is reported
  as a failure**, not bounded: a 3.3 V device on a 3.0–3.6 V rail cannot be
  spared by this topology, and the row forbids narrowing the window.
- **D+ at 3.6 V with VDD33 at 3.0 V.** The `XSW` drain-body junction is
  forward-biased through the resistor network and feeds current back into
  `vdd33`: the pad minus one diode drop across about 1.5 kΩ, so 80–240 µA
  over the grid at VDD33 = 3.0 V. The disabled branch sinks there; what it
  still sources is the main switch's subthreshold current at a 0 V pad,
  below 0.1 µA everywhere. Reported as back-power, not bounded.
- **Power-up and sequencing with a 3.6 V pad.** While `vdd33` is still low
  the same junction conducts through the network with almost the full pad
  voltage across it: about 2.1–2.6 mA into the rail. `rpu_en` is held low
  through reset (row IF-CTRL), so the block never drives the pad on its own
  during sequencing, but it cannot stop the diode, and while the rails
  collapse the level shifters' devices see up to about 4 V between
  terminals. The TX driver's `XPD` is the same path.

Row SUP stays open on this evidence, as it does for the TX and the receiver.

### Recorded results

Schematic level, IHP-Open-PDK 0.3.0, ngspice 47 on the batch fleet. Each
record states the `rsh_rppd` / `rsh_rhigh` sheet resistances read from the
installed `cornerRES.lib` (234 / 260 / 286 and 1020 / 1360 / 1700 Ω/□ at
`res_bcs` / `res_typ` / `res_wcs`; only `rppd` is used), the netlist
revision and a replay command. The records are append-only under
`sim/rpu-cal/records/` and `sim/rpu-attach/records/`; replay with
`python3 -m sg13g2.campaign attach` from `sim/`.

**Calibration** ([record](../sim/rpu-cal/records/20261224-171813-e8c7630.md),
15 dies). Codes are monotonic on every die (smallest step 20.8 µA, at ss /
`res_wcs`). The selected code is 16 on all five `res_typ` dies, 7 on all five
`res_bcs` dies and 25 on all five `res_wcs` dies: the resistor corner picks
the code, the MOS corner does not. The setting extremes bracket the envelope
as designed: code 0 measures 1624 Ω (`ff_res_bcs`) to 1977 Ω (`ss_res_wcs`),
code 31 1168 Ω to 1424 Ω. The `res_bcs` dies sit 7 codes above the bottom of
the range and the `res_wcs` dies 6 codes below the top. The record
reproduces the [first calibration](../sim/rpu-cal/records/20261224-133514-9c5072b.md)
value for value and adds the check that every code was the setting actually
reached.

**ATTACH over the 45-point grid at each resistor section**
([record](../sim/rpu-attach/records/20261224-172951-e8c7630.md), 135 points,
code held): **pass, 15 of 15 dies.** Every point reached its intended code.
The worst envelope margin over every D+ sweep is 2.381 % of the nominal
current (ss / `res_wcs`, 125 °C, 3.0 V, at D+ = 0 V); the best is 5.001 %
(ff, 25 °C, 3.6 V). The effective resistance from the sweeps spans 1480.1 Ω
(`ff_res_bcs`, −40 °C, 3.6 V) to 1536.6 Ω (`ss_res_wcs`, 125 °C, 3.0 V).
The margin is smallest at 125 °C, where the resistor has risen about 2 %
from its calibrated value, and every worst point lies on the
high-resistance side of the envelope. D+ reaches 2.0 V 0.390 to 0.569 µs
after `rpu_en` rises, into the 300 pF charge-check load (limit 2.5 µs; the
digital partition adds at most two 48 MHz cycles after `attach_req`), and
idles at 2.720 V (`ss_res_wcs`, 125 °C, 3.0 V) to 3.275 V (`ff_res_bcs`,
−40 °C, 3.6 V) into the 15 kΩ host pull-down.

*Why this record supersedes the first grid.* [20261224-140057](../sim/rpu-attach/records/20261224-140057-9c5072b.md)
decoded the trim code with `floor()` of a solved node voltage and simulated
24 of its 135 points one code below the calibrated one; its worst margin
(1.457 %) was read at code 24 on a die calibrated to 25. It is kept as
append-only evidence and not cited.

**Opposing rail extremes**, listed separately and additional to the grid:
(3.0 V, 1.32 V) ([record](../sim/rpu-attach/records/20261224-173427-7db060c.md),
45 points) and (3.6 V, 1.08 V) ([record](../sim/rpu-attach/records/20261224-173637-7db060c.md),
45 points), same codes held: **pass, 15 of 15 dies on each.** The envelope
margins equal those of the paired-rail points at the same VDD33 and
temperature (worst 2.381 % and 2.458 %, both ss / `res_wcs` at 125 °C): the
pull-up does not depend on the 1.2 V rail beyond the level shifters'
rail-to-rail gate drive. Over all 225 points the effective resistance spans
1480.1 Ω to 1536.6 Ω and the attach time 0.390 to 0.569 µs.

**Negative control** ([record](../sim/rpu-attach/records/20261224-174138-7db060c.md),
same bench, no calibration, every die forced to mid-code 16 at 25 °C and
3.3 V): **fail, 5 of 15 dies**, as it must. The five `res_bcs` dies are
outside the envelope on the high-current side (−5.75 % to −5.39 %, about
1353 Ω) and the five `res_wcs` dies on the low-current side (−4.16 % to
−3.91 %, about 1645 Ω); only the five `res_typ` dies, for which 16 is the
calibrated code, pass (4.67 % to 4.97 %). Uncalibrated, the same silicon
misses the envelope by 3.9 % to 5.8 % where the calibrated code leaves
2.4 % at its worst.

**Disabled state and stress.** With `rpu_en` low the branch stops sourcing
D+: at most 98 nA leaves D+ over the whole grid (`leak_off_source_max`,
`ff_res_bcs` at 125 °C with a 3.6 V rail and a 0 V pad), the main switch's
subthreshold current. What the disabled branch draws is larger: with a
3.6 V pad the main switch's drain-body junction is forward-biased through
the network and sinks up to 236 µA at VDD33 = 3.0 V (`ff_res_bcs`, 125 °C)
and 47 µA at 3.3 V, and nothing measurable at 3.6 V; that current is the
back-power into VDD33 (236.2 µA). During sequencing with a 3.6 V pad the
back-power peaks at 2.08–2.60 mA while `vdd33` is low.

Terminal stress, worst over the grid per device class and state:

| Devices | Enabled sweep | Disabled sweep | Sequencing |
|---|---|---|---|
| main switch `XSW` | 23 mV drain-source; \|Vgs\| = \|Vgd\| = VDD33 | VDD33 drain-source and gate-drain (3.60 V) | 3.68 V drain-source; 3.60 V gate |
| trim switches `XS4..XS0` | on: 58 mV drain-source; off: VDD33 drain-source (3.59 V); \|Vgs\| = \|Vgd\| = VDD33 | 57 mV drain-source; VDD33 gate and gate-drain | 3.59 V drain-source; 3.68 V gate; 3.67 V gate-drain |
| level shifters (24 devices) | VDD33 between any two terminals | VDD33 between any two terminals | 3.995 V drain-source and gate-source; 3.74 V gate-drain |

Against the 3.3 V drain-source figure of `cornerMOShv.lib`, every device
that holds VDD33 is **over it at VDD33 above 3.3 V**, in every steady state,
and the sequencing stresses are over it at every VDD33: like every
`sg13_hv` device on that rail. Against the model card's 3.0 V gate figure,
the enabled switch's |Vgs| = |Vgd| = VDD33 is **over it at all 135 points**,
nominal included. These are recorded as failures against those figures, not
bounded; the process specification's gate limit is not in the PDK.

**Capacitance and control current.** The block adds 581–595 fF (about
0.59 pF) at its D+ pin when released and 193–314 fF when attached at idle J,
at 1 MHz; at 100 MHz 429–449 fF released and 174–198 fF attached. Most of it
is the `rppd` parasitic of the 0.0016 mm² trim network, and it counts against
RX-CAP. With attach enabled the control circuitry draws at most 15 nA from
VDD33 and 67 nA from VDD over the grid (`i_static_dc`, `ivdd_static_dc`,
worst at 125 °C), separately from the 183–220 µA pull-up branch current
into the 15 kΩ host pull-down.

### Open items

- The mismatch populations of the "Mismatch" paragraph (400 seeds at TT /
  25 °C / nominal and 400 at the binding corner, with calibration per seed)
  are not run yet; row ATTACH stays unmet until they are (#52). The flow is
  in place ([`sim/rpu-mismatch`](../sim/rpu-mismatch/README.md)); the fleet
  had no capacity to run it. The PDK's `rppd` mismatch draws are centred one
  standard deviation high (#60). The `rppd`
  mismatch model draws `rsh` independently per instance (`smm_rsh` 1.5 %),
  so the binary ratios of the trim branches move by about ±1 % per die;
  monotonicity needs the MSB branch within 3.2 % of the sum of the lower
  branches, which leaves margin but should be confirmed by the population.
- A topology that bounds the disabled-state drain-source stress of `XSW`
  at VDD33 above 3.3 V (for example a switch that rests with both terminals
  at the rail), the 0.59 pF the released network adds at D+, and the cost of
  the 0.0016 mm² of `rppd`.
- xschem sheets and the extracted-view repetition once a layout exists.


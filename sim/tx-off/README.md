# tx-off — TX-OFF and released-state terminal stress

The bench grades the released transmitter’s incremental input impedance
against the 300 kΩ limit. Leakage, net rail current and terminal voltage
are reported for TX-OFF and SUP. After the pads have been held at 3.6 V
through sequencing the applied stress is removed and the released driver
is seen to recover (`rec_*`). The assembled clamp path remains open.

## Fixture and stimulus

Terminations removed. Each pad is forced by an ideal source, swept 0 to
3.6 V in 0.1 V steps, with `tx_en` = 0 throughout. VDD follows the
mandated pairing from VDD33 unless `vdd_lv_ovr` names an opposing rail
extreme (`--lv-rails`), which the additional-corner records use. The data pins are at
(1,1) for the D+ sweep and (0,0) for the D− sweep. The bench restores
(1,1) for both transients. In the first, both pads stay at 3.6 V while
VDD33 and VDD ramp from zero (100 to 900 ns). The mandated grid includes
VDD33 = 3.0 V, which is the "3.6 V released pad with a 3.0 V local supply"
case. The first transient stops at 1.0 µs and supplies all sequencing
metrics. The second runs to 3.0 µs. With both rails up and `tx_en` low,
each forced pad ramps from 3.6 V at 1.0 µs to VDD33 at 1.05 µs so the
bench can measure recovery.

## Metrics

| Metric | Definition |
|---|---|
| `leak_*_3v6` | current into the driver at a 3.6 V pad; no pull-up is fitted, so this is the driver alone |
| `rin_*` | minimum incremental impedance across all 36 adjacent 0.1 V intervals (must exceed 300 kΩ). `rin_*_above_rail` also reports the 3.4–3.6 V secant |
| `i33_off_*`, `ivdd_off_*` | rail currents supplied at a 3.6 V pad |
| `backpower_*_3v6` | net current into the VDD33 source with one pad forced to 3.6 V, including the TX bias load |
| `st_<pad>_<device>_<term>_min/max` | signed VDS, VGS and VGD extrema in the pad sweep on that line, for the output stack, high side and pad-domain controls |
| `st_det_<device>_<term>_min/max` | signed extrema of the shared supply detector, taken over both forced-pad DC sweeps |
| `seq_st_*` | the same terminal extrema over the first 1.0 µs, including one set per shared detector device |
| `seq_leak_<pad>_min/max` | signed extrema over the first 1.0 µs, positive into the DUT, negative out of the pad |
| `seq_backpower_33_min/max` | signed extrema of the net VDD33 source current over the first 1.0 µs, positive into the rail, negative when it supplies the circuit |
| `seq_backpower_vdd_max` | largest net VDD source current over the first 1.0 µs |
| `rec_leak_*_start/end` | signed current into the driver at each pad at 1.06 µs (just after the pad reaches VDD33) and at 2.99 µs, positive into the DUT |
| `rec_mx_excess_*`, `rec_wp_excess_*`, `rec_gp_excess_*` | the pad-domain rail `mx`, the XPD well `wp` and the XPD gate `gp` as excess over VDD33, start and end |
| `rec_enp_err_*` | each driver's own `enp` relative to VDD33, start and end |
| `rec_i33_start/end` | net VDD33 source current at the start and end of the recovery window |

The recovery metrics are report-only: row TX-OFF asks to check recovery
after the applied stresses but sets no bound. A pad that is not back at
VDD33 inside the window is a failed point, not a reading.

Replay: `python3 -m sg13g2.campaign run tx-off` from `sim/`. The
opposing rail extremes and the PDK resistor corners are separate subset
records: `--lv-rails 3.0:1.32,3.6:1.08` and `--corners <die>_res_<bcs|wcs>`
with `--subset-reason`. The per-device terminal-stress table in
`design/README.md` is regenerated from the grid logs with
`python3 -m sg13g2.tx_stress --drive <line-drive bundles> --off <tx-off bundles>`
from `sim/`. Records: `records/`.

## Grid records with the `XNC` gate buffer and supply detector (`688824b8`)

All three TX-OFF grids ran on the fleet and pass at every point with the
same fixture as before. Their buffer and detector sequencing measurements
are valid. In these three records the D− buffer and shared detector DC
stress expressions read the sequencing transient. The table in
`design/README.md` marks those five DC entries incomplete pending the
paired-rail, opposing-rail and resistor-corner reruns.

- [`20261228-205658-d7a5cee`](records/20261228-205658-d7a5cee.md): the
  45-point grid. Incremental impedance 868 kΩ (FF / 125 °C / 3.6 V) to
  3.10 MΩ against 300 kΩ; at a powered 3.6 V pad at most 102 nA into the
  DUT; net VDD33 source current −151 to −230 µA (`XDEP` adds up to 5 µA).
  Supersedes `20261228-160955-081697c`.
- [`20261228-210329-d7a5cee`](records/20261228-210329-d7a5cee.md): opposing
  rail pairs, 45 points; least impedance 868 kΩ. Supersedes
  `20261228-161423-081697c`.
- [`20261228-211156-d7a5cee`](records/20261228-211156-d7a5cee.md): resistor
  corners, 90 points; least impedance 745 kΩ, sequencing pad current
  −1.272 µA to +113 nA. Supersedes `20261228-161817-081697c`.

The [corrected single-point replay](records/20261229-024607-50c7823.md)
at SS / −40 °C / (3.0, 1.08) V passes TX-OFF. On this host the old and
corrected decks produced byte-identical D+ and D− sweep, sequencing and
recovery waveforms. With the corrected probes the D− `XCBP` signed VDS
maximum is −3.000 V in the DC sweep and approximately 0 V during sequencing.
The shared `XDPD` VGS maximum is 3.421 mV over the two DC sweeps and
1.635 V during sequencing.

Sequencing differs from `86a9716a` at SS / −40 °C on the paired and
opposing grids, and these figures are not graded:

- The transient's initial operating point (rails at 0 V, pads forced to
  3.6 V) reports 12.4 µA into each pad and 28.8 µA into VDD33. It is gone
  1.3 ns later with no source having moved, and a 100 ms unpowered replay
  settles at the previous netlist's values. See "Initial-point excursion"
  in `design/README.md`.
- The largest current out of a pad during the ramp is 2.44 µA (1.32 µA
  before), a 4 ns pulse near VDD = 0.46 V.

The recovery readings are unchanged: `mx` and `enp` are 0.098–0.432 V above
VDD33 at 1.06 µs and 0.027–0.286 V above it at 2.99 µs.

## Grid records on the released midpoint pull-down (`86a9716a`)

The DUT gained `XNPD`, which holds the low-side stack midpoint at `vss`
while the TX is released (`design/README.md`). All three TX-OFF grids ran
on the fleet from `081697c` and pass at every point with the same
fixture as the `0582082` grids (sequencing to 1.0 µs, then each pad
returned to VDD33 and the released driver watched to 3.0 µs); the
manifests additionally record the `XNPD` terminals.

- The 45-point grid passes. Incremental impedance 868 kΩ (FF / 125 °C / 3.6 V) to
  3.10 MΩ (TT / 25 °C / 3.0 V) against 300 kΩ. At a powered 3.6 V pad the
  largest current into the DUT is 102 nA (FF / 125 °C / 3.0 V); the net
  VDD33 source current is −149 to −225 µA (the rail supplies its ramp-bias
  load; nothing is back-powered into it). During sequencing the signed
  current into each pad ranges from −1.320 µA to +113 nA and the net VDD33
  source current from −229 µA to +174 nA. The released `XNC` drain-to-source
  voltage is 3.600 V on every unit of the pad sweep (0.000 V on `XND`) and
  3.601 V in sequencing; the sequencing `mx` peak is unchanged at 3.820 V.
  [Record `20261228-160955-081697c`](records/20261228-160955-081697c.md).
  Supersedes `20261228-124350-0582082`.
- All 45 points pass with the opposing rail pairs (3.0, 1.32) and
  (3.6, 1.08) V. The least impedance is 868 kΩ, and sequencing pad
  current ranges from −1.356 µA to +113 nA.
  [Record `20261228-161423-081697c`](records/20261228-161423-081697c.md).
  Supersedes `20261228-124352-0582082`.
- All 90 points pass at PDK resistor corners `res_bcs` and `res_wcs`.
  The least impedance is 745 kΩ (FF / `res_bcs` / 125 °C / 3.6 V).
  Sequencing pad current ranges from −1.319 µA to +113 nA. At a 3.6 V
  pad, VDD33 supplies 138–246 µA.
  [Record `20261228-161817-081697c`](records/20261228-161817-081697c.md).
  Supersedes `20261228-124652-0582082`.

The recovery readings repeat the `0582082` grids: `mx`, the XPD gate and
well and `enp` on both drivers are 0.098–0.432 V above VDD33 at 1.06 µs
and 0.027–0.311 V above it at 2.99 µs, and current from the driver into
each pad reaches 193 nA at 1.06 µs and 43 nA at 2.99 µs. The directly
probed D− `enp` now has grid coverage (`rec_enp_err_m_*` equals the D+
reading on every unit).

## Grid records on the revised slew bias (`436e59d3`)

All three TX-OFF grids from `d153ac8` pass at every point. They supply
the sweep and sequencing evidence for the revised TX. Their transients
stop at 1.0 µs with both pads still at 3.6 V.

- The 45-point grid passes. Incremental
  impedance 883 kΩ (FF / 125 °C / 3.6 V) to 3.10 MΩ (TT / 25 °C / 3.0 V)
  against 300 kΩ. At a powered 3.6 V pad the largest current into the DUT
  is 65.9 nA (FF / 125 °C / 3.0 V); the net VDD33 source current is
  −149 to −225 µA (the rail supplies its ramp-bias load; nothing is
  back-powered into it). During sequencing the signed current into each
  pad ranges from −1.317 µA to +98.2 nA and the net VDD33 source current
  from −229 µA to +174 nA, the positive peak before either supply rises.
  [Record `20261228-122406-d153ac8`](records/20261228-122406-d153ac8.md)
- All 45 points pass with the opposing rail pairs (3.0, 1.32) and
  (3.6, 1.08) V. The least impedance is 883 kΩ, and sequencing pad
  current ranges from −1.372 µA to +98.2 nA.
  [Record `20261228-122714-d153ac8`](records/20261228-122714-d153ac8.md)
- All 90 points pass at PDK resistor corners `res_bcs` and `res_wcs`.
  The least impedance is 755 kΩ (FF / `res_bcs` / 125 °C / 3.6 V).
  Sequencing pad current ranges from −1.318 µA to +98.2 nA. At a 3.6 V
  pad, VDD33 supplies 138–246 µA.
  [Record `20261228-123024-d153ac8`](records/20261228-123024-d153ac8.md)

**Recovery.** The three grids from `0582082` provide the pad and supply
currents, `mx`, `wp` and `gp` on both drivers, and the D+ `enp` reading.
Their `seq_st_*` extrema extend to
3.0 µs and their `rec_enp_err_m_*` values repeat the D+ measurements.
[Paired rails](records/20261228-124350-0582082.md),
[opposing rails](records/20261228-124352-0582082.md) and
[resistor corners](records/20261228-124652-0582082.md).

When the forced pads return to VDD33 the pad-domain rail
`mx`, the XPD gate and well and the measured D+ `enp` are still above
VDD33: by 0.10 V at FF / 125 °C / 3.6 V and 0.43 V at SS / −40 °C / 3.0 V
at 1.06 µs, decaying to 0.03 V and 0.29 V by 2.99 µs. `mx` rises above
the held pad while VDD33 ramps and, once the pad is back at VDD33, has
only the subthreshold currents of `XMX1` and `XMX2B` to return it to the
rail. At the paired rails, current from the driver into each pad reaches
174 nA at 1.06 µs and 35 nA at 2.99 µs. At the resistor corners those
figures are 193 nA and 40 nA. VDD33 continues to supply the bias load.
Enabling the transmitter ties `mx` to VDD33 through `XMX2`.

The corrected replay at SS / −40 °C / 3.0 V passes TX-OFF and reproduces
all 156 sequencing stress extrema from the 1.0 µs fleet run within 1 µV.
The D+ and D− `enp`
probes each read 0.432 V above VDD33 at 1.06 µs and 0.286 V at 2.99 µs.
Grid coverage for the directly probed D− `enp` remains pending.
[Corrected replay](records/20261228-133228-af538e1.md)

## Earlier grid records

- `20261228-081949-922a212`: the 45-point grid on `e608f56d`, pass; least
  incremental impedance 883 kΩ (FF / 125 °C / 3.6 V), released-pad current
  at most 65.9 nA into the DUT at a powered 3.6 V pad. Sequencing pad
  current ranged from −1.317 µA to +98.2 nA per pad. The net VDD33
  current ranged from −236.9 µA to +173.8 nA during sequencing. Supersedes the
  failing `20261220-074211-87e9c04` on the previous high side.
- `20261228-082543-922a212`: opposing rail extremes (3.0, 1.32) and
  (3.6, 1.08) V, 45 points, pass.
- `20261228-083018-922a212`: PDK resistor corners `res_bcs` / `res_wcs`,
  90 points, pass; least impedance 755 kΩ.

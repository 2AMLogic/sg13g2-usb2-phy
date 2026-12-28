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
(1,1) for the transient, which holds both pads at 3.6 V while VDD33 and
VDD ramp from zero (100 to 900 ns). The mandated grid includes
VDD33 = 3.0 V, which is the "3.6 V released pad with a 3.0 V local supply"
case. At 1.0 µs, with both rails up and `tx_en` still low, each forced pad
ramps from 3.6 V back to VDD33 by 1.05 µs and the transient runs on to
3.0 µs: the applied pad stress is removed and the released driver recovers.
The sequencing extrema keep their 0 to 1.0 µs window.

## Metrics

| Metric | Definition |
|---|---|
| `leak_*_3v6` | current into the driver at a 3.6 V pad; no pull-up is fitted, so this is the driver alone |
| `rin_*` | minimum incremental impedance across all 36 adjacent 0.1 V intervals (must exceed 300 kΩ). `rin_*_above_rail` also reports the 3.4–3.6 V secant |
| `i33_off_*`, `ivdd_off_*` | rail currents supplied at a 3.6 V pad |
| `backpower_*_3v6` | net current into the VDD33 source with one pad forced to 3.6 V, including the TX bias load |
| `st_<pad>_<device>_<term>_min/max` | signed VDS, VGS and VGD extrema in the pad sweep on that line, for the output stack, high side and pad-domain controls |
| `seq_st_*` | the same extrema on each line during supply sequencing |
| `seq_leak_<pad>_min/max` | signed extrema over the entire trace, positive into the DUT, negative out of the pad |
| `seq_backpower_33_min/max` | signed extrema of the net VDD33 source current over the first 1.0 µs, positive into the rail, negative when it supplies the circuit |
| `seq_backpower_vdd_max` | largest net VDD source current over the first 1.0 µs |
| `rec_leak_*_start/end` | signed current into the driver at each pad at 1.06 µs (just after the pad reaches VDD33) and at 2.99 µs, positive into the DUT |
| `rec_mx_excess_*`, `rec_wp_excess_*`, `rec_gp_excess_*` | the pad-domain rail `mx`, the XPD well `wp` and the XPD gate `gp` as excess over VDD33, start and end |
| `rec_enp_err_*` | the copied enable `enp` against VDD33, start and end |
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

## Grid records on the revised slew bias (`436e59d3`)

All three ran on the fleet from `0582082` on the same DUT with the bench
that removes the pad stress at 1.0 µs, and pass at every point. They
supersede the `922a212` records on `e608f56d`, the three `21851b1`
single-deck replays (883 kΩ at FF / 125 °C / 3.6 V, 893 kΩ at
FF / 125 °C / 3.0 V, [FF, 3.6 V](records/20261228-093605-21851b1.md),
[FF, 3.0 V](records/20261228-093736-21851b1.md),
[SS, 3.6 V](records/20261228-093354-21851b1.md)) and the same-grid
records `20261228-122406-d153ac8`, `20261228-122714-d153ac8` and
`20261228-123024-d153ac8`, which were taken before the recovery phase
existed and agree with these on every sequencing and sweep metric.

- `20261228-124350-0582082`: the 45-point grid, pass. Incremental
  impedance 883 kΩ (FF / 125 °C / 3.6 V) to 3.10 MΩ (TT / 25 °C / 3.0 V)
  against 300 kΩ. At a powered 3.6 V pad the largest current into the DUT
  is 65.9 nA (FF / 125 °C / 3.0 V); the net VDD33 source current is
  −149 to −225 µA (the rail supplies its ramp-bias load; nothing is
  back-powered into it). During sequencing the signed current into each
  pad ranges from −1.317 µA to +98.2 nA and the net VDD33 source current
  from −229 µA to +174 nA, the positive peak before either supply rises.
- `20261228-124352-0582082`: opposing rail extremes (3.0, 1.32) and
  (3.6, 1.08) V, 45 points, pass; the same least impedance, sequencing pad
  current −1.372 µA to +98.2 nA.
- `20261228-124652-0582082`: PDK resistor corners `res_bcs` / `res_wcs`,
  90 points, pass; least impedance 755 kΩ (FF / `res_bcs` / 125 °C / 3.6 V),
  sequencing pad current −1.318 µA to +98.2 nA, VDD33 at a 3.6 V pad
  supplying 138–246 µA.

**Recovery.** When the forced pads return to VDD33 the pad-domain rail
`mx`, the XPD gate and well and the copied enable `enp` are still above
VDD33: by 0.10 V at FF / 125 °C / 3.6 V and 0.43 V at SS / −40 °C / 3.0 V
at 1.06 µs, decaying to 0.03 V and 0.29 V by 2.99 µs. `mx` rises above
the held pad while VDD33 ramps and, once the pad is back at VDD33, has
only the subthreshold currents of `XMX1` / `XMX2B` to return it to the
rail, so the tail is slow. Over the window each pad sources at most
174 nA into the driver (SF / 125 °C / 3.0 V, 193 nA at the resistor
corners) and at most
35 nA at the end; the VDD33 source current does not move (148–225 µA
throughout, the bias load). Enabling the transmitter ties `mx` to VDD33
through `XMX2`, so the tail ends at the next enable. The released
current stays below 0.2 µA per pad, far under the 300 kΩ row, but the
tail is reported as a finding, not bounded by a row.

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

# tx-off — TX-OFF and released-state terminal stress

The bench grades the released transmitter’s incremental input impedance
against the 300 kΩ limit. Leakage, net rail current and terminal voltage
are reported for TX-OFF and SUP. Both pads remain forced at the end of
sequencing. Post-stress recovery and the assembled clamp path remain open.

## Fixture and stimulus

Terminations removed. Each pad is forced by an ideal source, swept 0 to
3.6 V in 0.1 V steps, with `tx_en` = 0 throughout. VDD follows the
mandated pairing from VDD33 unless `vdd_lv_ovr` names an opposing rail
extreme (`--lv-rails`), which the additional-corner records use. The data pins are at
(1,1) for the D+ sweep and (0,0) for the D− sweep. The bench restores
(1,1) for the transient, which holds both pads at 3.6 V while VDD33 and
VDD ramp from zero (100 to 900 ns). The mandated grid includes
VDD33 = 3.0 V, which is the "3.6 V released pad with a 3.0 V local supply"
case.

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
| `seq_backpower_33_min/max` | signed extrema of the net VDD33 source current, positive into the rail, negative when it supplies the circuit |

Replay: `python3 -m sg13g2.campaign run tx-off` from `sim/`. The
opposing rail extremes and the PDK resistor corners are separate subset
records: `--lv-rails 3.0:1.32,3.6:1.08` and `--corners <die>_res_<bcs|wcs>`
with `--subset-reason`. Records: `records/`.

## Targeted replays on the revised slew bias

On `436e59d3`, the incremental impedance is 883 kΩ at FF / 125 °C /
3.6 V and 893 kΩ at FF / 125 °C / 3.0 V. At the latter point the 3.6 V
pad draws 65.9 nA. Across those two FF replays and SS / −40 °C / 3.6 V,
sequencing current per pad ranges from −1.317 µA to +98.2 nA. The
largest outward current occurs 538.5 ns into the SS ramp. At FF, both
pads held at 3.6 V return a net 174 nA to VDD33 before either supply
rises. Full-grid impedance and stress on the revised DUT await fleet runs.
[FF, 3.6 V](records/20261228-093605-21851b1.md),
[FF, 3.0 V](records/20261228-093736-21851b1.md) and
[SS, 3.6 V](records/20261228-093354-21851b1.md).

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

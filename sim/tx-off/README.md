# tx-off — TX-OFF and released-state terminal stress

Circuit: `design/usb2_fs_tx.spice` at the schematic level. Row graded:
TX-OFF (input impedance > 300 kΩ per pad with terminations removed). Rows
SUP and TX-OFF ask for recorded evidence rather than a pass on this bench:
per-device terminal stress in disable and sequencing, leakage, rail
currents and back-power.

## Fixture and stimulus

Terminations removed. Each pad is forced by an ideal source, swept 0 to
3.6 V in 0.1 V steps, with `tx_en` = 0 throughout. The data pins are at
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
| `backpower_*_3v6` | current driven back into VDD33 from the pad at 3.6 V (the `XPD` drain-body junction) |
| `st_*` | terminal stress extremes of each output device over the pad sweep |
| `seq_leak_p_max`, `seq_leak_m_max` | peak signed current into each pad over the transient, in amperes |
| `seq_st_*`, `seq_*` | the same extremes and currents over the rail-sequencing transient |

Replay: `python3 -m sg13g2.campaign run tx-off` from `sim/`. Records:
`records/`.

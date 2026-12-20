# tx-line-drive — TX-DC, TX-Z, TX-EDGE and drive-state terminal stress

Circuit: `design/usb2_fs_tx.spice` at the schematic level. Rows graded:
TX-DC (V_OH, V_OL and the table-note loads), TX-Z (28–44 Ω per line, both
driven states), TX-EDGE (10–90 % edges into 50 pF per line, rise/fall match,
D+/D− crossover, monotonicity).

## Fixture

Per line: 50 pF to ground and a 15 kΩ pull-down to ground (the host
termination). D+ also carries the 1.5 kΩ pull-up to 3.6 V, so V_OL on D+ is
measured against it. A second transient repeats the stimulus with the
Table 7-7 note loads (14.25 kΩ to ground, 1.425 kΩ to 3.6 V).

## Stimulus

`tx_en` rises at 20 ns; then J (20–150 ns), K (150–300), J (300–450), SE0
(450–560), J (560–670), K (670–783), SE0 (783–900), K (900–1000) and released
from 1000 ns. That gives every pad edge into and out of SE0 and two J→K plus
one K→J differential transitions.

## Metrics

| Metric | Definition |
|---|---|
| `voh_*`, `vol_*` | median pad level over the 20 ns before each state's end; `*_note` from the table-note transient |
| `z_hi_*`, `z_lo_*` | least-squares dV/dI of a forced pad-current sweep, 0 to 8 mA loading a driven-high line and 0 to −8 mA injected into a driven-low line, 0.5 mA steps |
| `t_<line>_<transition>` | 10–90 % of the settled swing, linear interpolation, `wrdata` at 0.25 ns |
| `rf_ratio_*_min/max` | every rise/fall pair of one line; 0.90–1.11 (Table 7-9 ratio) |
| `xc_*` | voltage where D+ and D− cross on a differential transition |
| `reversal_frac_max` | largest step against the edge direction between the 10 % and 90 % crossings, as a fraction of the swing |
| `st_<device>_<term>_min/max` | terminal stress (V_DS, V_GS, V_GD) extremes of each output device over the transient, including the released tail |

Replay: `python3 -m sg13g2.campaign run tx-line-drive` from `sim/` (see
`sim/README.md`). Records: `records/`.

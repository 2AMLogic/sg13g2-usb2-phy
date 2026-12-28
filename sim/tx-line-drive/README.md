# tx-line-drive — TX-DC, TX-Z, TX-EDGE and drive-state terminal stress

Circuit: `design/usb2_fs_tx.spice` at the schematic level. Rows graded:
TX-DC (V_OH, V_OL and the table-note loads), TX-Z (28–44 Ω per line, both
driven states), TX-EDGE (10–90 % edges into 50 pF per line, rise/fall match,
D+/D− crossover, monotonicity).

## Fixture

For TX-DC, each pad sees only the load for its driven state. Four operating
points cover J and K with the nominal loads (15 kΩ to ground when high,
1.5 kΩ to 3.6 V when low) and the table-note loads (14.25 kΩ and 1.425 kΩ).
The load controls are zero during the four TX-Z current sweeps. The TX-EDGE
transient has 50 pF and 15 kΩ to ground on each pad and the 1.5 kΩ D+ pull-up.

## Stimulus

`tx_en` rises at 20 ns; then J (20–150 ns), K (150–300), J (300–450), SE0
(450–560), J (560–670), K (670–783), SE0 (783–900), K (900–1000) and released
from 1000 ns. That gives every pad edge into and out of SE0 and two J→K plus
one K→J differential transitions.

## Metrics

| Metric | Definition |
|---|---|
| `voh_*`, `vol_*` | operating-point voltage under the state-dependent load, including a separate `*_note` reading |
| `z_hi_*`, `z_lo_*` | fitted output impedance from zero to 8 mA on each isolated pad |
| `iv_hi_*_excess`, `iv_lo_*_excess` | worst signed fractional excess outside the USB 2.0 Fig. 7-4 envelope, normalized to the unloaded swing on that pad. A positive value fails. The comparison interpolates the 0.25 mA steps at the envelope knees and ends at 30% of unloaded swing or 10.71 mA/V |
| `t_<line>_<transition>` | 10–90 % of the settled swing, linear interpolation, `wrdata` at 0.25 ns |
| `state_high_min`, `state_low_max` | lowest high and highest low across both pads in the eight driven plateaus (median over a 20 ns settled window). Highs must reach 2.8 V and lows must be at or below 0.3 V. Each named edge must also move in its expected direction. |
| `rf_ratio_*_min/max` | every rise/fall pair of one line; 0.90–1.11 (Table 7-9 ratio) |
| `xc_*` | voltage where D+ and D− cross on a differential transition |
| `reversal_frac_max` | largest excursion from a preceding extremum against the edge direction between the 10 % and 90 % crossings, as a fraction of the swing. Any positive value fails. |
| `st_<device>_<term>_min/max` | terminal stress (V_DS, V_GS, V_GD) extremes of each output device over the transient, including the released tail |

Replay: `python3 -m sg13g2.campaign run tx-line-drive` from `sim/` (see
`sim/README.md`). The opposing rail extremes (VDD33, VDD) = (3.0, 1.32)
and (3.6, 1.08) V and the PDK resistor corners are separate subset
records of the same bench: `--lv-rails 3.0:1.32,3.6:1.08` and
`--corners <die>_res_<bcs|wcs>` with `--subset-reason`. VDD follows the
mandated pairing from VDD33 unless `vdd_lv_ovr` names one of those rails.
Records: `records/`.

## Records

- `20261228-082116-922a212`: the 45-point grid on `e608f56d`, pass; edges
  5.951–7.754 ns, rise/fall 0.926–1.109, crossovers 1.316–1.823 V. The
  binding grid for the mismatch populations. Supersedes
  `20261228-034913-1294caf`.
- `20261228-082316-922a212`: opposing rail extremes (3.0, 1.32) and
  (3.6, 1.08) V, 45 points, fail at one: SS / −40 °C / (3.0, 1.32) V,
  J→K crossover 1.277 V against the 1.3 V floor (previous netlist
  1.284–1.287 V).
- `20261228-082738-922a212`: PDK resistor corners `res_bcs` / `res_wcs`,
  90 points; TX-DC and TX-Z pass (31.0–42.6 Ω), the rise/fall match fails
  at 12 points (0.881–1.128) with the `rhigh` ramp-bias corners.

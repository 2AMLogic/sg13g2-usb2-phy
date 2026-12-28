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
| `st_<device>_<term>_min/max` | terminal stress (V_DS, V_GS, V_GD) signed extremes on both copies of the output devices and pad-domain controls over the transient, including the released tail |

Replay: `python3 -m sg13g2.campaign run tx-line-drive` from `sim/` (see
`sim/README.md`). The opposing rail extremes (VDD33, VDD) = (3.0, 1.32)
and (3.6, 1.08) V and the PDK resistor corners are separate subset
records of the same bench: `--lv-rails 3.0:1.32,3.6:1.08` and
`--corners <die>_res_<bcs|wcs>` with `--subset-reason`. VDD follows the
mandated pairing from VDD33 unless `vdd_lv_ovr` names one of those rails.
Records: `records/`.

## Resistor-corner regression

The table gives the largest D+ rise/fall ratio at the four SS / `res_bcs`
points identified in review. The upper limit is 1.1111. All line-drive
checks passed in each single-deck replay of the revised DUT (`436e59d3`).
The earlier two columns refer to netlists `15f57f96` and `e608f56d`.

| Temperature | VDD33 | Before the pad rail | First pad rail | Revised slew bias |
|---|---|---:|---:|---:|
| −40 °C | 3.0 V | 1.09557 | 1.11168 | [1.09399](records/20261228-093544-21851b1.md) |
| −40 °C | 3.3 V | 1.09875 | 1.11677 | [1.09893](records/20261228-093508-21851b1.md) |
| −40 °C | 3.6 V | 1.10579 | 1.12371 | [1.10629](records/20261228-093354-21851b1.md) |
| 25 °C | 3.0 V | 1.10820 | 1.12174 | [1.07352](records/20261228-093529-21851b1.md) |

At the opposite resistor extreme, FF / `res_wcs` / −40 °C / 3.6 V,
the minimum D+ ratio is 0.93279 against the 0.900 floor. The opposing-rail
SS / −40 °C / (3.0, 1.32) V J→K crossover is 1.375 V. Full paired,
opposing-rail and resistor-corner grids on this DUT remain pending.
[FF ratio](records/20261228-093611-21851b1.md) and
[opposing-rail crossover](records/20261228-093701-21851b1.md).

## Earlier grid records

- `20261228-082116-922a212`: the 45-point grid on `e608f56d`, pass; edges
  5.951–7.754 ns, rise/fall 0.926–1.109, crossovers 1.316–1.823 V. The
  binding grid for that frozen DUT and fixture. Supersedes
  `20261228-034913-1294caf`.
- `20261228-082316-922a212`: opposing rail extremes (3.0, 1.32) and
  (3.6, 1.08) V, 45 points, fail at one: SS / −40 °C / (3.0, 1.32) V,
  J→K crossover 1.277 V against the 1.3 V floor (previous netlist
  1.284–1.287 V).
- `20261228-082738-922a212`: PDK resistor corners `res_bcs` / `res_wcs`,
  90 points; TX-DC and TX-Z pass (31.0–42.6 Ω), the rise/fall match fails
  12 checks across 10 points (0.881–1.128) with the `rhigh` ramp-bias corners.

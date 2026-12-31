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
The fragment ends with `.nodeset v(xdut.vbp)='vdd_val-1.6' v(xdut.vbn)=1.2`,
first guesses for the two ramp-bias diodes without which the transient at
TT / 125 °C / 3.0 V found no operating point (see the grid records below).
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
SS / −40 °C / (3.0, 1.32) V J→K crossover is 1.375 V.
[FF ratio](records/20261228-093611-21851b1.md) and
[opposing-rail crossover](records/20261228-093701-21851b1.md).
The grids below supersede these single-deck replays.

## Grid records with the `XNC` gate buffer and supply detector (`688824b8`)

`XNC`'s gate is now driven by its own inverter from `nen`, `XNB5` went from
1.02 to 0.98 µm, and a supply detector holds the enable off while VDD is
absent (`design/README.md`). The paired, opposing-rail and resistor-corner
grids ran on the fleet and pass at every point. The manifest also records the new devices' terminals and the
`en_h` and `voff` node extrema.

- [`20261228-205654-d7a5cee`](records/20261228-205654-d7a5cee.md): the
  45-point grid. V_OH 2.992–3.592 V, V_OL 0.077–0.091 V (0.095 V under the
  table-note loads), 32.8–40.6 Ω, every normalized I–V trace inside the
  Fig. 7-4 envelope (worst excess −0.066), edges 5.494–7.652 ns, rise/fall
  0.941–1.085 on D+ and 0.954–1.084 on D−, crossovers 1.397–1.896 V, zero
  reversal. Supersedes `20261228-160649-081697c` and is the binding grid for
  the mismatch populations (`sim/tx-mismatch/README.md`).
- [`20261229-005243-8cd427a`](records/20261229-005243-8cd427a.md): opposing
  rail extremes (3.0, 1.32) and (3.6, 1.08) V, 45 points. V_OH 2.992–3.592 V,
  V_OL 0.077–0.091 V (0.095 V under the table-note loads), 32.8–40.6 Ω, worst
  I–V excess −0.066, edges 5.489–7.655 ns, rise/fall 0.941–1.087 on D+ and
  0.955–1.090 on D−, crossovers 1.345–1.957 V (43 mV under the 2.0 V bound at
  SF / 125 °C / (3.6, 1.08) V), zero reversal. Supersedes
  `20261228-161423-081697c`.
- [`20261228-211510-d7a5cee`](records/20261228-211510-d7a5cee.md): PDK
  resistor corners `res_bcs` / `res_wcs`, 90 points; 30.9–42.6 Ω, V_OL at
  most 0.1003 V under the note loads, edges 5.205–7.962 ns, rise/fall
  0.919–1.105, crossovers 1.392–1.908 V. Supersedes
  `20261228-161817-081697c`.

Two earlier candidates of this change have records and are not the current
design:

- `c08c994` (`XNB5` at 1.02 µm): the paired and resistor grids pass; the
  opposing rails **fail** at SF / 125 °C / (3.6, 1.08) V, K→J crossover
  2.007 V against 2.0 V ([record](records/20261228-195937-c08c994.md)).
- `b985553` (buffer without the supply detector): all three grids pass, but
  that netlist powers up enabled with VDD absent
  ([`tx-powerup`](../tx-powerup/README.md)).

## Grid records on the released midpoint pull-down (`86a9716a`)

The DUT gained `XNPD`, which holds the low-side stack midpoint at `vss`
while the TX is released (`design/README.md`). All three ran on the fleet
from `081697c` on the same DUT and pass at every point; every graded
metric is within numerical noise of the `436e59d3` grids, and the
manifests additionally record the `XNPD` terminals (`st_*_npd_*`).

- `20261228-160649-081697c`: the 45-point grid, pass. V_OH 2.992–3.592 V,
  V_OL 0.077–0.091 V (0.0954 V under the table-note loads), 32.8–40.6 Ω,
  every normalized I–V trace inside the Fig. 7-4 envelope (worst excess
  −0.066), edges 5.462–7.604 ns, rise/fall 0.923–1.084 on D+ and
  0.940–1.083 on D−, crossovers 1.423–1.921 V, zero reversal. Supersedes
  `20261228-122405-d153ac8` and is the binding grid for the mismatch
  populations (`sim/tx-mismatch/README.md`).
- `20261228-161423-081697c`: opposing rail extremes (3.0, 1.32) and
  (3.6, 1.08) V, 45 points, pass; the 3.3 V column repeats the mandated
  pair. Crossovers 1.375–1.980 V (SS / −40 °C / (3.0, 1.32) V J→K is
  1.375 V against the 1.3 V floor; SF / 125 °C / (3.6, 1.08) V K→J is
  1.980 V against the 2.0 V ceiling), rise/fall 0.924–1.086. Supersedes
  `20261228-122712-d153ac8`.
- `20261228-161817-081697c`: PDK resistor corners `res_bcs` / `res_wcs`,
  90 points, pass; 30.9–42.6 Ω, V_OL at most 0.1003 V under the note
  loads, edges 5.180–7.984 ns, rise/fall 0.902–1.106 (the floor is
  0.902 at FF / `res_wcs` / 125 °C / 3.6 V, the ceiling 1.106 at
  SS / `res_bcs` / −40 °C / 3.6 V), crossovers 1.415–1.937 V. Supersedes
  `20261228-123022-d153ac8`.

In drive on these grids the `XNC` drain-to-source voltage peaks at 3.612 V
(3.815 V before `XNPD`), in the release transient, 23 mV above the
instantaneous external pad; `XNPD` and `XNC` conduct together briefly
there (`design/README.md`). The `en_h` kick is
unchanged: `XMN` VGS / VGD and `XMP` VGD reach 4.507 V and `XNC` VGS / VGD
4.503 V at SS / `res_bcs` / 25 °C / 3.6 V, at the single-ended SE0→J and
SE0→K edges (`design/README.md`, "Why `en_h` overshoots").

## Grid records on the revised slew bias (`436e59d3`)

All three ran on the fleet from `d153ac8` on the same DUT and pass at
every point. The first grid attempt on this DUT
([`20261228-121349-aea9fc6`](records/20261228-121349-aea9fc6.md)) completed
44 of 45 points: at TT / 125 °C / (3.0, 1.08) V the transient found no
operating point from the preceding enabled-state solution (`timestep too
small`, every node at NaN, `trouble with node xdut.vbp`). The fragment now
carries a `.nodeset` on the two ramp-bias diodes, a first guess the solver
still converges; at three passing corners every metric moved by at most
2.4e-6 relative. The records below supersede the `922a212` records on
`e608f56d` and the error record.

- `20261228-122405-d153ac8`: the 45-point grid, pass. V_OH 2.992–3.592 V,
  V_OL 0.077–0.091 V (0.095 V under the table-note loads), 32.8–40.6 Ω,
  every normalized I–V trace inside the Fig. 7-4 envelope (worst excess
  −0.066), edges 5.462–7.587 ns, rise/fall 0.923–1.084 on D+ and
  0.940–1.083 on D−, crossovers 1.423–1.921 V, zero reversal. Supersedes
  `20261228-121349-aea9fc6`.
- `20261228-122712-d153ac8`: opposing rail extremes (3.0, 1.32) and
  (3.6, 1.08) V, 45 points, pass; the 3.3 V column repeats the mandated
  pair. Crossovers 1.375–1.980 V (SS / −40 °C / (3.0, 1.32) V J→K is
  1.375 V against the 1.3 V floor; SF / 125 °C / (3.6, 1.08) V K→J is
  1.980 V against the 2.0 V ceiling), rise/fall 0.924–1.086. Supersedes
  `20261228-082316-922a212`.
- `20261228-123022-d153ac8`: PDK resistor corners `res_bcs` / `res_wcs`,
  90 points, pass; 31.0–42.6 Ω, V_OL at most 0.1003 V under the note
  loads, edges 5.180–7.890 ns, rise/fall 0.902–1.106 (the floor is
  0.900 at FF / `res_wcs` / 125 °C / 3.6 V, the ceiling 1.1111 at
  SS / `res_bcs` / −40 °C / 3.6 V), crossovers 1.415–1.938 V. The twelve
  rise/fall failures of `20261228-082738-922a212` are gone. Supersedes
  `20261228-082738-922a212`.

The 45-point bundle is the binding grid for the mismatch populations
(`sim/tx-mismatch/README.md`). Replays of the superseding records are the
commands in `sim/README.md`; the opposing-rail and resistor-corner
records name their `--lv-rails` / `--corners` selection in their
Justification line.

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

# rx-diff — RX-DIFF, suspend and terminal stress

Circuit: `design/usb2_fs_rx.spice` at the schematic level. Row graded:
RX-DIFF (resolve either polarity at 200 mV differential over common mode
0.8–2.5 V). Also graded on this bench: the receiver's output state and
current in suspend (IF-CTRL, receiver share of PWR-SUSP), its active
current (receiver share of PWR-ACT) and the pad-coupled terminal stress
(SUP evidence; the row itself stays open on the assembled connector path).

## Fixture and stimulus

The pads are driven by ideal sources, D+ = `vcm + dv/2` and D− = `vcm − dv/2`,
so `vcm` is the mean of the two pads and `dv` the differential input. A 0 V
sense source in each pad lead measures the current into the receiver (the
pads drive gates only). `rx_diff` sees 25 fF.

1. **Sensitivity** (active): `dv` from −250 to +250 mV in 1 mV steps and
   back, at `vcm` = 0.8 … 2.5 V in 0.1 V steps (18 common modes).
2. **Mean-common-mode endpoints at full differential**: operating points at
   (D+, D−) = (0.9, 0.7), (0.7, 0.9), (2.6, 2.4) and (2.4, 2.6) V — the
   row's basis text, with the pad voltages stated.
3. **Active current and bias** at `vcm` = 1.65 V, `dv` = ±200 mV: VDD33 and
   VDD current, both tail currents and the reference-leg current.
4. **Suspend** (`suspend_en` = VDD): rail currents and `rx_diff` at J
   (1.75, 1.55 V), K (1.55, 1.75 V), SE0 (0, 0) and (3.6, 0) / (0, 3.6) V.
5. **Terminal stress**, active then suspended: both pads swept together
   0 → 3.6 V (`a`, `u`), then D+ + D− = 3.6 V (`b`, `v`), so every pad
   from 0 to 3.6 V against a 0 V and a 3.6 V partner.
6. **Rail sequencing** (`q`): both pads at 3.6 V while VDD33 and VDD ramp
   from zero (100 to 900 ns), `suspend_en` = 0.
7. **Propagation delay**: ±200 mV steps with a 1 ns rise at `vcm` = 1.65 V,
   measured from the input's zero crossing to `rx_diff` crossing VDD/2.

## Metrics

| Metric | Definition |
|---|---|
| `trip_hi_mv_max` | largest `dv` needed to reach high (rising sweep), signed, worst over the 18 common modes, mV; must be ≤ 200 |
| `trip_lo_mv_max` | largest `dv` to give up to reach low (falling sweep), signed, worst over the 18 common modes, mV; must be ≤ 200. Both are effort beyond zero: negative means the decision is already made at `dv` = 0 and the offset shows on the other decision |
| `trip_*_mv_min`, `trip_*_mv_maxabs`, `hyst_mv_max` | the other trip-point extremes and the largest rising/falling separation at one common mode (reported) |
| `v_hi_frac_min`, `v_lo_frac_max` | `rx_diff` at `dv` = ±200 mV as a fraction of VDD, worst over the common modes (≥ 0.7, ≤ 0.3), and the level a delay step leaves when `rx_diff` never reaches it (see `tpd_*`) |
| `ep_*` | the four endpoint operating points as fractions of VDD |
| `i33_act`, `ivdd_act`, `*_act_lo` | active rail current at `dv` = +200 / −200 mV (positive = drawn by the receiver) |
| `itn_act`, `itp_act`, `ixs_act` / `*_susp` | NMOS tail, PMOS tail and reference-leg current, active and suspended |
| `i33_susp_*`, `ivdd_susp_*`, `rx_susp_*` | rail currents and `rx_diff` (fraction of VDD) in the five suspend cases |
| `i_susp_sum`, `i_susp_share` | worst VDD33 + VDD suspend current, and its share of the 50 µA whole-PHY budget |
| `bias_cut_ratio` | tail and reference current in suspend over the active value (≤ 10⁻³) |
| `st_<state>_<device>` | worst of \|VDS\|, \|VGS\|, \|VGD\| per `sg13_hv` device in states `a`, `b`, `u`, `v` (active/suspend, common-mode/differential sweep) and `q` (sequencing) |
| `td_<state>_<device>_{vds,vgs,vgd}` | the three terminal stresses of the four input devices, active sweeps |
| `st_pad_max_v`, `st_int_max_v`, `st_seq_max_v` | maxima over the pad-coupled devices, the internal devices, and everything during sequencing |
| `leak_*_3v6`, `i33_*_3v6`, `ivdd_*_3v6` | pad current into the receiver and rail currents with both pads at 3.6 V, active and suspended |
| `seq_*` | sequencing peaks: `tn`/`tp` maxima, pad currents, rail currents |
| `tpd_rise_ns`, `tpd_fall_ns` | worst propagation delay of the steps of each polarity. A polarity `rx_diff` never produces has no delay: the point says so, and the level it was left at when the next step is due is graded by `v_hi_frac_min` / `v_lo_frac_max` |

Device names: `nnd`/`nndp` NMOS inputs (gates D−/D+), `npd`/`npdp` PMOS
inputs, `xtn`/`xtp` tails, `xktn`/`xktp` suspend keepers (pad-coupled);
`xs`, `xswp`, `xs2`, `xmf1`, `xqu1`, `xqd1`, `xqm1`, `xun1`, `xup2`, `xlvn`,
`xhn1` internal.

The delay steps are the row's own ±200 mV decision levels, so an offset
that violates the trip-point or valid-level limit also leaves `rx_diff`
on the wrong side of VDD/2 through them: no rise or fall exists to time.
Such a point is graded on what was measured (the trip point, and the level
the steps left) rather than reported incomplete. A point whose delay trace
is missing or unreadable is still incomplete.

Replay: `python3 -m sg13g2.campaign run rx-diff` from `sim/` (45-point grid,
fleet). The opposing rail extremes are separate subset records:
`--supplies 3.0 --lv-rail 1.32` and `--supplies 3.6 --lv-rail 1.08`, each
with `--subset-reason`. Records: `records/`.

## Records

| Record | Points | Result |
|---|---|---|
| [20261224-140731-c9ec1f9](records/20261224-140731-c9ec1f9.md) | nominal TT / 25 °C / 3.3 V (supersedes 20261224-134303-8ad6b54, taken before the trip-point metrics were defined as signed effort) | pass |
| [20261224-140820-35c1768](records/20261224-140820-35c1768.md) | the 45-point grid, fleet | fail on `st_pad_max_v` only (3.6 V at the 3.6 V-rail points, 3.5 nV over at SS / 125 °C / 3.3 V); RX-DIFF, endpoints, suspend, bias cut and active current pass at 45 of 45 |
| [20261224-181143-6b6cfd8](records/20261224-181143-6b6cfd8.md) | opposing rail extreme: VDD33 3.0 V with VDD forced to 1.32 V (`--supplies 3.0 --lv-rail 1.32`), 5 MOS sections × −40 / 25 / 125 °C, fleet | pass at 15 of 15 |
| [20261224-181415-8673dc7](records/20261224-181415-8673dc7.md) | opposing rail extreme: VDD33 3.6 V with VDD forced to 1.08 V (`--supplies 3.6 --lv-rail 1.08`), the same 15 points, fleet | fail on `st_pad_max_v` only (3.60 V at every point); RX-DIFF, endpoints, suspend, bias cut and active current pass at 15 of 15 |

Worst values over the grid: rising trip point −3.5 mV (SS / −40 °C / 3.0 V),
falling effort 14.5 mV (SS / −40 °C / 3.6 V), suspend current 50.3 nA summed
(FF / 125 °C / 3.6 V), active VDD33 current 141 µA (FF / 125 °C / 3.6 V),
rise 6.0 ns and fall 8.3 ns (SS / −40 °C / 3.0 V).

At the opposing extremes the worst magnitude needed for either decision is
7.5 mV at (3.0, 1.32) V (rising −5.5 to −3.5 mV, falling effort 4.5–7.5 mV)
and 14.5 mV at (3.6, 1.08) V (rising −7.5 to −4.5 mV, falling effort
5.5–14.5 mV); `rx_diff` at ±200 mV is within 2.1 × 10⁻⁵ of the rail. Suspend
current is at most 48.8 nA and 43.4 nA summed (FF / 125 °C at both), active
VDD33 current 54–104 µA and 79–141 µA, rise 3.9–6.0 ns and 3.3–4.7 ns, fall
4.8–8.0 ns and 4.4–7.2 ns. The pad-coupled stress is 3.00–3.17 V at the
3.0 V rail and 3.60 V at the 3.6 V rail (`st_int_max_v` 3.60 V there too),
the stress the grid record already carries; row SUP stays open (DR-0001).

# rpu-attach — ATTACH verdict of the switched D+ pull-up

Circuit: `design/usb2_fs_rpu.spice` at the schematic level (see
`design/README.md` for the trim decision, the calibration procedure and the
stress topology). Row graded: ATTACH. One deck is one operating point of one
die with that die's trim code held; the row's verdict is per die and passes
only if every one of the die's points is inside the envelope.

The campaign is `python3 -m sg13g2.campaign attach` from `sim/`. It runs
`rpu-cal` first (one calibration per die; `--codes-from <record>` reuses a
recorded one instead), holds the selected code, then runs this bench over
the fifteen MOS × resistor dies at the 45-point grid (135 decks: the
45-point grid at each of `res_bcs`, `res_typ` and `res_wcs`, one record)
and at each opposing rail extreme, (3.0 V, 1.32 V) and (3.6 V, 1.08 V)
(45 decks each, one record per crossing). `--fixed-code 16 --temps 25
--supplies 3.3` is the negative control: no calibration, every die at
mid-code, which must fail at the resistor corners.

## Fixture and stimulus

`rpu_en`, the trim pins and the rails are the DUT's only inputs. The trim
pins come from five behavioural sources that decode the deck parameter
`rpu_code`. Each bit has a piecewise-linear table in the
[ATTACH fixture](testbench/tb_rpu_attach.spice) and the
[calibration fixture](../rpu-cal/testbench/tb_rpu_cal.spice). The tables
give the exact bit value at each integer code and tolerate the small voltage
error observed in ngspice. On the first grid, the code node sometimes settled
just below its integer value (16 − 1.6e-11 V). The original
`floor(v(code) / 2**k)` decode then drove the switches one code low at 24
of the 135 points. The bench now writes the trim switches'
gate-source drives with the enabled sweep (`vgs4..vgs0`), the extractor
reads back the setting actually reached (`code_reached`), and a point
whose reached code is not `rpu_code` is refused.

D+ is forced through a voltage-controlled switch (`ron` 1 mΩ) so the
transient can release it; the DUT's D+ pin current is read at `VSENSE2`, a
0 V source in the pin, so the 15 kΩ host load never mixes into a branch or
leakage current.

| Step | State | Stimulus |
|---|---|---|
| 1 | enabled sweep | `rpu_en` high, D+ forced 0 → 3.6 V in 0.05 V steps; graded from 0 V up to the termination rail |
| 2 | disabled sweep | `rpu_en` low, D+ forced 0 → 3.6 V in 0.1 V steps |
| 3 | transient | D+ forced to 3.6 V at 100 ns, `rpu_en` low from 160 ns, rails fall to 0 V at 400 ns and ramp back by 1200 ns (sequencing with a 3.6 V pad); D+ forced to 0 V from 1710 ns; at 2.2 µs the pad is released into the charge-check load as `rpu_en` rises (attach), 0.5 ns steps to 5.3 µs. The load is 15 kΩ ∥ 300 pF: the 50 pF macro-boundary allocation, 25 pF of pad-ring clamps and package, the 75 pF maximum cable lump and the 150 pF host/hub input capacitance of row RX-CAP |
| 4 | capacitance | pad switch open, 1 µA AC injected at the released D+ node: released state (near 0 V) and attached at idle J; 1 MHz and 100 MHz |

The DC value of each source is what the DC and AC analyses see; the PWL
drives only the transient, and every PWL starts at its source's DC value:
ngspice's transient operating-point fallback evaluates a PWL at t = 0, and
a PWL that started at 0 V returned the rails-at-zero state as if it were
the sweep point (seen at 125 °C / 3.0 V). VDD is the manifest's `vdd_lv`,
as in the `rx-*` benches: paired with VDD33 by default, and the campaign's
LV-rail override on the opposing-rail points.

## Metrics

| Metric | Definition |
|---|---|
| `env_margin_min`, `env_margin_at_v` | worst signed clearance of the branch current from the 1.425–1.575 kΩ envelope over the whole enabled sweep, as a fraction of the nominal 1.5 kΩ current at the same rail and pad voltage, and the D+ voltage where it occurs. Negative fails. At the rail the envelope current is zero, so the branch must carry at most 1 µA there |
| `r_eff_ohms`, `r_0v_ohms` | effective resistance from the sweep (least-squares (rail − D+)/I) and from the 0 V point |
| `code_reached` | the trim setting the switches reached over the enabled sweep, read from their gate-source drives; it must equal `rpu_code` or the point is refused |
| `t_attach_us` | from `rpu_en` rising until D+ reaches 2.0 V (limit 2.5 µs). The digital partition raises `rpu_en` at most two 48 MHz cycles after the integrator's `attach_req`, inside the same budget |
| `v_dp_idle`, `i_branch_idle` | idle J: D+ voltage and branch current into the 15 kΩ host pull-down |
| `i33_idle`, `i_static_idle`, `ivdd_idle` | VDD33 current of the whole block at the last transient sample, the part of it that is not the pull-up branch (the transient resolves this only to about ±10 µA; use `i_static_dc`), and the VDD current |
| `i_static_dc`, `ivdd_static_dc` | the control circuitry's VDD33 and VDD current with attach enabled, from the DC sweep at D+ = rail − 0.3 V, where idle J sits into the 15 kΩ pull-down: rail current minus branch current. These are the numbers PWR-SUSP counts, separately from the pull-up |
| `leak_off_max`, `leak_off_3v6` | current into the DUT at D+ with `rpu_en` low: largest over the sweep, and at 3.6 V |
| `leak_off_source_max` | largest current the disabled branch still drives out at D+ over the sweep (it is negative when the pad current never reverses): the switch's subthreshold current at a 0 V pad |
| `backpower_33_3v6` | current the 3.6 V pad drives back into VDD33 through the block, `rpu_en` low |
| `seq_leak_max`, `seq_backpower_33_max` | the same two currents at their largest during rail sequencing with the pad at 3.6 V |
| `c_dp_*` | small-signal capacitance the block adds at its D+ pin, released and attached (counts against RX-CAP): `Im(I_pin / V_pin) / ω`, a ratio that needs no known excitation amplitude |
| `st_<state>_<device>_*` | terminal voltages of every `sg13_hv` device: `sw` the main switch and `s4..s0` the trim switches (drain-source magnitude, gate-source and gate-drain extremes), and the four HV devices (`hn1`, `hn2`, `hp1`, `hp2`) of each of the six level shifters, `lsen` for the enable and `ls4..ls0` for the trim bits (magnitudes). `on` is the enabled sweep, `off` the disabled sweep, `seq` the transient |

Signs: `leak_off_max`, `leak_off_3v6` and `seq_leak_max` are positive for
current into the DUT at D+; `leak_off_source_max` is positive for current
the disabled branch drives out of D+; `backpower_*` and
`seq_backpower_33_max` are positive for current driven into VDD33.

## Limits

`env_margin_min ≥ 0` and `t_attach_us ≤ 2.5`; a die passes only when every
one of its points meets both. Every other metric is recorded without a
limit; a missing one fails the point (the harness refuses an incomplete
result). `tests/test_rpu.py` drives synthetic units through the committed
extractor and gate: a passing sweep, a current-limited sweep that is inside
the envelope near idle J and outside it at a low D+ voltage, untrimmed
resistors, and a missing waveform or print.

Replay: `python3 -m sg13g2.campaign attach` (fleet; `--codes-from
<cal-record>` skips the calibration) or `python3 -m sg13g2.campaign attach
--backend local --no-write --corners tt --temps 25 --supplies 3.0
--codes-from <cal-record>` (two decks, this host: the paired and the
opposing rail at 3.0 V). Records: `records/`.

## Resistor centring

The records here ran on the plain resistor sections, where the PDK's
mismatch counts are ignored. A run on a `*_mismatch` section re-centres
them ([DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md)).

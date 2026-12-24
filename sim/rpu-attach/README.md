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
pins come from five behavioural sources that decode `rpu_code` (or the swept
`VCODE` in `rpu-cal`), so a code is a parameter of the deck, never an edit.
D+ is forced through a voltage-controlled switch (`ron` 1 mΩ) so the
transient can release it; the DUT's D+ pin current is read at `VSENSE2`, a
0 V source in the pin, so the 15 kΩ host load never mixes into a branch or
leakage current.

| Step | State | Stimulus |
|---|---|---|
| 1 | enabled sweep | `rpu_en` high, D+ forced 0 → 3.6 V in 0.05 V steps; graded from 0 V up to the termination rail |
| 2 | disabled sweep | `rpu_en` low, D+ forced 0 → 3.6 V in 0.1 V steps |
| 3 | transient | D+ forced to 3.6 V at 100 ns, `rpu_en` low from 160 ns, rails fall to 0 V at 400 ns and ramp back by 1200 ns (sequencing with a 3.6 V pad); D+ forced to 0 V from 1710 ns; at 2.2 µs the pad is released into 15 kΩ ∥ 50 pF as `rpu_en` rises (attach), 0.5 ns steps to 3.3 µs |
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
| `t_attach_us` | from `rpu_en` rising until D+ reaches 2.0 V (limit 2.5 µs) |
| `v_dp_idle`, `i_branch_idle` | idle J: D+ voltage and branch current into the 15 kΩ host pull-down |
| `i33_idle`, `i_static_idle`, `ivdd_idle` | VDD33 current of the whole block at the last transient sample, the part of it that is not the pull-up branch (the transient resolves this only to about ±10 µA; use `i_static_dc`), and the VDD current |
| `i_static_dc` | the control circuitry's current with attach enabled, from the DC sweep: rail current minus branch current at D+ = rail − 0.3 V, where idle J sits into the 15 kΩ pull-down. This is the number PWR-SUSP counts, separately from the pull-up |
| `leak_off_max`, `leak_off_3v6` | current into the DUT at D+ with `rpu_en` low: largest over the sweep, and at 3.6 V |
| `backpower_33_3v6` | current the 3.6 V pad drives back into VDD33 through the block, `rpu_en` low |
| `seq_leak_max`, `seq_backpower_33_max` | the same two currents at their largest during rail sequencing with the pad at 3.6 V |
| `c_dp_*` | small-signal capacitance the block adds at its D+ pin, released and attached (counts against RX-CAP): `Im(I_pin / V_pin) / ω`, a ratio that needs no known excitation amplitude |
| `st_<state>_<device>_*` | terminal voltages of every `sg13_hv` device: `sw` the main switch, `s4..s0` the trim switches (drain-source magnitude, gate-source and gate-drain extremes), and for the two level-shifter loads `lse` (enable) and `lst` (a trim bit) the four HV devices each (magnitudes). `on` is the enabled sweep, `off` the disabled sweep, `seq` the transient |

Signs: `leak_*` and `seq_leak_*` are positive for current into the DUT at
D+; `backpower_*` and `seq_backpower_33_max` are positive for current driven
into VDD33.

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

# rx-mismatch — "Mismatch" for RX-DIFF

The `rx-diff` fixture (its fragment is a symlink, as in `tx-mismatch`) on the
corner-matched `*_mismatch` sections, one deck per seed. The manifest is
shared the same way: `testbench/tb.json` `extends`
`../../rx-diff/testbench/tb.json` and states only this bench's own name and
description, so the analyses, measures, limits and fixture notes are the
`rx-diff` manifest's own, edited once there. `campaign.json`
lists the populations:

| Label | Corner | Point | Seeds | `mm_en` | Purpose |
|---|---|---|---|---|---|
| `nominal` | `tt` | 25 °C, 3.3 V | 400 from 10001 | 1 | the spec's first condition |
| `binding` | worst point of the `rx-diff` grid | as selected | 400 from 20001 | 1 | the RX-DIFF binding corner (`--binding-grid`) |
| `parameter-check` | binding | binding | 1 (seed 1) | 0 | mismatch sections at every instance's nominal point, to compare against the PVT unit |
| `draws` (`campaign.draws.json`) | binding | binding | 2 from 20001 | 1 | the population's first two seeds kept inline with waveforms, for the perturbation half of the parameter check (400-seed bundles keep decks and logs only) |

`campaign.negative-control.json` runs 8 nominal seeds with `--offset-mv 220`:
an ideal 220 mV offset in series with D− moves every trip point past the
200 mV limit, so the gate must return `fail`. It does, on the row's own
limits ([record](records/20261224-180727-c101b4a.md)): `trip_hi_mv_max`
209.5–220.5 mV against 200 mV, and `v_hi_frac_min` with both `ep_*_dp_hi`
endpoint highs about 5 × 10⁻⁸ of VDD against 0.7, at 8 of 8 seeds, while
`st_pad_max_v` stays at 3.30 V and passes. `trip_lo_mv_max` is −218.5 to
−208.5 mV: the low decision is already made at zero differential. The
offset also holds `rx_diff` low through the ±200 mV delay steps, so no rise
or fall exists to time. The first run of this control
([20261224-174235-1e53a21](records/20261224-174235-1e53a21.md)) therefore
read ERROR on the absent `tpd_*` alone and evaluated no limit. The gate now
grades the level such a step leaves (`rx-diff/README.md`); the FAIL record
supersedes it.

The binding corner is the grid point with the largest trip-point magnitude
(`trip_hi_mv_max` or `trip_lo_mv_max`), selected by `resolve_bindings` from
a completed 45-point `rx-diff` bundle whose frozen fixture and DUT match the
live ones.

## Parameter check

```sh
python3 -m sg13g2.parameter_check --rx \
    rx-diff/corners/<grid-record>/<binding-corner-id> \
    rx-mismatch/corners/<check-record>/<mm-disabled-unit> - \
    --out rx-mismatch/records/<check-record>.parameter-check.txt
```

The check verifies the captured DUT, fixture and model sections against the
recorded decks. The seeded deck must disable mismatch and apply all six
resistor count corrections before the first analysis. It then compares the
graded electrical metrics with the PVT unit of the same corner, temperature
and rails (0.2 mV on trip points, 10 mV-equivalent on fractions, 1 µA on
active currents, 1 nA on suspend current). When supplied with `--draws`,
the two units must match that setup with mismatch enabled and show distinct
seeds and trip points.

For a centred replay, the archived request and execution report must agree
on the backend and PDK variant. For a batch-backed comparison the worker
that ran each selected unit, including the plain grid reference, must report
the executed 0.3.0 PDK. With `--population <bundle>`, the replay checks the
frozen inputs and each successful seed's enabled deck against the disabled
unit before taking the trip-point range. New population CSV rows carry the
deck SHA-256 so a retired CSV with the same seed IDs cannot supply that range.

Replay: `python3 -m sg13g2.campaign mismatch rx-mismatch --config
rx-mismatch/campaign.json --label nominal` (and `--label binding` with
`--binding-grid rx-diff/corners/<grid-record>`) or `--config
rx-mismatch/campaign.negative-control.json --offset-mv 220` (exit status 1
is the expected `fail`) from `sim/`. Submit one request at a time: each
takes a fleet launch reservation.

## Records

| Record | Population | Result |
|---|---|---|
| [20261224-142715-72c51e3](records/20261224-142715-72c51e3.md) | `parameter-check`, binding point SS / −40 °C / 3.6 V, `mos_ss_mismatch` + `res_typ_mismatch`, `mm_en` 0 | both units `ok`; FAIL on `st_pad_max_v` only (3.6 V rail) |
| [20261224-142716-72c51e3](records/20261224-142716-72c51e3.md) | `binding`, 400 seeds 20001–20400 at SS / −40 °C / 3.6 V, resistors as shipped | 400 of 400 completed; **400 of 400 within every RX-DIFF, suspend and current limit**: rising trip point −13.5…+7.5 mV, falling effort 0.5…33.5 mV (mean 15.0 mV), suspend current ≤ 12.7 pA summed, active VDD33 current 66–95 µA. The record reads FAIL because `st_pad_max_v` is 3.60 V at every seed — the 3.6 V-rail stress the binding point carries, independent of mismatch. Superseded by 20270102-192331-ebbe6b8 (re-centred resistors) |
| [20270102-192331-ebbe6b8](records/20270102-192331-ebbe6b8.md) | `binding`, 400 seeds 20001–20400 at SS / −40 °C / 3.6 V / 1.32 V, `mos_ss_mismatch` + `res_typ_mismatch`, resistors re-centred (DR-0006); supersedes 20261224-142716-72c51e3 | 400 of 400 completed; **400 of 400 within every RX-DIFF, suspend and current limit**: rising trip point −13.5…+7.5 mV, falling effort 0.5…33.5 mV (mean 15.0 mV), suspend current ≤ 12.7 pA summed, active VDD33 current 66–96 µA, VDD 10.2–10.6 µA; rise 3.9–5.7 ns, fall 5.9–8.0 ns. The record reads FAIL because `st_pad_max_v` is 3.60 V at every seed (400 limit failures, no other) — the 3.6 V-rail stress the binding point carries, independent of mismatch |
| [20261224-171643-1e53a21](records/20261224-171643-1e53a21.md) | `nominal`, 400 seeds 10001–10400 at TT / 25 °C / 3.3 V / 1.2 V, `mos_tt_mismatch` + `res_typ_mismatch`, resistors as shipped | **All 400 seeds passed the graded checks**, including the 3.3 V pad-coupled stress check (`st_pad_max_v`). Rising trip point −17.5…+5.5 mV, falling effort −3.5…+18.5 mV, so the worst magnitude needed for either decision is 18.5 mV of the 200 mV allowed; hysteresis below 0.7 µV; `rx_diff` at ±200 mV within 8 × 10⁻⁸ of the rail; suspend current ≤ 0.19 nA summed (4 × 10⁻⁶ of the 50 µA budget); active VDD33 current 73–100 µA, VDD 10.7–11.1 µA; rise 3.9–5.0 ns, fall 5.3–6.6 ns. Superseded by 20270102-190858-ebbe6b8 (re-centred resistors) |
| [20270102-190858-ebbe6b8](records/20270102-190858-ebbe6b8.md) | `nominal`, 400 seeds 10001–10400 at TT / 25 °C / 3.3 V / 1.2 V, `mos_tt_mismatch` + `res_typ_mismatch`, resistors re-centred (DR-0006); supersedes 20261224-171643-1e53a21 | **All 400 seeds passed the graded checks**, including the 3.3 V pad-coupled stress check (`st_pad_max_v`). Rising trip point −17.5…+5.5 mV, falling effort −3.5…+18.5 mV, so the worst magnitude needed for either decision is 18.5 mV of the 200 mV allowed; hysteresis below 0.6 µV; `rx_diff` at ±200 mV within 8 × 10⁻⁸ of the rail; suspend current ≤ 0.19 nA summed (3.7 × 10⁻⁶ of the 50 µA budget); active VDD33 current 73.5–100.3 µA, VDD 10.8–11.1 µA; rise 3.9–4.9 ns, fall 5.3–6.5 ns. |
| [20261224-174235-1e53a21](records/20261224-174235-1e53a21.md) | `negative-control`, 8 seeds 30001–30008, `vos_mv` 220 | **error** (superseded): every point failed on the absent `tpd_fall_ns` and `tpd_rise_ns`; no limit was evaluated |
| [20261224-180727-c101b4a](records/20261224-180727-c101b4a.md) | `negative-control`, the same 8 seeds and offset, graded by the corrected gate; supersedes 20261224-174235-1e53a21 | **fail on the RX-DIFF limits**: `trip_hi_mv_max` 209.5–220.5 mV against 200 mV, `v_hi_frac_min`, `ep_08_dp_hi` and `ep_25_dp_hi` about 5 × 10⁻⁸ against 0.7, at 8 of 8 seeds (32 violations; no other limit fails). No delay is derived, and the record's summary says so for both `tpd_*` |

## Resistor centring

The PDK's mismatch resistors draw their counts around one standard
deviation. [DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md)
re-centres them. The records from 2026-12-24 **ran the model as shipped**
(bias resistors one standard deviation high). The negative control
`-180727` stands, since the 220 mV offset decides it.

[20270102-190858-ebbe6b8](records/20270102-190858-ebbe6b8.md) and
[20270102-192331-ebbe6b8](records/20270102-192331-ebbe6b8.md) re-take the
`nominal` and `binding` populations on the fleet with the counts re-centred
on the receiver's two resistor instances, each on the same DUT
(`usb2_fs_rx.spice` `f6839f69`), fixture, point and seeds as the record it
supersedes, `-171643` and `-142716`. All 400 trials in each population
completed without simulator errors.

The bench grades only one stress measurement, the pad-coupled maximum
(`st_pad_max_v`). It reached 3.30 V at nominal and 3.60 V at the binding
point, where it caused the only failure at each seed. The nominal record
also reports two stresses that do not affect the verdict. Stress during rail
sequencing (`st_seq_max_v`) reached 3.60 V at all 400 seeds, and internal stress
(`st_int_max_v`) peaked at 3.30225 V at seed 10271. Row SUP remains open.

The extractor interpolates trip points between samples 1 mV apart.
The ranges in both populations are unchanged to 0.1 mV. For 789 of 800
seeds, both `trip_hi_mv_max` and `trip_lo_mv_max` in `metrics.csv` stayed
within 0.1 mV of their previous values. The largest shift was a 0.97 mV
drop in falling effort at binding seed 20114 (22.47 to 21.50 mV), about
one sweep step.

The archived logs show that active VDD33 and VDD currents changed by
less than 0.5 % at every seed. The superseded CSVs omit `tpd_*`, so the
delay comparison uses the population summaries. In each population the
minimum, maximum and mean rise and fall delays changed by less than 0.4 %.

The re-centred parameter check replays against the new binding population
and passes: it verifies the frozen inputs and each of the 400 enabled decks
against the disabled unit, and reads the same 21 mV rising and 33 mV falling
trip-point spread as the superseded record.

```sh
python3 -m sg13g2.parameter_check --rx \
    rx-diff/corners/20261224-140820-35c1768/ss_-40c_3.60v \
    rx-mismatch/corners/20261225-161742-9ef6e94/ss_mm_s1_-40c_3.60v - \
    --population rx-mismatch/corners/20270102-192331-ebbe6b8
```

[20261225-161742-9ef6e94](records/20261225-161742-9ef6e94.md) re-takes the
parameter check with re-centred resistors (one unit, seed 1, this host) and
supersedes `20261224-142715-72c51e3`. Its
[comparison](records/20261225-161742-9ef6e94.parameter-check.txt) equals the
PVT unit on every compared metric to the printed digits. The record reads
FAIL on `st_pad_max_v` only (3.6 V rail), as before. Enabled draws were not
re-taken: the resistor draws are covered by `../res-centring/`.

## Parameter check at the binding point (superseded, resistors as shipped)

[20261224-142715-72c51e3.parameter-check.txt](records/20261224-142715-72c51e3.parameter-check.txt):
against the grid's `ss_-40c_3.60v` unit, the `mos_ss_mismatch` /
`res_typ_mismatch` deck with mismatch disabled reproduces the PVT unit
exactly on both trip points (−4.5 and 14.5 mV) and within 0.4 % on active
currents and delays. The 400-seed binding population's trip points spread
over 21 mV (rising) and 33 mV (falling), which confirms the model perturbs
the input devices. `--population` reads that spread from a population's
`metrics.csv`; `--draws` does the same for two units kept with their
waveforms (`campaign.draws.json`).

Replay this historical comparison from `sim/` with its as-shipped setup
explicitly selected.

```sh
python3 -m sg13g2.parameter_check --rx --uncentred \
    rx-diff/corners/20261224-140820-35c1768/ss_-40c_3.60v \
    rx-mismatch/corners/20261224-142715-72c51e3/ss_mm_s1_-40c_3.60v - \
    --population rx-mismatch/corners/20261224-142716-72c51e3
```

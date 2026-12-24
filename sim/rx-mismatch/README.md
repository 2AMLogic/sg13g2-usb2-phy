# rx-mismatch — "Mismatch" for RX-DIFF

The `rx-diff` fixture (its fragment is a symlink, as in `tx-mismatch`) on the
corner-matched `*_mismatch` sections, one deck per seed. `campaign.json`
lists the populations:

| Label | Corner | Point | Seeds | `mm_en` | Purpose |
|---|---|---|---|---|---|
| `nominal` | `tt` | 25 °C, 3.3 V | 400 from 10001 | 1 | the spec's first condition |
| `binding` | worst point of the `rx-diff` grid | as selected | 400 from 20001 | 1 | the RX-DIFF binding corner (`--binding-grid`) |
| `parameter-check` | binding | binding | 2 from 1 | 0 | mismatch sections at every instance's nominal point, to compare against the PVT unit |
| `draws` (`campaign.draws.json`) | binding | binding | 2 from 20001 | 1 | the population's first two seeds kept inline with waveforms, for the perturbation half of the parameter check (400-seed bundles keep decks and logs only) |

`campaign.negative-control.json` runs 8 nominal seeds with `--offset-mv 220`:
an ideal 220 mV offset in series with D− moves every trip point past the
200 mV limit, so the gate must return `fail`.

The binding corner is the grid point with the largest trip-point magnitude
(`trip_hi_mv_max` or `trip_lo_mv_max`), selected by `resolve_bindings` from
a completed 45-point `rx-diff` bundle whose frozen fixture and DUT match the
live ones.

## Parameter check

```sh
python3 -m sg13g2.parameter_check --rx \
    rx-diff/corners/<grid-record>/<binding-corner-id> \
    rx-mismatch/corners/<check-record>/<mm-disabled-unit> - \
    --draws rx-mismatch/corners/<population-record>/<seed-a> rx-mismatch/corners/<population-record>/<seed-b> \
    --out rx-mismatch/records/<check-record>.parameter-check.txt
```

It compares the graded electrical metrics of the mismatch-disabled unit with
the PVT unit of the same corner, temperature and rails (0.2 mV on trip
points, 10 mV-equivalent on fractions, 1 µA on active currents, 1 nA on
suspend current) and requires the two enabled seeds to produce different
trip points, which confirms the model perturbs the input devices.

Replay: `python3 -m sg13g2.campaign mismatch rx-mismatch --config
rx-mismatch/campaign.json --binding-grid rx-diff/corners/<grid-record>` from
`sim/`.

## Records

| Record | Population | Result |
|---|---|---|
| [20261224-142715-72c51e3](records/20261224-142715-72c51e3.md) | `parameter-check`, binding point SS / −40 °C / 3.6 V, `mos_ss_mismatch` + `res_typ_mismatch`, `mm_en` 0 | both units `ok`; FAIL on `st_pad_max_v` only (3.6 V rail) |
| [20261224-142716-72c51e3](records/20261224-142716-72c51e3.md) | `binding`, 400 seeds 20001–20400 at SS / −40 °C / 3.6 V | 400 of 400 completed; **400 of 400 within every RX-DIFF, suspend and current limit**: rising trip point −13.5…+7.5 mV, falling effort 0.5…33.5 mV (mean 15.0 mV), suspend current ≤ 12.7 pA summed, active VDD33 current 66–95 µA. The record reads FAIL because `st_pad_max_v` is 3.60 V at every seed — the 3.6 V-rail stress the binding point carries, independent of mismatch |

## Parameter check at the binding point

[20261224-142715-72c51e3.parameter-check.txt](records/20261224-142715-72c51e3.parameter-check.txt):
against the grid's `ss_-40c_3.60v` unit, the `mos_ss_mismatch` /
`res_typ_mismatch` deck with mismatch disabled reproduces the PVT unit
exactly on both trip points (−4.5 and 14.5 mV) and within 0.4 % on active
currents and delays. The 400-seed binding population's trip points spread
over 21 mV (rising) and 33 mV (falling), which confirms the model perturbs
the input devices. `--population` reads that spread from a population's
`metrics.csv`; `--draws` does the same for two units kept with their
waveforms (`campaign.draws.json`).

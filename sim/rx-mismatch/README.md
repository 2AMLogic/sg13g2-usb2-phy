# rx-mismatch — "Mismatch" for RX-DIFF

The `rx-diff` fixture (its fragment is a symlink, as in `tx-mismatch`) on the
corner-matched `*_mismatch` sections, one deck per seed. `campaign.json`
lists the populations:

| Label | Corner | Point | Seeds | `mm_en` | Purpose |
|---|---|---|---|---|---|
| `nominal` | `tt` | 25 °C, 3.3 V | 400 from 10001 | 1 | the spec's first condition |
| `binding` | worst point of the `rx-diff` grid | as selected | 400 from 20001 | 1 | the RX-DIFF binding corner (`--binding-grid`) |
| `parameter-check` | binding | binding | 2 from 1 | 0 | mismatch sections at every instance's nominal point, to compare against the PVT unit |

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

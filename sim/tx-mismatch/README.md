# tx-mismatch — seeded mismatch Monte Carlo of the TX rows

Same circuit, stimulus, fixture and limits as `tx-line-drive/`, on the
corner-matched mismatch sections (`mos_*_mismatch` for both MOS families,
`res_*_mismatch`), one ngspice process per seed with `setseed <seed>` +
`reset` ahead of the analysis. `campaign.json` lists the populations:

| Label | Corner | Condition | Seeds |
|---|---|---|---|
| `nominal` | `tt` | 25 °C, 3.3 V | 400, from 10001 |
| `binding` | `ss` | 125 °C, 3.0 V | 400, from 20001 |
| `parameter-check` | `ss` | 125 °C, 3.0 V, `mm_en = 0` | 2, from 1 |

The binding corner is the worst point of the 45-point grid for the TX rows
in `tx-line-drive/records/` (ss, 125 °C, 3.0 V: the largest impedances and
slowest edges); change it there and here together if a later record moves
it. For a large population the bundle also carries `metrics.csv`, one row
per seed with every graded metric.

The gate is the TX-DC / TX-Z / TX-EDGE limit set, unchanged: a trial passes
only if every limit holds, and the record's summary gives the extrema and
spread of every metric. The parameter check runs the binding corner's
mismatch sections with mismatch disabled and must reproduce that corner's
PVT values. The negative control is the same campaign with `--scale 1.6`
(the series termination scaled past the 44 Ω limit (1.6×)); its record must read
`fail`:

```sh
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.json
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.json --scale 1.6
```

For a population of several hundred points the per-point decks and logs
are archived in `corners/<record-id>/points.tar.gz` rather than committed
file by file, and waveforms are not retained (they replay from the deck
and its seed).

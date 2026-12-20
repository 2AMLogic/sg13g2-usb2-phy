# tx-param-check — mismatch parameter check

The `tx-line-drive` bench plus an `rppd` reference divider (one square of
`rppd` against an ideal 260 Ω resistor), run on a corner's mismatch
sections. `campaign.json` lists three single-seed populations:

| Label | `mm_en` | Seed | Purpose |
|---|---|---|---|
| `nominal-point` | 0 | 1 | the mismatch sections with every instance at its nominal point |
| `one-draw` | 1 | 20001 | one seeded draw |
| `second-draw` | 1 | 20002 | a different seeded draw |

`sg13g2.parameter_check` extracts the TX-row metrics from the
`nominal-point` unit and from the `tx-line-drive` unit of the same corner,
temperature and supply, requires every graded metric to agree (3 % on
impedances, edge times and ratios, 5 mV on levels, 0.1 V on crossover), and
reads the sheet resistance the mismatch deck measured through its divider
(it must match the resistor section's value at that temperature within
2 %). Supply the log that belongs to the disabled unit. The replay checks
the model sections, temperature, rail settings, DUT, stimulus and analysis
commands against the archived decks and frozen fixtures. With `--draws`,
the two enabled units must differ only in seed and produce different
waveforms.

```sh
python3 -m sg13g2.parameter_check \
    tx-line-drive/corners/20261220-040132-1c2a9a2/ss_125c_3.00v \
    tx-param-check/corners/20261220-034926-1c2a9a2/ss_mm_s1_125c_3.00v \
    tx-param-check/corners/20261220-034926-1c2a9a2/ss_mm_s1_125c_3.00v.log \
    --resistor-section res_typ --temp-c 125 --draws \
    tx-param-check/corners/20261220-034932-1c2a9a2/ss_mm_s20001_125c_3.00v \
    tx-param-check/corners/20261220-034939-1c2a9a2/ss_mm_s20002_125c_3.00v
```

The retained enabled draws differ by 70.17 mV. The disabled reference measures 271.77 Ω against 272.3 Ω expected. The corrected replay is in `records/20261220-034926-1c2a9a2.enabled-draws.txt`.

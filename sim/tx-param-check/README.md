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
2 %). With `--other-draw` it also requires two seeds to produce different
waveforms, which shows the model perturbs the intended instances.

```sh
python3 -m sg13g2.parameter_check \
    tx-line-drive/corners/<pvt-record>/ss_125c_3.00v \
    tx-param-check/corners/<check-record>/ss_mm_s1_125c_3.00v \
    tx-param-check/corners/<check-record>/ss_mm_s1_125c_3.00v.log \
    --resistor-section res_typ --temp-c 125 \
    --other-draw tx-param-check/corners/<check-record>/ss_mm_s20002_125c_3.00v \
    --out tx-param-check/records/<check-record>.parameter-check.txt
```

Reports are appended under `records/<check-record>.parameter-check.txt`.

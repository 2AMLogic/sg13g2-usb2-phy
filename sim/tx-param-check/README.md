# tx-param-check — mismatch parameter check

The `tx-line-drive` bench plus an `rppd` reference divider (one square of
`rppd` against an ideal 260 Ω resistor, with the resistor substrate tied to
node `0`), run on a corner's mismatch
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
commands against the archived decks and frozen fixtures, and checks the
SHA-256 of each consumed waveform against its unit metadata (after
decompression when applicable). With `--draws`,
the two enabled units must differ only in seed and produce different
waveforms.

```sh
python3 -m sg13g2.parameter_check \
    tx-line-drive/corners/20261220-055100-d56fd7d/ss_125c_3.00v \
    tx-param-check/corners/20261220-055104-d56fd7d/ss_mm_s1_125c_3.00v \
    tx-param-check/corners/20261220-055104-d56fd7d/ss_mm_s1_125c_3.00v.log \
    --resistor-section res_typ --temp-c 125 --draws \
    tx-param-check/corners/20261220-055109-d56fd7d/ss_mm_s20001_125c_3.00v \
    tx-param-check/corners/20261220-055115-d56fd7d/ss_mm_s20002_125c_3.00v
```

On the revised TX (`436e59d3`), a fresh PVT unit and a mismatch-disabled
unit at SS / 125 °C / 3.0 V agree on all graded metrics. Both fixtures
use the same `vdd_lv_ovr` parameter and expression. The reference measures
271.768 Ω against 272.3 Ω expected. This one-point comparison supports
the fixture repair. Binding-corner selection and enabled mismatch evidence
for the revised DUT remain open.
[PVT reference](../tx-line-drive/records/20261228-093439-21851b1.md),
[disabled unit](records/20261228-093433-21851b1.md) and
[comparison](records/20261228-093433-21851b1.parameter-check.txt). This
comparison predates `86a9716a` (the `XNPD` change) and has not been
repeated on that DUT; the binding grid to check against is
`tx-line-drive/corners/20261228-160649-081697c`.

The earlier grounded-reference runs at SS / 125 °C / 3.0 V used the corrected
isolated-load TX fixtures, ngspice 47 and IHP-Open-PDK 0.3.0. The
parameter comparison passes. The enabled draws differ by 70.17 mV and
the disabled reference measures 271.768 Ω against 272.3 Ω expected.
All four units completed, with no singular-matrix or failed source-stepping
diagnostics. Their electrical verdicts are FAIL because D− rise/fall
matching is below 0.9. The raw stderr also retains ngspice's warnings
about unused RF model definitions.

| Input | Current record | Earlier parameter record |
|---|---|---|
| PVT reference | [20261220-055100-d56fd7d](../tx-line-drive/records/20261220-055100-d56fd7d.md) | Original mixed-load grid |
| Mismatch disabled | [20261220-055104-d56fd7d](records/20261220-055104-d56fd7d.md) | 20261220-034926-1c2a9a2 |
| Seed 20001 | [20261220-055109-d56fd7d](records/20261220-055109-d56fd7d.md) | 20261220-034932-1c2a9a2 |
| Seed 20002 | [20261220-055115-d56fd7d](records/20261220-055115-d56fd7d.md) | 20261220-034939-1c2a9a2 |

The three grounded-reference records supersede the earlier parameter
records for this check. The [updated comparison](records/20261220-055104-d56fd7d.enabled-draws.txt)
covers all current graded TX metrics.

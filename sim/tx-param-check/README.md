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
2 %). The replay reads the reference from the disabled unit's stdout after
checking its recorded SHA-256. It also checks
the model sections, temperature, rail settings, DUT, stimulus and analysis
commands against the archived decks and frozen fixtures, and checks the
SHA-256 of each consumed waveform against its unit metadata (after
decompression when applicable). With `--draws`,
the two enabled units must differ only in seed and produce different
waveforms.

A mismatch unit's deck must carry exactly the re-centring commands of its
own DUT and fixture
([DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md)),
directly after `reset`. To replay a comparison recorded before the
re-centring, add `--uncentred`; those decks must carry none, and the report
says the resistors were as shipped. The oldest units retain only an adjacent
`.log` with no stdout digest. Their replay identifies the log as the source.
The optional third positional argument can still supply a copy of that log.

```sh
python3 -m sg13g2.parameter_check \
    tx-line-drive/corners/20261225-142753-1ec245c/ss_125c_3.00v \
    tx-param-check/corners/20261225-142722-1ec245c/ss_mm_s1_125c_3.00v \
    --resistor-section res_typ --temp-c 125 --draws \
    tx-param-check/corners/20261225-142729-1ec245c/ss_mm_s20001_125c_3.00v \
    tx-param-check/corners/20261225-142736-1ec245c/ss_mm_s20002_125c_3.00v
```

On the revised TX (`436e59d3`), a fresh PVT unit and a mismatch-disabled
unit at SS / 125 °C / 3.0 V agree on all graded metrics. Both fixtures
use the same `vdd_lv_ovr` parameter and expression. The reference measures
271.768 Ω against 272.3 Ω expected. This one-point comparison supports
the fixture repair. Binding-corner selection and enabled mismatch evidence
for the revised DUT remain open.
[PVT reference](../tx-line-drive/records/20261228-093439-21851b1.md),
[disabled unit](records/20261228-093433-21851b1.md) and
[comparison](records/20261228-093433-21851b1.parameter-check.txt).
That unit was run before this branch's resistor re-centring
([DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md)),
so its counts are as shipped (one standard deviation high), and it is not a
check of the re-centred deck. It also predates `86a9716a` (the `XNPD`
change) and has not been repeated on that DUT. A re-centred check remains to
be run on `86a9716a` ([issue #99](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/99)); the binding grid to check against is
`tx-line-drive/corners/20261228-160649-081697c`.

The re-centred runs on the earlier TX netlist (`20927fb6`), at SS / 125 °C / 3.0 V, used ngspice 47 and
IHP-Open-PDK 0.3.0 on this host. With mismatch disabled every graded TX
metric equals the PVT unit's to the printed digits, and the disabled
reference measures 271.370 Ω against 272.3 Ω expected. The enabled draws
differ by 69.6 mV. Their electrical verdicts are FAIL because D− rise/fall
matching is below 0.9, as it is in the PVT unit.

| Input | Re-centred record (`20927fb6`) | Superseded |
|---|---|---|
| PVT reference | [20261225-142753-1ec245c](../tx-line-drive/records/20261225-142753-1ec245c.md) (single point on the same DUT) | 20261220-055100-d56fd7d (older DUT netlist) |
| Mismatch disabled | [20261225-142722-1ec245c](records/20261225-142722-1ec245c.md) | 20261220-055104-d56fd7d |
| Seed 20001 | [20261225-142729-1ec245c](records/20261225-142729-1ec245c.md) | 20261220-055109-d56fd7d |
| Seed 20002 | [20261225-142736-1ec245c](records/20261225-142736-1ec245c.md) | 20261220-055115-d56fd7d |

The [comparison](records/20261225-142722-1ec245c.enabled-draws.txt) covers
all graded TX metrics.

## Resistor centring

The three `20261225` records re-centre the PDK resistor mismatch counts
(drawn − 1), per [DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md). **Every other record here, including
`20261228-093433-21851b1`, ran the model as shipped**, one standard
deviation high.

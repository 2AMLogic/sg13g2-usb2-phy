# rpu-cal — ATTACH calibration of the switched D+ pull-up

Circuit: `design/usb2_fs_rpu.spice`. This bench is the declared calibration
of row ATTACH, one deck per die, run by `python3 -m sg13g2.campaign attach`
before `rpu-attach`.

## Calibration condition (declared before the sweep)

25 °C, VDD33 3.3 V, VDD 1.2 V, `rpu_en` high, D+ forced to 0 V. Every deck
sweeps the trim code 0 → 31 (`VCODE`) and reads the branch current at each
code; it then forces code 0 and code 31 and sweeps D+ from 0 V toward the
rail, so the two setting extremes are characterized in the same record.

## Selection procedure

The code whose branch current at D+ = 0 V is nearest 3.3 V / 1.5 kΩ =
2.200 mA; a tie takes the lower code. The campaign reads `cal_code` back
and holds it, with the die's device parameters, through every supply,
temperature and D+ voltage point of `rpu-attach`. Nothing re-calibrates.

Every sweep writes the trim switches' gate-source drives next to the
current. The extractor reads the setting actually reached and refuses the
die unless it is the swept code at every one of the 32 rows, and code 0 and
31 at the two extremes: a current read at another setting is not that
code's. The first grid's `floor()` decode read one code low at some
operating points (`rpu-attach/README.md`); this bench decodes with a
piecewise-linear table that is exact at every integer code.

## Metrics

| Metric | Definition |
|---|---|
| `cal_code`, `cal_i_sel` | the selected code and its branch current |
| `cal_min_step_a` | smallest current change between adjacent codes; positive means the codes are monotonic (limit > 0) |
| `cal_i_min`, `cal_i_max` | branch current at code 0 and code 31 |
| `cal_monotonic` | 1 when `cal_min_step_a` is positive |
| `r_code0_ohms`, `r_code31_ohms` | effective resistance of the two setting extremes |
| `env_margin_code0`, `env_margin_code31` | envelope margin of the two extremes (expected negative: they bracket the envelope by design) |

Replay: `python3 -m sg13g2.campaign attach --backend local --no-write
--corners tt --temps 25 --supplies 3.3 --no-opposing`. Records: `records/`.

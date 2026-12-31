# rpu-mismatch — ATTACH mismatch populations of the switched D+ pull-up

Circuit: `design/usb2_fs_rpu.spice` at the schematic level. Row graded:
ATTACH, the "Mismatch" paragraph of `spec/target-spec.md`.

For each seed, `rpu-cal` picks one trim code at 25 °C, 3.3 V / 1.2 V and
D+ = 0 V. That code, the die and the device draws are then held over three
temperatures and five rail pairs (the three mandated pairs plus (3.0, 1.32)
and (3.6, 1.08) V): 15 points per seed. A seed passes only if every point is
graded and inside the envelope with the attach time met. A failed or
non-monotonic calibration, a missing or refused point, or a point at another
code than the seed's, fails the seed and it stays in the population, also when
no seed calibrates. The required 15 points are fixed in the code, not taken
from the config. A failed seed sets `seed_ok` to 0 on its points, which fails
the record. The population manifest must bound the minimum envelope margin
and maximum attach time. Its `seed_ok` check must accept 1 and reject 0.
A calibrated run also needs a maximum same-draw difference
(`draw_delta_rel`). A fixed-code control skips calibration and grades the
held code and the electrical measurements.

The parameter check also compares the nominal and binding runs with grid
`20261224-172951-e8c7630` at the named condition (same code, margin within
1e-4 of nominal current), and requires the two enabled seeds' branch currents
to differ by more than 1e-4.

The fixture is one file: `testbench/tb_rpu_attach.spice` is a
repository-relative symlink to `../../rpu-attach/testbench/tb_rpu_attach.spice`,
so this bench cannot drift from the `rpu-attach` fragment; the manifest stays
this bench's own, with its shorter analysis list and its grading limits. The
harness reads the fragment's bytes, and a run's frozen copy and staged deck
directory hold ordinary files, so nothing sent to the fleet depends on the
link. Only the enabled D+ sweep and the attach transient run, followed by one
operating point at `reltol` 1e-6 for the same-draw check: the branch current at
the held code, 25 °C / 3.3 V / D+ = 0 V, must match the calibration run's
within 1e-4.

```sh
# from sim/
python3 -m sg13g2.rpu_population --config rpu-mismatch/campaign.check.json    # parameter check
python3 -m sg13g2.rpu_population                                              # 400 + 400 seeds
python3 -m sg13g2.rpu_population --config rpu-mismatch/campaign.negative-control.json
```

Each population writes one calibration record under `rpu-cal` and one record
here. `corners/<record-id>/seeds.csv` holds one row per seed (chosen code,
code reached, margins, smallest trim step, same-draw difference, verdict);
`metrics.csv` holds one row per point.

## Resistor nominal point

The PDK's `resistors_mod_mismatch.lib` draws
`nsmm_{rsh,w,l} = gauss(1, 1, ...)` with a mean of 1. With `mm_ok=0`
all three counts equal 1. The campaign subtracts 1 from each draw after
`reset`, so enabled populations are centred on their named corner
([DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md)).
For the disabled parameter checks the calibration and grading decks both
pin the three counts to 0 at the nominal and binding points. The
`check-as-shipped` control restores them to 1 before analysis to reproduce
the PDK's disabled value.

## Recorded results

None yet. On 2026-12-25 the batch fleet refused every launch
(`batch_no_capacity` / `batch_concurrency_cap`, shared budget held by launch
reservations). Run the three commands above, in that order, when it has
capacity; row ATTACH stays unmet until then.

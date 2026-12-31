# res-centring — PDK resistor mismatch centring

Evidence for [DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md). `python3 -m sg13g2.resistor_probe` (from `sim/`) runs one
deck on this host: `res_typ_mismatch` at 25 °C, every resistor geometry the
designs instantiate, and one `rsil`, at 0.1 V. It passes only if

- with mismatch disabled, the re-centred resistor equals the plain model
  (`sw_mman = 0`) to 1e-8;
- the resistor as the PDK ships it does not, so the first check would fail if
  the offset remained;
- the installed plain and mismatch libraries differ only in the `sw_mman` and
  `nsmm_*` lines;
- 100 enabled seeds draw counts with zero mean and unit standard deviation,
  differ by seed, and repeat for the same seed.

The graded resistors re-centre their counts (drawn − 1). Records are in
`records/`. `res_bcs` and `res_wcs` are not probed: the counts do not depend
on the section.

With `--backend batch`, the probe requires the worker's executed PDK release
stamp to identify IHP-Open-PDK 0.3.0 before grading. The library comparison reads
the submitting installation of that release.

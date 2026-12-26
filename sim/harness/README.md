# sim-harness-core

The generic ~40% of an analog canary's `sim/` harness — PDK resolution, the
classic five-corner MOS sweep, the testbench-fragment discipline, and
append-only evidence recording. Scaffolded by `everyblock/scaffold.sh` into
`sim/harness/` for the `analog` and `mixed-signal` variants (block and chip
kind alike), so a new canary starts from working generic mechanics instead
of re-deriving the split between generic and block-specific by hand-reading
an existing canary's `sim/harness/` package end to end.

**Do not fork or vendor a sibling canary's harness wholesale.** Read one for
reference — `2AMLogic/gf180-sar-adc`'s `sim/harness/` is the implementation
this package was distilled from — but this package *is* the generic core
already extracted from that reading. Extend it in place per block; don't
re-derive it.

## What's here

| Module | Generic core covers |
|---|---|
| `pdk.py` | PDK discovery: env var / `PDK_ROOT` / `sim/pdk.local.json` / `sim/pdk.json` / built-in search-root resolution order. PDK name, variant scheme, and model-file paths come from `sim/pdk.json` (block-authored config, not part of this package) rather than being hardcoded. |
| `corners.py` | The classic five MOS process corners (`tt`/`ff`/`ss`/`fs`/`sf`) as the default corner set, plus the PVT-grid arithmetic (`Corner`, `PvtPoint`, `build_grid`, `supply_points`, `resolve_corners`) |
| `toolchain.py` | Toolchain pin/drift checking against `sim/toolchain.json` (PDK version, ngspice floor, Python floor). Fully generic already — no block-specific content. |
| `testbench.py` | The `tb.json` manifest schema: netlist-fragment discipline (forbidden directives and reserved PVT parameter names the harness owns), `checks` validation, `netlist_provenance` semantics, and `extends` inheritance between manifests. Fully generic already. |
| `runner.py` | `PointResult`, `parse_measurements()`, `ngspice_version()` and `absolute_path()`. Deck composition and execution are the block's (`sim/sg13g2/`). |
| `evidence.py` | `BaseExtensions` — an open, unstructured evidence-record extension slot (`extra` dict + `notes`), so a fresh block has a working evidence path before it has ratified its own schema. |
| `report.py` | Record-id minting (`<YYYYMMDD>-<HHMMSS>-<short-sha>`) and exclusive reservation of the record's `corners/<record-id>/` evidence bundle (raw per-point logs and composed decks, `INCOMPLETE` until the record is written), grid summaries, spec-check evaluation, and an append-only Markdown writer. |
| `strict_json.py` | The `object_pairs_hook` both file loaders (`tb.json`, `toolchain.json`) decode through, refusing an object that declares the same key twice — the stdlib decoder would otherwise silently keep only the last value. Fully generic already — no block-specific content. |

Every module's docstring opens with a `GENERIC CORE` paragraph (what it is
safe to use unmodified) and, where one exists, an `EXTENSION POINT`
paragraph (what a block is expected to add, and how). Read those before
editing — they say which changes belong in *this* package versus which
belong in a block-specific replacement or subclass.

## Extension points — what a block layers on top

This core deliberately does not know:

- **This PDK's device model section names**, beyond the assumption that a
  `tt`/`ff`/`ss`/`fs`/`sf` sweep is the useful default (`corners.py`). Most
  open PDKs' ngspice model libraries use exactly these section names for the
  MOS family; if this PDK's do not, edit the `sections` tuples on
  `corners.CORNERS`' built-in entries — that is the one PDK-specific edit
  most blocks need before their first run.
- **Block-specific corners.** A capacitor-dominated block (e.g. a SAR ADC's
  CDAC) or a resistor/BJT-dominated one (e.g. a bandgap) needs corners this
  core does not define. Call `corners.register_corner()` /
  `register_corner_set()` to add them without editing the built-in set.
- **Block-specific evidence-schema fields.** Once a block has ratified its
  own evidence convention (which fields every record must carry — FFT
  metadata, linearity methodology, Monte Carlo convention, whatever this
  block's spec doc names), replace `evidence.BaseExtensions` with a subclass
  or a fresh dataclass carrying named, *validated* fields instead of routing
  everything through the generic `extra` bag. See
  `2AMLogic/gf180-sar-adc`'s `sim/harness/evidence.py` for a worked example:
  five named extension groups, each with its own required-field and
  allowed-value validation.
- **Deck composition and execution.** The core has no deck composer or
  runner of its own. A block composes its decks, checks the reserved PVT
  names with `testbench.reserved_param_collisions()` and
  `testbench.validate_fragment_param_ownership()`, and hands the parsed
  results to `report.build_record()`; here that is `sg13g2.deck` and
  `sg13g2.campaign`.
- **A rendered Markdown record layout beyond the plain one in
  `report.render_markdown()`.** `report.build_record()` already returns
  everything a richer renderer needs (grid, summary, evidence,
  environment, and a `reconciliation` block comparing the
  requested PVT points with the supplied results); replace only the rendering function once a
  block's evidence convention wants a specific layout (a toolchain-drift
  banner, etc.).

## Result reconciliation

`report.build_record()` requires a nonempty requested grid and exactly one
result per requested PVT point, matched on actual (process, temperature,
supply) identity rather than rounded artifact names. Missing, duplicate and
unexpected results, or an empty grid, give `status: "error"` (never `pass`)
with counts and samples under `record["reconciliation"]`; raw results,
error records and completed-point statistics are still recorded. Result
order does not matter.

`sg13g2.campaign` applies the same reconciliation to its exit code. A
recorded run exits 0 only when its record's status is `pass` or
`characterized`, so the exit code and the record verdict always agree. A
`--no-write` run, which saves no record, also requires complete
reconciliation, all points ok and every limit met. A recorded run writes its
record even when it fails.

## Configuration this core reads (block-authored, not shipped here)

- `sim/pdk.json` — required. `{"name": ..., "default_variant": ...,
  "model_lib": "path/relative/to/variant/dir", "design_include": "...",
  "search_roots": [...]}`. See `pdk.py`'s module docstring for the full
  shape. Discovered install dirs (env var, `PDK_ROOT`, `search_roots`) are
  anchored to an absolute, lexically normalized path (`os.path.abspath`; no
  symlink resolution) against the cwd at discovery time, so a relative root
  such as `PDK_ROOT=../pdks` keeps working when ngspice runs in its own
  workdir.
- `sim/pdk.local.json` — optional, git-ignored, same shape, overrides
  `pdk.json` per-machine.
- `sim/toolchain.json` — optional. `{"pdk_version": "...",
  "ngspice_min_major": N, "python_min": "3.11"}`. Absent means "nothing
  pinned" (reported, not a failure), as does a file holding only
  `_`-prefixed commentary keys. Present keys are validated before any drift
  comparison: unknown non-`_` keys, a blank or non-string `pdk_version`, an
  `ngspice_min_major` that is not a positive integer (null, boolean,
  fractional all rejected) and a `python_min` that is not a dotted numeric
  version are a `PinsError` naming the file and field, raised before anything
  is simulated or reserved. Mappings passed
  to `toolchain.check()`/`summary()` are validated the same way. A file that
  declares the same key twice — `_` commentary keys included — is likewise
  rejected at parse time, naming the file and the duplicate key
  (see `strict_json.py`).
- `sim/<experiment-slug>/testbench/tb.json` — one per experiment. See
  `testbench.py`'s module docstring for the manifest schema.

  Numeric fields are validated when the manifest loads, with errors naming
  the field: `nominal_supply_v` must be a finite number > 0;
  `supply_tolerance` a finite fraction with 0 <= tol < 1; `temperatures_c` a
  non-empty array of finite numbers; every `checks` limit (`min`, `max`) a
  finite number. Booleans, strings, `NaN` and `Infinity` are rejected. A
  measurement that parses to a nonfinite value (e.g. `1e999`) fails its
  simulation point; the log is kept.
  A `tb.json` that declares the same key twice — at the top level or in a
  `checks` entry, even when both values are identical — is rejected when
  the manifest is parsed, naming the file and the duplicate key (see
  `strict_json.py`); the decoder would otherwise silently keep only the last
  value.

  `analyses` (default `["op"]` when omitted) must be a non-empty array and
  `options` (default none) an array, each of non-blank strings; a bare
  string, object, `null`, non-string or blank entry is rejected at load,
  naming the manifest, field and entry index, before any simulator launch.
  Entries are full ngspice command / option text (e.g. `"tran 1n 100n"`);
  there is no command allowlist.

  Top-level keys are a closed set (`testbench.MANIFEST_KEYS`): an unknown
  key (`temperaturs_c`, `chekcs`, `corner`, ...) is rejected at load, naming
  the manifest, the unknown fields and the supported keys, so a typo cannot
  silently fall back to a default. Block-specific data goes in the `evidence`
  block (`evidence.from_manifest`); a block that deliberately reads extra
  top-level keys passes `testbench.load(dir, extra_keys=("my_key",))`.

  A manifest that differs from another bench's in a few keys states only
  those keys and names the other in `extends`, as a path relative to its own
  directory (`"extends": "../../rx-diff/testbench/tb.json"`). `load` reads
  the source (which may itself extend another; a cycle is refused), merges
  the declaring manifest over it — object by object, the declaring value
  winning; an array or scalar replaces the whole inherited value — and
  validates the result as one manifest. Each file in the chain is decoded
  and key-checked where it is written, so a misspelt field is reported in
  the file that carries it. The captured manifest bytes are the merged JSON,
  serialized deterministically and without `extends`, so a frozen copy
  reloads without the source and its `manifest_sha256` is that of the merged
  bytes; the declaring bench cannot drift from the stimulus, measures and
  limits it does not state.

  The netlist fragment keeps its own `.param` support under a **scope
  rule** (product#287): a *top-level* assignment to one of the three
  harness-owned names (`vdd_val` / `vdd_nom` / `temp_c` — any letter case,
  several assignments per directive, split across `+` continuation lines)
  is rejected when the manifest loads, before anything is frozen,
  reserved or launched — and again at deck composition, so a hand-built
  Testbench cannot bypass it — naming the fragment path and line, because
  it competes with the definition the harness emits ahead of the fragment
  include and would make the recorded PVT tuple ambiguous. Everything else
  stays supported: ordinary custom parameters, expression or comment
  *uses* of the reserved names (`.param ratio='vdd_val/2'` reads the
  harness's value), and subcircuit-local parameters — a `.param` inside a
  `.subckt` ... `.ends` body, or on the `.subckt` line itself. Move an
  intended supply/temperature choice to `nominal_supply_v` /
  `supply_tolerance` / `temperatures_c`, whose manifest `params` collision
  check this extends.

  A corner-matrix manifest must also carry at least one executable limit in
  `checks`; omitted, empty and description-only checks are rejected at load
  time (before any simulator launch or evidence reservation). A
  measurement-only experiment declares `"evidence": {"record_kind":
  "characterization", "data_provenance": "..."}`; its successful report reads
  `CHARACTERIZED` (status `characterized`), never "all spec checks satisfied".

## Running it

This package has no command-line entry point. From `sim/`:

```
python3 -m sg13g2.campaign run <experiment-slug>
```

See [`sim/README.md`](../README.md#running) for the other subcommands and
where a run writes.

### Which corners a run uses

1. `--corners a,b,...` on the command line, when given;
2. otherwise the testbench manifest's `corners` array (`tb.json`), e.g.
   `"corners": ["mos"]` or a set the block registered with
   `register_corner_set()`;
3. otherwise, when the manifest has no `corners` key, the generic
   `corners.DEFAULT_CORNER_SET` (the five MOS corners).

A name that is neither a registered corner nor a registered corner set is
refused before any evidence is reserved or any deck is submitted.

### Toolchain preflight

`sg13g2.campaign` checks `sim/toolchain.json` before it composes a deck.
Malformed pins are never bypassable. Drift (PDK revision mismatch or unknown
revision, ngspice below the floor or unparseable, Python below the floor)
refuses the run unless `--allow-toolchain-drift` is given, and a recorded
run then lists the drift in its Environment section. A missing or
comment-only pin file keeps the unpinned semantics.

### Recording a subset of the PVT matrix

The mandated matrix is at least three process corners at this block's
temperatures and supplies (see the edits below), with every
process/temperature/supply tuple present (`report.matrix_conformance`). A
**recorded** run whose selected points fall short of that is refused unless
it carries a nonblank `--subset-reason`. The reason is recorded verbatim as
the record's `Justification:` line; it documents an intentional limitation
and does **not** turn the run into full-matrix evidence — the record still
says "Subset of the mandated PVT matrix" with its gaps, and evidence review
judges whether the reason is adequate. `--no-write` runs record nothing, so
they explore reduced grids freely.

**`--supersedes <record-id>`** links a corrected record to the one it
replaces. On a recorded run the value must name a finished record of the same
experiment, `sim/<slug>/records/<record-id>.md`, or the run is refused before
anything is created.

### Frozen inputs

`testbench.load()` reads `tb.json` and the netlist fragment once; parsing,
validation and the recorded hashes all derive from those captured bytes.
A manifest that `extends` another is captured as the merged JSON, so its
frozen copy needs no source beside it. `testbench.freeze()` writes them to a
run-owned `frozen/` directory, so editing `testbench/` mid-run cannot mix
circuit revisions into a grid or make a record hash later bytes.

`harness/` needs no third-party dependencies — everything above is Python
standard library, so it runs the same way in a fresh agent container as on a
developer box, once `sim/pdk.json` points it at an installed PDK and
`ngspice` is on `PATH`.

## Edits this block made in place (SG13G2, issue #4)

- `testbench.py`: issue #63 added the `extends` manifest key, the generic
  loader addition the mismatch twins use. `rx-mismatch` and `tx-mismatch`
  each state only what differs from the bench whose fixture they share
  (their own name and description; for `tx-mismatch` also its claim and
  seeding note) and `extend` the `rx-diff` / `tx-line-drive` manifest, so
  their stimulus, measures, limits and parameters are the source bench's
  own, edited once (`tests/test_testbench.py`).
- `corners.py`: `FAMILIES = ("moslv", "moshv", "res")` and the five built-in
  corners carry one IHP-Open-PDK section per family (`mos_tt` … `mos_sf` with
  `res_typ`), the one PDK-specific edit the scaffold asks for. Block-specific
  corners and the corner-matched `*_mismatch` twins are registered by
  `sg13g2.corners`, not added here.
- `corners.py`: the mandated axes are this block's ratified grid, −40 / 25 /
  125 °C and the USB 3.0–3.6 V VDD33 window in place of the generic ±10 %,
  so `report.matrix_conformance` judges that grid as the full matrix.
- `sim/sg13g2/deck.py` composes the decks shipped through `klt sim`: IHP spreads a corner over three libraries, loads its
  PSP103 / r3_cmc models with `pre_osdi` control lines, and the fleet's deck
  transport requires `$PDK_ROOT` spelling instead of absolute paths. The
  reserved-name checks and measurement parsing are still the harness's.
- Issue #33: removed the scaffold's `cli.py` (`list` / `run` / `selftest`)
  and the code only it reached (`runner.compose_deck` / `run_point` /
  `run_grid`, `testbench.discover`, `corners.sabotage`,
  `toolchain.format_drifts`). It composed decks from one model library, so it
  could not simulate this block's benches. `sg13g2.campaign` is the one entry
  point, and calls `corners.check_unique_artifact_ids` itself. A future
  scaffold update must not reintroduce these.
- Issue #66: removed the scaffold's relative-spread checks and per-axis
  sensitivity. No manifest used the `max_spread_pct`, `min_spread_pct`,
  `min_spread_pct_by_axis` or `max_spread_pct_by_axis` check keys, so the
  harness no longer carries them: a manifest that names one is rejected
  at load as an unknown check key, and `report.build_record()` no longer
  returns a `sensitivity` table. `summarize()` keeps its overall
  `spread_pct`, which the Markdown record renders. A future scaffold
  update must not reintroduce these; a bench that must assert a
  measurement moves with one axis restores the feature from git history.

## Why extend in place rather than fork this package per block

The five/eight-corner sweep, the deck-composition mechanics, the
toolchain-drift guard, and the append-only record writer are identical work
across every open-PDK analog canary this scaffold produces. A block that
forks this package and diverges immediately loses the ability to pull a
future core fix (a `report.py` or `toolchain.py` bug
fix) without a manual merge. Extending through the documented extension
points — subclassing, registration functions, injected callables — keeps
that path open.

## Migration: per-point artifact filenames (product#218)

Per-point deck/log names are `<process>_<temp>c_<supply>v.{spice,log}`. The
supply used to be fixed at two decimals, so 1.801 V and 1.804 V both wrote
`tt_27c_1.80v.*` and overwrote each other. The supply now keeps at least two
decimals and as many more (up to six) as the value needs: `1.80`, `1.62`,
`1.98` are unchanged (the default grid's names and order are identical),
while `1.801` becomes `tt_27c_1.801v.*`. Only grids with sub-0.01 V supply
resolution see new filenames. Consumers that rebuild names by hand should
read `corner_id` (or the record's `deck`/`log` links) instead. Already
recorded artifacts are not renamed or rewritten. A grid in which two points
still share an id is rejected up front (`sg13g2.campaign` exits 1 on
`corners.DuplicateArtifactError`) before anything is written or submitted.

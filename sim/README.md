# `sim/`

xschem + ngspice testbenches and **append-only** results, on the SG13G2
1.2 V LV core rail.

Six experiments backing the four first-class rows of
[`README.md`'s target specification](../README.md#target-specification-ratified--dr-0002)
(the offset-σ *and* noise rows each have two, deliberately — see below):

| experiment | row it backs | method |
|---|---|---|
| [`comparator-offset-mc/`](comparator-offset-mc/) | Offset σ (**lower bound**, front end only) | Monte Carlo on SG13G2's `mos_*_mismatch` per-instance local-mismatch models, `dc` sweep against the loop-broken `comparator_dut_analog` reduced sub-model |
| [`comparator-offset-transient-mc/`](comparator-offset-transient-mc/) | Offset σ (**whole latch**, strobe → decision) | Monte Carlo on the same `mos_*_mismatch` models, transient digital-staircase sweep against the un-reduced `comparator_dut` topology |
| [`comparator-preamp-noise/`](comparator-preamp-noise/) | Input-referred noise (**reportable lower bound**, front end only) | `.noise`, total integrated output noise ÷ measured DC gain, against the loop-broken `comparator_dut_analog` reduced sub-model |
| [`comparator-transient-noise/`](comparator-transient-noise/) | Input-referred noise (**compliance path**, whole latch) | `TRNOISE`-injected transient decision statistics against the un-reduced `comparator_dut`, converted to σ by probit inversion |
| [`comparator-regeneration/`](comparator-regeneration/) | Decision time vs. overdrive, **metastability** | transient overdrive ladder, τ extracted from it |
| [`comparator-kickback/`](comparator-kickback/) | **Kickback** | 1 kΩ source impedance *and* a floating high-Z input |

`comparator_dut` has no DC-resolvable operating point (DR-0001 Decision §3),
so the reduced sub-model was DR-0001's own named interim path for the offset
and noise rows (Consequence 2) rather than a design choice made from
scratch. In both pairs the reduced-sub-model bench stays committed alongside
the whole-latch one — see
[`comparator-offset-transient-mc/README.md`](comparator-offset-transient-mc/README.md#relationship-to-comparator-offset-mc)
(offset) and
[`comparator-transient-noise/README.md`](comparator-transient-noise/README.md#retain-not-retire-comparator_dut_analog)
(noise) for why retiring it was considered and rejected on each row's own
evidence.

The two noise benches are **not** peers: `CLAUDE.md` requires the noise floor
to come "from transient-noise runs with seeds and run counts committed", and
[DR-0002](../spec/decision-records/0002-target-spec-ratification.md)
([#12](https://github.com/2AMLogic/sg13g2-comparator/issues/12) /
[PR #18](https://github.com/2AMLogic/sg13g2-comparator/pull/18)) names
transient noise as that row's compliance evidence path and the `.noise`
number as a *reportable lower bound*.
`comparator-transient-noise/` is therefore the row's compliance measurement;
`comparator-preamp-noise/` is the lower bound it is calibrated against.

Metastability and kickback are first-class rows here, not appendices, per
[`CLAUDE.md`](../CLAUDE.md).

**`klt sim` corner verification (T1 item 5, issue #62).**
[`klt-corner-verification/`](klt-corner-verification/) re-measures every
DR-0002 row against the same schematic DUT as `klt sim` corner-matrix
envelopes over the full 45-point grid. It runs on the batch fleet, and
`sim/kltsim/grade.py` grades it literally against DR-0002. It is a separate
evidence trail in `klt`'s own envelope format: it does not relabel or replace
the six experiments above, whose records stay as they are. It also adds two
measurements those benches never made: a direct Q_kick (DR-0002 Row 4's open
item, validated against a known-charge fixture) and a full-cycle average
power. See its README for the verdicts and how
they differ from DR-0002's. The same directory holds the issue #80 `dut_ib` bias-point sweep
(campaign `20261009-issue80`): a Pareto table of decision time, tau, offset,
noise and power against bias, the basis for a later Row 5 power bound. It
proposes no bound.

**`klt yield` evidence for the statistical rows (T1 item 6, issue #63).**
[`klt-yield/`](klt-yield/) turns the committed whole-latch offset and noise
populations of the campaign above into `klt yield` reports, one measurement per
PVT point (45 populations per row, never pooled), with the ratified
statistics carried beside the yield numbers. One command regenerates it:
`python3 sim/run_klt_yield.py generate`; `check` verifies it without the
engine. It runs no simulation. The N = 60 reports render item 6 `unmet` /
`undersized_sample`; issue #167 added a larger offset-only campaign
(`klt-corner-verification/campaigns/20261010-n200`, N = 200 per PVT point,
requested with `build --offset-n 200`, size-estimated with `estimate
--offset-n 200` before submission) whose `klt yield` report item 6 now cites
and renders `met`. See the README for what the reports do and do not
establish.

**Whole-latch offset across a common-mode band (issue #79).**
[`comparator-offset-cm-band/`](comparator-offset-cm-band/) runs the whole-latch
offset staircase at `dut_vcm` − 50 mV, `dut_vcm` and `dut_vcm` + 50 mV as three
paired `klt sim` campaigns on the batch fleet (same seeds, same draws per
point). It is **characterization**: DR-0002 ratifies the offset row at
`dut_vcm` only and no whole-latch common-mode range, so nothing there is a
compliance verdict.

**Memory / hysteresis (issue #159).** [`comparator-memory/`](comparator-memory/)
compares the fourth decision's switching boundary after three +50 mV and after
three -50 mV conditioning strobes (both histories in one netlist and one
simulator invocation; deterministic 10 uV search over +/-50 mV; 45 PVT points;
long-reset and short-reset controls), all on the batch fleet. Latest record:
[`campaigns/20261010-08e31bed1.md`](comparator-memory/campaigns/20261010-08e31bed1.md) (evidence bytes in the artifact store; manifest `manifests/artifacts/comparator-memory-20261010-08e31bed1.manifest.json`).
It is **characterization, not compliance**: no spec row is added or changed. It
establishes that the two history-conditioned boundaries agree to within the
10 uV brackets at every point; it does **not** establish absence of memory,
because the short-reset sensitivity control FAILED (the bench did not
demonstrate it can resolve a deliberately induced shift).

**Decision time across a common-mode band (issue #164).**
[`comparator-decision-cm-band/`](comparator-decision-cm-band/README.md) reruns the
issue #62 `regeneration` bench at `dut_vcm` - 50 mV, `dut_vcm` (reproduction
gate) and `dut_vcm` + 50 mV as three 45-point `klt sim` campaigns on the batch
fleet, graded against the unchanged DR-0002 Row 3 bounds. Evidence for the
DR-0004 candidate CM-range row; no row is ratified or edited by it.

**Kickback residue across a common-mode band (issue #165).**
[`comparator-kickback-cm-band/`](comparator-kickback-cm-band/README.md) runs the
issue #62 kickback bench at `dut_vcm` - 50 mV, `dut_vcm` (bit-identical
reproduction gate against `20261009-d73a9ac`) and `dut_vcm` + 50 mV as three
45-point `klt sim` campaigns on the batch fleet. Evidence for the candidate
DR-0004 CM row; the Row 4 residue bound is applied unchanged and Q_kick is
reported, not graded. Campaign directories are sparse-checkout units like the
other `campaigns/` trees.

**Clock-edge, strobe-width and supply-disturbance sensitivity (issue #173).**
[`comparator-clock-supply-sensitivity/`](comparator-clock-supply-sensitivity/README.md)
characterizes the whole latch against 500 ps / 2 ns clock edges, 5 / 15 ns
strobes and +/-50 mV supply steps (45-point regeneration grid, 20-point paired
offset grid, N = 16 draws) on the batch fleet. Characterization only; no row is
changed.

**Integration-node capacitance tradeoff (issue #497).**
[`comparator-integration-capacitance/`](comparator-integration-capacitance/README.md)
measures whether matched added capacitance at the input-pair drains can
close Row 2 within the Row 3c limit (Phase 2 of #479). Candidate settings
are structural DUT netlists (`comparator.spice` plus two matched capacitor
pairs) bound by name/path/sha256 in each bench body and re-derived from
today's schematic by both builder and grader. At 36.27 nV/√Hz, the lowest
18-point mean noise was 1.022 mV rms at 2 fF per side. All three tested
settings (1, 2 and 4 fF) exceeded the 1.0 mV screen and kept the worst
Row 3c delay below 2.0 ns. None advanced to full-grid grading.
[Revised screen table](klt-corner-verification/campaigns/20261121-issue497/capacitance-r2.md).

Plus one supporting confirmation, not a spec-row bench:

```
sim/device-mismatch-confirm/
                          issue #6: confirms SG13G2's LV MOS models carry
                          per-instance local mismatch (Monte Carlo evidence,
                          not just a PDK-model reading) -- see its own
                          README.md for the finding and methodology. This is
                          what makes the Monte Carlo evidence path (rather
                          than the sensitivity-analysis fallback) the right
                          one for comparator-offset-mc above.
```

> **Current status: the device under test is the DR-0001 schematic, and the
> spec table it is scored against is ratified by
> [DR-0002](../spec/decision-records/0002-target-spec-ratification.md).**
> Ratified is not met — DR-0002 records the rows the current design misses:
> the noise row at Target on the whole-latch compliance path, the decision-time
> stretch at the `ss` points, and the power stretch; the offset row's Target
> is met on the whole-latch measurement with its Stretch missed at 27/45
> points. DR-0002 also names the residual evidence gaps rather than hiding
> them: the noise compliance figure is itself still a lower bound (the
> regeneration stage's own noise is not yet injected), and the offset
> whole-latch number covers the differential axis only. `sim/dut.json` binds
> [`design/comparator.spice`](../design/comparator.spice) (`provenance:
> schematic`), regenerated from the xschem sources in
> [`design/`](../design/) per
> [`spec/decision-records/0001-comparator-topology.md`](../spec/decision-records/0001-comparator-topology.md):
> a single-tail StrongARM dynamic latch on `sg13_lv_nmos`/`sg13_lv_pmos`.
> Records made against it are no longer placeholder-banner'd, and they are
> the evidence DR-0002 rests on: the `20260916-*` re-founded and drafted-era
> records (`spec/porting-plan.md`'s third step in this chain, now taken), plus
> the whole-latch `20260917-*` / `20260921-*` records the two PRs after
> (#23 / PR #33 and #24 / PR #40) committed — folded into DR-0002's Rows 1–2
> by issue
> [#36](https://github.com/2AMLogic/sg13g2-comparator/issues/36) ahead of its
> two-key review. Their own
> Claim text still says they are "NOT evidence toward
> `README.md#target-specification`" — correct when written, superseded by
> DR-0002; `sim/` is append-only, so that text stays as-is rather than being
> rewritten. Earlier `provenance: placeholder` records made against
> [`sim/dut/placeholder_comparator.spice`](dut/) remain committed
> (append-only) and still carry their own banner. See
> [`sim/dut/README.md`](dut/README.md) for the full binding history and the
> `comparator_dut_analog` reduced-sub-model caveat.

## Cold start

Everything is stdlib Python plus ngspice; there is no virtualenv to create.

```bash
# 1. Install the pinned PDK (see sim/pdk.json for the exact release tag +
#    tarball sha256), e.g. via klayout-tools' scripts/fetch-ihp-sg13g2.sh,
#    laid out open_pdks-style as PDK_ROOT/ihp-sg13g2:
export PDK_ROOT=/path/to/pdk-root
export PDK=ihp-sg13g2

# 2. Install ngspice 46 or newer, built with OSDI support (Debian/Ubuntu:
#    apt-get install ngspice).

# 3. Build the OSDI device models (PSP103 MOS, r3_cmc resistors) IHP-Open-PDK
#    ships as Verilog-A source, not prebuilt binaries -- a one-time step per
#    PDK install, checksum-pinned OpenVAF-Reloaded compiler, no third-party
#    .osdi binary ever downloaded (sim/harness/README.md "OSDI preflight"):
sim/tools/build-osdi.sh

# 4. Verify PDK, OSDI models, tools, pins and the DUT interface contract:
python3 sim/run_corners.py --check-env

# 5. Smoke the whole command surface -- one nominal point per bench, seconds:
./sim/characterize.sh smoke

# 6. Prove the HARNESS itself works, including the sabotage negative control:
./sim/selftest.sh

# 7. Reproduce every committed record (full 45-point PVT grid per bench):
./sim/characterize.sh characterize
```

`source sim/env.sh` exports the same PDK environment the harness resolved, so
an interactive `ngspice` or `xschem` session sees exactly what the runner
does.

If your PDK lives somewhere unusual, either set `SG13G2_PDK_PATH` (or the
conventional `PDK_ROOT` + `PDK` pair) or write a git-ignored
`sim/pdk.local.json`.

## Backend readiness

Every sim-dependent item (post-layout re-run, corner matrix, Monte Carlo
yield, aggregated characterization) needs the PSP103 OSDI model to elaborate.
As of the committed pex attempt
([`comparator-pex/README.md`](comparator-pex/README.md#why-nothing-simulated))
neither backend a `klt sim` leg can run on does so:

| backend | blocker | observable symptom |
|---|---|---|
| local | ngspice-42 supports OSDI v0.3; the PDK's `psp103.osdi` targets v0.4 (`ngspice_min_major: 46` in [`toolchain.json`](toolchain.json)) | `pre_osdi` prints `NGSPICE only supports OSDI v0.3 but ".../psp103.osdi" targets v0.4!`; `--check-env` reports `toolchain: DRIFT` (floor 46, installed 42) |
| batch fleet | runner image is klt 0.5.0, client is 0.7.0, and 0.5.0 has no `osdi_preload` | `options.osdi_preload` refused for `--backend batch`; with `stage_model_inputs: true` the job fails in seconds with `batch_runner_version_mismatch` |

The batch row is a tool gap already filed upstream (klayout-tools#2901,
#2851); the local row is a worker-spec gap (ngspice version), not a klt one.

**Preflight before submitting any grid** (a 45-point submit against a broken
backend only repeats the one-corner failure 45 times):

```bash
python3 sim/run_corners.py --check-env      # toolchain must not report DRIFT
klt sim --backend batch --format json sim/comparator-pex/requests/regeneration.nominal.json > <report.json>   # one corner
```

The regeneration request sets `osdi_preload`, so today the batch probe is
refused client-side and never reaches the fleet; that refusal is the expected
failure. A pass means *unblocked* only once both the refusal and the runner
version mismatch have cleared.

**Unblocked when** either the worker spec provides ngspice >= 46 (a change to
the worker spec in 2AMLogic/2am `infra/aws/loom-worker/`, not a host change),
or the fleet runner image reaches a klt that supports `osdi_preload`.

**A batch path that does work (issue #62, 2026-10-09).** The
[`klt-corner-verification/`](klt-corner-verification/) campaign ran
the full grid on the batch fleet and produced graded envelopes. It avoids both
blockers in the table: it submits with the **CI-pinned** client (klt
`0.5.0+ge8ca621a6961`, from a venv in the worktree; the host's 0.7.0 is not
used), so client and runner versions match. It also needs no
`osdi_preload`: every netlist body carries its own `.control` block that
`pre_osdi`-loads the runner image's baked OSDI models
(`/opt/pdk/ihp-sg13g2/libs.tech/ngspice/osdi/`), which is the workaround
documented in `sim/kltsim/build.py` (klayout-tools#2666). The envelopes record
ngspice 46 on the runner. This route does not unblock the local row, and it is
not the `osdi_preload` request form the pex leg uses. Adapting the pex leg to
it is #61's call.

The same route ran the issue #81 whole-latch noise campaign
([`comparator-transient-noise-full/`](comparator-transient-noise-full/)): the
internal-noise hook it uses is documented in
[`dut/README.md`](dut/README.md) "Optional internal-noise hook".

**If a preflight fails:** record the failure verbatim as an append-only
attempt, as the committed pex attempt does. Do not relax the spec, do not pass
`--allow-toolchain-drift` to manufacture evidence, and do not fall back to a
locally launched grid.

## Characterization report (T1 item 8)

`sim/characterize.sh` is a harness; the aggregated per-row report is a separate,
simulation-free step (issue #64):

```bash
./sim/characterize.sh report          # regenerate sim/characterization/20261009-d73a9ac-schematic-r5/
./sim/characterize.sh report check    # re-hash every indexed source; fail if anything is stale
```

A grader change re-mints the report directory (the sha256 of every grader source,
`sim/kltsim/grade.py` and `sim/kltsim/populations.py`, is an indexed source);
`sim/kltsim/characterization.py` `REPORT_DIR_NAMES` names the current
one (`-r5` for the combined grader from issues #497 and #558). Earlier revisions stay as history.

The declared-contract loaders (`sim/kltsim/declared_n.py`,
`sim/kltsim/bias_probes.py`) are deliberately not indexed grader sources:
they share one chain-loading loop (`sim/kltsim/declared_contract.py`,
issue #452) that mirrors the frozen `grade.load_campaign` without editing it,
and `sim/kltsim/tests/test_grade.py`'s `CampaignChainTests` per-loader
subclasses keep every loader's chain-check detection surface in step with
`grade`'s.

**Sample-population integrity (issue #245).** Before the offset and
transient-noise reducers use a klt per-corner summary, `sim/kltsim/populations.py`
(shared with `yield_reports.collect_populations`) requires each PVT point's
sample records to carry unique nonnegative integer `sample_index` values across
all envelopes, one base corner id, exactly the declared N records, and a summary
whose `n + errored` equals those records. A point failing this supplies no
compliance value (INCOMPLETE, point-specific reason); a numerical miss at
another trusted point still reports FAIL.

Report directories are append-only evidence. `report` into an existing
directory succeeds only when every existing artifact is byte-identical to the
regeneration (an identical rerun); otherwise it fails before writing anything.
A changed generator, DUT or grader is not permission to rewrite a historical
report: select a new report directory and repoint the manifest item 8 citation.
A partially populated directory is completed by creating only the missing files.

Stdlib `python3` only: no PDK, ngspice, `klt` or batch submit. It reads one
explicitly named committed campaign (`REPORT_CAMPAIGN`, default
`20261009-d73a9ac`; never "newest"), grades it with the committed
`sim/kltsim/grade.py` (read-only, so the DR-0002 reduction rules are not
duplicated and the campaign is not rewritten), requires the result to equal the
campaign's committed `grading.json`, and writes `input-index.json` (evidence
paths, sha256 digests, DR-0002 bounds, DUT identity, grader digest), `report.json`,
`report.md` (every DR-0002 row and sub-bound: value, unit, Target/Stretch bound
and verdict, binding point, population, statistical basis, sources) and the
generic `envelope.json` (`t1_item: 8`). The envelope's `status` mirrors
bounded-Target compliance of the schematic DUT (today `fail`: Rows 2 and 4a),
not report generation; FAIL, INCOMPLETE, GAP, INVALID_DUT, REJECTED_EVIDENCE,
REPORTED and NOT SPECIFIED stay distinct. Stale, tampered, non-finite or
inconsistent inputs are refused and write nothing. The manifest pins the hash of
`input-index.json`; see `manifests/README.md`, "Item 8". Unit tests:
`PYTHONPATH=sim python3 -m unittest kltsim.tests.test_characterization`
(also run by the `kltsim` discover step in "What CI runs").

## Derived report pairs (grading, noise-full, comparison, ibsweep)

`grade` (`grading.{json,md}`), `noise-full` (`noise_full.{json,md}`),
`ibsweep` (`ibsweep.{json,md}`) and the `compare` / `probe-compare`
subcommands of `run_clock_supply_sensitivity.py`, `run_offset_cm_band.py`,
`run_decision_cm_band.py` and `run_kickback_cm_band.py`
(`comparison.{json,md}`) write append-only evidence through the one planned-byte writer
`sim/kltsim/artifacts.py` (also used by `build` and `characterize.sh report`).
Both members are composed in memory first, then:

- an existing member with different bytes (or a symlink / non-regular file)
  refuses the whole pair with exit 1 before anything is written, including a
  conflict only in the second member;
- an identical rerun is a no-op that keeps bytes and timestamps;
- a partial pair whose existing member matches is completed by exclusive
  creation of the absent file; a concurrent writer is never clobbered (no
  whole-set rollback is promised after such a race).

`--check` on each command is the read-only twin: exit 0 only when every member
exists and equals a fresh regeneration; missing, stale or unsafe members exit 1.
It creates no file or directory.

A changed grader, renderer or analysis is not permission to edit a historical
report. Publish it in a NEW namespace, leaving the original campaign inputs and
reports untouched, e.g.
`... grade --campaign ID --report-dir sim/<new-dir>` (likewise `compare --series
ID --report-dir DIR`, `noise-full --campaign ID --report-dir DIR`, `ibsweep
--campaign ID --report-dir DIR`). Inputs are
always read from `--campaign`/`--series`; the new `grading`/`comparison` JSON
and Markdown cite the original directory (`source_campaign_dir` /
`source_series_dir`), and `noise_full.json` carries `campaign`. There is no
force switch.

Committed pairs vs later renderer changes (issue #440, classified 2026-11-15 on
`f24d7281c`): five committed pairs predate a later, purely additive renderer or
grader change, so their `--check` exits 1 while their committed bytes stay
authoritative -- the ratified "publish in a NEW namespace" case above, not a
defect. In every one of them zero leaves were removed and zero committed values
changed; they are deliberately NOT re-published.

| pair | `--check` | why the fresh render differs |
|---|---|---|
| `grade --campaign 20261009-d73a9ac` | 1 | predates the #107 provenance bookkeeping (`chain_problems`, `chain_checked.*`) |
| `grade --campaign 20261010-n200 --offset-n 200` | 0 | reproduces when graded with its declared N (without `--offset-n` the historical N = 60 contract correctly rejects it, exit 1) |
| `ibsweep --campaign 20261009-issue80` | 1 | predates the #267 mirror-probe coverage keys (`mirror.{complete,points_valid,points_expected}`, +21 JSON leaves); since issue #440 its swept points grade clean again -- the false `REJECTED_EVIDENCE` regression is fixed and `ibsweep.md` is byte-identical again |
| `noise-full --campaign 20261009-issue81` | 1 | predates the transient-noise uncertainty basis (`grid_mean_se_fully_correlated_bound`, `shared_draw_*`, `grader_notes`, `provenance_status`) |
| `run_offset_cm_band.py compare --series 20261009-5185f52` | 1 | predates the repeat-control accounting (`controls.repeat[].{expected_draws,missing_draws,rejected_draws,verdict}`) |
| `run_clock_supply_sensitivity.py compare --series 20261011-ce8cb93` | 1 | predates per-condition coverage (`offset.*.coverage.*`) |
| `run_decision_cm_band.py compare --series 20261011-94b6bc5b4` | 0 | reproduces |
| `run_kickback_cm_band.py compare --series 20261011-165` | 0 | reproduces |
| `run_kickback_cm_band.py probe-compare --series 20261108-405-probe` | 0 | reproduces |
| `run_kickback_cm_band.py probe-compare --series 20261114-415-forceddc` | 0 | reproduces |

## Reproducing one record

Every record ends with the exact command that regenerates it. It is always:

```bash
python3 sim/run_corners.py <experiment-slug> -j 8
```

A re-run mints a **new** record; it never overwrites one already committed.
This is enforced, not assumed: see "Run-identity reservation" below.
`sim/` is an evidence trail, not a status page.

## Pinned toolchain

[`sim/toolchain.json`](toolchain.json) pins the toolchain and the harness
**checks it before simulating**, refusing to run on a mismatch (override with
`--allow-toolchain-drift`, which then stamps the drift into every record made
under it).

| pin | value | checked? |
|---|---|---|
| IHP-Open-PDK release | `0.3.0` | **exact** — the release IS the device models |
| ngspice | ≥ 46 (major), OSDI-capable | floor |
| Python | ≥ 3.9 | floor |
| xschem | `3.4.7` | CI job `netlist-regeneration` only (`design/README.md`); never by the runner |
| OpenVAF-Reloaded (OSDI compiler) | `v24.0.1mob`, checksum-pinned | checked by `sim/tools/build-osdi.sh` at build time, not by the corner runner |

PDK variant: **ihp-sg13g2**, set in [`sim/pdk.json`](pdk.json).

## Corner grid

SG13G2's `cornerMOSlv.lib` is already a self-contained global process switch
for LV MOS — no `gf180mcu`-style multi-family bundle is needed. Full
definitions and rationale, including the full divergence table from
`gf180-comparator`'s harness: [`sim/harness/README.md`](harness/README.md).

| axis | points |
|---|---|
| process | `tt`, `ff`, `ss`, `fs`, `sf` (the default `mos` set, mismatch off); the same five with mismatch on (`mos_mismatch`) for the two Monte-Carlo offset benches (`comparator-offset-mc`, `comparator-offset-transient-mc`) |
| temperature | −40 °C, 27 °C, 125 °C |
| supply | 1.08 V, 1.20 V, 1.32 V (1.2 V ± 10 %) |

**45 points**, full factorial, per recorded run. Corner ids are
`<process>_<temp>c_<supply>v`, e.g. `ss_-40c_1.08v`, `tt_mismatch_27c_1.20v`.

There is no resistor-corner promotion yet: the placeholder DUT's load is an
ideal SPICE resistor, not a PDK resistor subckt — a tracked extension point
(`sim/harness/corners.py`'s module docstring), not a silent omission.

## Directory convention

```
sim/<experiment-slug>/
  README.md                       method, provenance, and what was NOT ported
  testbench/tb.json               manifest: analyses, measurements, checks
  testbench/<name>.spice          netlist FRAGMENT (harness owns models/OSDI/.temp/.control)
  records/<record-id>.md          the evidence record   <- append-only, committed
  records/<record-id>.json        the same, machine-readable          (stored)
  corners/<record-id>/<corner-id>.log   raw ngspice output, one per PVT point (stored)
  netlist-snapshots/<record-id>.spice   DUT + fragment exactly as simulated (stored)
manifests/artifacts/<experiment-slug>-<record-id>.manifest.json   <- committed
```

Since issue #318 the three "(stored)" members of a new record are written to
the fleet artifact store, not to git: the paths above are the `name`s their
manifest gives them. Records minted before #318 keep all four members in git.
See "Stored evidence" below.

`<record-id>` is `<UTC-YYYYmmdd-HHMMSS>-<short-sha>-<token>`, where `<token>`
is 6 random hex digits (issue #110). Records minted before #110 have no
token (`<UTC-YYYYmmdd-HHMMSS>-<short-sha>`) and keep their IDs unchanged.

### Run-identity reservation (issue #110)

Every `run_corners.py` run **exclusively reserves** its record ID before it
writes any deck or log (`harness/report.py` `reserve_run`):

1. A candidate ID is minted from the timestamp, commit and a fresh token.
2. The candidate is skipped if **any** member of its bundle already exists:
   `records/<id>.md`, `records/<id>.json`, `netlist-snapshots/<id>.spice`
   or `corners/<id>/`. Orphans left by a crashed run (logs without a
   record, or a stray snapshot) occupy the ID the same as a finished record.
3. The ID is claimed with an atomic `mkdir` of `corners/<id>/` (evidence
   runs only; since #318 that directory is in the git-ignored staging tree
   `sim/.work/.stage/<slug>/sim/<slug>/`, and the ID is also refused if the
   committed record or its manifest already exists), then of a private
   scratch dir `sim/.work/<slug>/<id>/`. If
   either already exists, another run owns it. This run undoes only the
   empty directory it just created and retries with a new token. After 32
   failed attempts it refuses with exit code 5 and simulates nothing.

After reservation:

- Each raw log is created with exclusive mode before the point's deck is
  written or ngspice starts, so an existing log is never replaced.
- `write_record` checks the record, JSON twin and snapshot before writing
  any of them, then creates each one exclusively. If any already exists, it
  raises `EvidenceCollision` (exit 5). The existing bundle stays
  byte-identical.
- Cleanup removes only this run's own scratch dir. It never touches another
  run's scratch, nor this run's `corners/<id>/` logs.

**Recovery is always a new run ID.** If a run is refused or crashes, do not
delete, edit or reuse the occupied bundle. Re-run the command and a fresh ID
is reserved. An interrupted run's partial `corners/<id>/` stays as an
append-only trace of the attempt. Commit it as such or leave it uncommitted,
but never write into it again.

## Record format

Every record states, in its header, everything needed to judge or reproduce
it:

- the **claim** it substantiates (or, today, that it substantiates the
  harness and not a spec row);
- the **DUT** — id, provenance (`placeholder` / `schematic` / `extracted`),
  path and sha256;
- the **testbench** fragment and manifest sha256s;
- the **commit**, flagged loudly if the working tree was dirty — a
  dirty-tree record is not citable;
  Git provenance (commit, dirty paths) is captured and verified ONCE before
  the run reserves its identity or simulates, checking every git exit code;
  the same commit is used for the record id and the record. An
  evidence-writing run **refuses to start** (exit 6) if git is missing, times
  out, fails, or returns an invalid commit. `--no-write` exploration still
  works with provenance explicitly `unknown`; evidence writes outside a
  working Git checkout therefore require no-write mode;
- the **PDK** variant and release version, and the **toolchain** observed,
  plus any accepted drift;
- the **OSDI model-byte identity** (sha256 inventory, re-checked after the
  grid; exit 8/9 if unreadable or changed) and whether a local build receipt
  matches it — identity only, not authenticity (`harness/README.md`
  "OSDI identity, loadability and authenticity");
- the **corner matrix** actually run and how many points completed;
- for a Monte-Carlo record, the **seed, draw count and σ derivation**
  (`CLAUDE.md` requires all three);
- the full per-corner result table, the grid spread, the per-axis corner
  sensitivity, the verdict, and the reproduction command.

Raw per-corner ngspice logs are kept with the record, so a reader can check a
number against the tool's own output rather than against a table somebody
transcribed. Records minted before issue #318 commit them (`.gitignore`
un-ignores `sim/*/corners/**/*.log`); newer ones store them, and the record's
"Stored evidence" table names each log's sha256.

## Stored evidence

New evidence bytes go to the fleet artifact store; git keeps a manifest and a
Markdown summary (issue #318, implementing 2AMLogic/2am#5562; decision record
[`318-manifest-store-rebaseline.md`](../spec/decision-records/evidence-size/318-manifest-store-rebaseline.md)).
**Evidence bytes are private and manifests are public** (operator decision
1.1, 2026-10-22): a manifest is safe in this public repo, and only callers
the broker admits can fetch what it names.

- **Corner-runner records.** `python3 sim/run_corners.py <bench>` writes the
  bundle into `sim/.work/.stage/` (git-ignored), stores the JSON twin,
  netlist snapshot and per-corner logs with `klt artifact put`, then commits
  `manifests/artifacts/<bench>-<record-id>.manifest.json` and
  `sim/<bench>/records/<record-id>.md`. The record ends with a "Stored
  evidence" table (name, size, sha256 per object). Zero-byte files cannot
  be stored and are listed there as empty.
- **Campaigns and other outputs.** Write them to scratch (`sim/.work/...` or
  outside the repo), then
  `python3 sim/run_store_evidence.py <bench> <run-id> <dir> --summary <summary.md>`.
  It commits `manifests/artifacts/<bench>-<run-id>.manifest.json` and
  `sim/<bench>/campaigns/<run-id>.md` (`--kind` picks another protected
  directory).
- **Configuration** is the environment only, read by `klt`:
  `KLT_ARTIFACT_BROKER` (broker base URL) and, optionally,
  `KLT_ARTIFACT_REPO`. There are no defaults, and none is written in this
  repo. There is no bucket setting: a manifest `uri` is the logical
  `artifact:<key>`, which only the broker resolves (operator ruling H1,
  2AMLogic/2am#5553), so a public manifest names no storage location. The
  writer and `check_artifact_manifests.py` refuse any other scheme. `klt`
  must be klayout-tools `7e3561f` or later (PR #4070), the first revision that
  writes `artifact:<key>`. `klt` reports no commit, so the writer checks the
  behaviour: it hands `klt artifact verify` an offline probe manifest with a
  legacy bucket-naming `uri` and requires `klt` to refuse it. That client is
  separate from the signoff/layout build pinned in `manifests/klt-pin.json`,
  which is unchanged.
- **Fail closed.** If the broker is unset, unreachable or refuses, or `klt`
  lacks the verb or is older than `7e3561f`, `run_corners.py` refuses before
  simulating (exit 10). A
  put that fails after the grid also exits 10. In both cases nothing goes
  under `manifests/` or `sim/`, and the staged bytes stay in
  `sim/.work/.stage/`. There is no option to commit the bytes instead.
  `--no-write` exploration needs no store.
- **Verify by hash.** `klt artifact get <manifest>#<name> -o <out>` fetches
  one object and re-hashes it. `python3 scripts/check_artifact_manifests.py
  verify <manifest>...` re-hashes every entry against the manifest and the
  broker's key and reports `ok`, `missing`, `size_mismatch`, `hash_mismatch`
  or `key_mismatch` (exit 3 on any failure, 2 if the broker cannot be
  reached). CI runs `check_artifact_manifests.py check --tree <sha>`: schema,
  and no stored object also committed. CI cannot reach the broker, so it
  does not hash-verify and says so.

## What CI runs

PDK-dependent benches are not run in CI: they need the IHP-Open-PDK
checkout plus ngspice/OpenVAF, so they stay contributor-run with their
results committed as records. The harness's own unit tests
(`sim/harness/tests/`, pure stdlib, no PDK) do run in CI as the
`harness-unit-tests` job in `.github/workflows/ci.yml`; locally:

```bash
PYTHONPATH=sim python3 -m unittest discover -t sim -s harness.tests -p 'test_*.py'
```

The same job also runs a read-only freshness check of the post-layout
`klt pex` adapter inputs (`comparator-pex/dut/`, `comparator-pex/requests/`)
against the schematic, `dut.json` and the source benches, also stdlib only.
Commands and regeneration:
[`comparator-pex/README.md`](comparator-pex/README.md#freshness-check-ci-and-intentional-regeneration).

## Append-only evidence guard

`sim/` results are append-only, and CI enforces it (issue #116): the
`append-only-evidence` job in `.github/workflows/ci.yml` runs
`scripts/check_append_only_evidence.py` (stdlib only, no PDK).

**Protected:** every file under `sim/characterization/<report-id>/` (aggregated
characterization reports, issue #155), and every file under `sim/<bench>/{records,corners,netlist-snapshots,campaigns,reports}/`
for any bench name (matched by path component), including campaign request
JSON, copied DUTs, generated decks, probes, failed attempts, and
`comparator-pex/reports/`, plus every stored-evidence manifest
`manifests/artifacts/*.manifest.json` (issue #318). A protected path present at the base must exist at
the head with the same blob ID and mode; additions are always fine. Edits,
deletions, type/mode changes, and moves *away* from a protected path fail (a
move is a deletion plus an addition; moving a file *into* a protected
directory, or copying evidence unchanged, passes).

**Not protected (mutable sources):** `sim/*/testbench/`,
`sim/klt-corner-verification/benches/`, `sim/comparator-pex/{dut,requests}/`,
harness/adapter code, READMEs, the signoff manifests under `manifests/`, and
`layout/comparator/{comparator.pex.spice,pex_report.json}`.

**Comparison modes (CI):** pull request -- `git merge-base base head` to the
actual PR head SHA; push to main -- event `before` to `after` (empty tree if
`before` is all zeros); workflow_dispatch -- `HEAD^` to `HEAD`, a last-commit
audit only; merge queue (`merge_group`, issue #470) -- the event's `base_sha`
(the target-branch tip the group was built on) to `head_sha` (the trial-merge
commit) directly, so the queued merge result is audited against the base it
will actually land on. Missing revisions fail the job (exit 2), never skip.
Exit 1 means a violation or an invalid exception registry. Locally:

```bash
python3 scripts/check_append_only_evidence.py --base "$(git merge-base origin/main HEAD)" --head HEAD
python3 -m unittest discover -s scripts/tests -p 'test_*.py'
```

**Exceptions:** there is no bypass flag or environment override. A deliberate,
justified change needs an entry in `sim/evidence-exceptions.json` *and* a
tracked decision record under `spec/decision-records/*.md` containing a fenced
`json` block with the identical authorization tuple. Each entry authorizes
exactly one old-path transition (no globs, prefixes, or traversal; unique
paths; deletions use null `new_oid`/`new_mode`):

```json
{"version": 1, "exceptions": [{
  "path": "sim/comparator-offset/records/example.json",
  "old_oid": "<40-hex blob id at base>", "old_mode": "100644",
  "new_oid": "<40-hex blob id at head, or null>", "new_mode": "100644",
  "decision_record": "spec/decision-records/0004-example.md",
  "reason": "why this evidence must change"
}]}
```

The decision record must contain a fenced json block with the same
`path`, `old_oid`, `old_mode`, `new_oid`, `new_mode`. Stale entries never
authorize a different base blob or destination. Reviewers judge the
rationale in the record as well as the change.

## Evidence size budget

Committed evidence dominates repository size, so growth is bounded by a
machine-checked contract (issue #132). The `append-only-evidence` job runs
`scripts/check_evidence_size.py --tree <target sha>` (stdlib only) against
`sim/evidence-size-budget.json`. Bulk-storage policy (compression versus
external storage) is out of scope; this only measures and caps growth.

**Before review.** Run `python3 scripts/check_evidence_size.py --tree HEAD` on
the final commit; the PR states that SHA, exit status (0 ok, 1 violation, 2
error) and size; re-run after any HEAD change. A failure is fixed by
storing the evidence; there is no exception route. No Python: say local validation is unavailable and
cite the passing `append-only-evidence` CI for that commit (skipped is not
success).

**Measured against manifests (issue #318).** The ceiling was suspended
from 2026-10-20 (`spec/decision-records/evidence-size/312-suspend-evidence-size-ceiling.md`)
and is enforced again: new evidence bytes are stored (see "Stored evidence"),
so the budget now governs what a run commits, which is a manifest under
`manifests/artifacts/` (outside `sim/`, not counted) and a summary under
`sim/<bench>/` (counted), plus source growth. The budget was re-baselined at
`main` with `exceptions` cleared
(`spec/decision-records/evidence-size/318-manifest-store-rebaseline.md`); the
old exception records stay as history. Ordinary source changes under `sim/`
are not counted (the #276 case). A committed blob that pushes a new unit
past the new-unit ceiling, or the evidence units past the total, fails. The checker still
supports a `suspended` block (report-only, exit 0 on a breach) for an
operator ruling; none is set.

**Accounting.** Bytes are Git blob sizes from `git ls-tree -rl <tree>` of the
named commit/tree -- not working-tree or pack sizes. The checker reports
repo and `sim/` totals plus per **evidence unit**: the entry
`sim/<bench>/<records|corners|netlist-snapshots|campaigns|reports>/<name>`
(a campaign/run directory or one record/report file). A missing or
non-numeric size fails closed (exit 2): no blob filters. The checker
refuses a partial clone up front (`extensions.partialClone` or a
`remote.<name>.promisor` remote: exit 2) and runs git with
`GIT_NO_LAZY_FETCH=1`, so a missing blob is an error, not a lazy fetch (CI run
38029844566 hung that way). A shallow clone is accepted.

**Baseline and grandfathering.** The budget records the baseline commit
(`4c0db1c86...`: 115,641 blobs / 587,974,295 B repo, 114,687 blobs /
567,379,629 B under `sim/`; issue #318, superseding the issue #132 baseline
`2c6002775...`) and the bytes of every existing unit. An existing
unit may not exceed its recorded bytes (grandfathered at exactly that size).

**Thresholds.** Allowance = 10% of baseline `sim/` bytes rounded up to the next
MiB: ceil(10% x 567,379,629 B / 1,048,576) = 55 MiB = 57,671,680 B.
* total ceiling = baseline `sim/` bytes + allowance = 625,051,309 B, compared
  against the sum of the evidence units only (issue #323): `*.py`, tests and
  docs under `sim/` never count;
* a unit not in the baseline (a new campaign) is capped at the same 57,671,680 B.
The checker validates the derivation; changing the percentage or resetting the
baseline is a reviewed change to `scripts/check_evidence_size.py` plus a
decision record, not a quiet edit of the JSON. Regenerate numbers for a new baseline with
`python3 scripts/check_evidence_size.py --tree <commit> --emit-budget <commit>`.

**Exceptions are retired (issue #323).** Raising the ceiling one decision
record per PR is over
(`spec/decision-records/evidence-size/323-retire-incremental-evidence-size-raises.md`).
The checker fails if the budget's `exceptions` is non-empty, if
`sim/evidence-size-exceptions/` exists, or if an `*evidence-size-exception*.md`
record is not marked superseded by that record. No bypass flag or environment
override exists. An overage is fixed by storing the evidence bytes (see
"Stored evidence") and committing the manifest. End state: once the remaining
committed evidence is migrated to the store (follow-on under
2AMLogic/2am#5553), the cap and checker are removed.

**Sparse CI checkouts.** Every job in `.github/workflows/ci.yml` checks out
only its explicit, audited inputs (non-cone patterns, never a `filter:`).
Caveat: `actions/checkout` silently adds `--filter=blob:none` whenever its
`sparse-checkout:` input is set (an empty `filter:` cannot undo it); jobs reading
only inside their cone use it, harmlessly. The `append-only-evidence` job measures blob
sizes, so it must be a complete clone: its checkout has `fetch-depth: 0` and
**no** `sparse-checkout:` input, and the next step applies its patterns with
`git sparse-checkout set --no-cone --stdin` (failing with exit 2 if the clone
is partial). Cones (each must hold the job's complete
transitive inputs):

| Job | Inputs beyond its own scripts |
|---|---|
| signoff-manifest-parity | `ci.yml`, `scripts/check_{klt_pin,signoff_report,readme_claims}.py`, `scripts/tests/test_item5_spec_rows.py` (issue #478 verdict regression, run by its own step), `manifests/`, `layout/`, `design/`, `sim/comparator-pex/` (the manifest-cited item 7 `klt pex` report and the schematic-side inputs it names), the manifest-cited `sim/klt-corner-verification/campaigns/20261009-d73a9ac/*.{json,jsonl,spice}` (both item 5 envelopes' pinned bodies), `sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/kickback.envelope.json` (the passing-kickback fixture that regression cites), `sim/klt-yield/` (the item 6 report and the samples document signoff re-hashes) |
| layout-reproducibility | `layout/`, `design/comparator.spice`, `manifests/klt-pin.json` |
| harness-unit-tests | `ci.yml` (read by the lint preflight), patterns: `sim/{harness,kltsim,comparator-pex,dut,klt-yield,characterization}/`, `sim/{run_*.py,dut.json,tools/build-osdi.sh,tools/regen_reverse_control.py}`, `sim/comparator-{regeneration,kickback,memory,offset-transient-mc,transient-noise}/testbench/`, `sim/comparator-transient-noise/{*.py,records/20260921-154729-41cbc7f.md}`, `sim/comparator-transient-noise-full/*.py`, `sim/device-mismatch-confirm/*.py`, `scripts/`, `sim/klt-corner-verification/{benches/,rows.json}`, `campaigns/`: `20261009-issue78/fixture/`, `20261009-issue92/full_w8_l034/grading.json`, `20261009-issue92/full_w8_l034/kickback.{envelope.json,body.spice}` (the archived uninitialized 8 um grid the issue #634 decision-qualified report reads beside its own), `20261115-issue92-bias/full_ib10_sw20lat6/grading.json` (also the #498 load-width screen control), `20261115-issue92-bias/scr_ib10_sw20lat6/*.{json,jsonl,spice}` (issue #497 capacitance control/baseline reads); `sim/comparator-integration-capacitance/candidates/*.spice` (issue #497 candidate references), `{20261009-d73a9ac,20261010-n200}/*.{json,jsonl,spice}`, `20261009-issue80/ib_{2.5,5,7.5,10,15,20,40}uA/*.{json,spice}`, `20261009-d73a9ac/smoke/offset_mc-mismatch-vs-negctrl.envelope.json`, `20261010-n200/smoke/offset_mc-preflight-seed-mismatch.envelope.json`; `sim/comparator-offset-cm-band/campaigns/20261009-5185f52/{vcm-m050,vcm-nom,vcm-p050}/{*.spice,*.request.json}`; `sim/comparator-kickback-cm-band/campaigns/20261011-165/{vcm-m050,vcm-nom,vcm-p050}/{kickback.body.spice,kickback.envelope.json}`, `sim/comparator-kickback-cm-band/campaigns/20261108-405-probe/{comparison.json,comparison.md,vcm-m050/kickback.body.spice}`, `sim/comparator-kickback-cm-band/campaigns/20261108-405-probe/{vcm-m050,vcm-nom,vcm-p050}/kickback-*.{envelope.json,request.json}`, `sim/comparator-kickback-cm-band/campaigns/20261114-415-forceddc/{comparison.json,comparison.md,{vcm-m050,vcm-nom,vcm-p050}/kickback-*.{envelope.json,request.json}}`; `manifests/{sg13g2-comparator,t1-signoff-report,klt-pin}.json`, `manifests/artifacts/comparator-pex-20261206-issue61-qkick.manifest.json` (the Row 4a statement's test ties its record to the stored envelope's hash), `manifests/artifacts/comparator-pex-20261206-issue61-pavg.manifest.json` (the same for the Row 5b statement), `manifests/artifacts/comparator-pex-20261206-issue61-offsetmc.manifest.json` (the offset record tests tie the 11 per-point records of 2026-12-06 to their stored envelopes' and requests' hashes), `spec/decision-records/{0002-target-spec-ratification,0003-evidence-state-update-rows-1-4-5}.md` (the rows the pex statement tests quote), `design/`, `layout/{tests/,common_sg13g2.py}`, `layout/comparator/{*.py,erc_report.json,pdk_drc_report.json,comparator.gds,pex_report.json}` |
| netlist-regeneration | `design/`, `sim/harness/`, `sim/pdk.json` |
| append-only-evidence | `scripts/`, `ci.yml`, `sim/evidence-{exceptions,size-budget}.json`, `spec/decision-records/` (the size and manifest checks read blobs from the target commit, not the working tree) |

A new input a job starts reading must be added to its patterns in the same
change. `scripts/tests/test_sparse_checkout.py` proves the cones: it builds a
clean clone of `HEAD` per job with the same semantics `actions/checkout`
applies to that job's `with:` block (implied `blob:none` filter over `file://`
for a `sparse-checkout:` input, complete clone otherwise) and runs the job's
exact `run:` commands, including the narrowing step (tests skipping because an
input is outside the cone fail). It also asserts that every job running the
size checker gets a complete clone, and that the size step exits 2 quickly in
a `blob:none` clone. The two jobs needing the pinned `klt` run there only when it is first on
`PATH`; otherwise they are skipped locally and proven by real CI.

The harness job's lint population is guarded by
`scripts/check_lint_population.py` (issue #216): it derives the intended set
from git's tracked inventory and fails naming every omitted path before ruff
runs. The sparse-cone tests add negative controls.

Reproduce locally:

```bash
python3 scripts/check_evidence_size.py --tree HEAD
python3 -m unittest discover -s scripts/tests -p 'test_*.py'
# pinned klt jobs too: python3 -m venv /tmp/v && /tmp/v/bin/pip install \
#   "klayout-tools @ git+https://github.com/2AMLogic/klayout-tools@<manifests/klt-pin.json commit>" klayout==0.30.10
# PATH=/tmp/v/bin:$PATH python3 -m unittest scripts.tests.test_sparse_checkout
```

## Rules

- **No claim without a testbench.** A number that is not in a record under
  `sim/` is not a result.
- **PVT corners on every recorded result.** A single-corner run is a smoke
  test and writes no evidence.
- **`sim/` is append-only.** Add records; never edit or delete one.
- **A placeholder measurement is never a spec claim.** The provenance stamp
  is the mechanism, not the etiquette.
- **Do not relax a check to make a result pass.** A check that is wrong gets
  a documented recalibration citing the record it was calibrated from — the
  convention every `min_spread_pct_by_axis` floor here already follows.

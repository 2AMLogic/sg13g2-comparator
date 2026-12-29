# `klt-yield/`: `klt yield` evidence for the statistical DR-0002 rows (T1 item 6)

> **Update (issue [#167](https://github.com/2AMLogic/sg13g2-comparator/issues/167)):
> item 6 now cites the larger campaign `campaigns/20261010-n200/` (see
> "Larger offset campaign (N = 200)" below) and renders `met`. Everything
> below this note describes the N = 60 campaign `20261010-d73a9ac`, which is
> kept unchanged, still passes `check`, and is no longer the cited one.**

Issue [#63](https://github.com/2AMLogic/sg13g2-comparator/issues/63). The
Monte Carlo evidence in `sim/comparator-offset-mc/`,
`sim/comparator-offset-transient-mc/` and the whole-latch `klt sim` campaign
`sim/klt-corner-verification/campaigns/20261009-d73a9ac/` is real, but `klt
signoff` item 6 accepts one kind of evidence: a `klt yield` JSON report. This
directory mints those reports from the committed campaign. It runs **no
simulation** (nothing new is submitted to the batch fleet) and edits no source
envelope.

## Larger offset campaign (N = 200), issue #167

What was run, and where:

| step | command | where |
|---|---|---|
| size estimate (before submission) | `python3 sim/run_klt_corner_verification.py estimate --offset-n 200` | local, git only |
| seed/mismatch preflight (N = 4, mismatch on vs off, `tt` 1.2 V 27 C) | `fleet-smoke ... --n 4` into `campaigns/20261010-n200/smoke/` | batch, job `klt-sim-a82d00356e9b`: distinct mismatch seeds, spread 4.24 mV with mismatch, exactly 0 without |
| the grid | `build --campaign 20261010-n200 --bench offset_mc --offset-n 200`, then `run` (5 process parts x 45/5 PVT points x 200 draws = 9,000 units) | batch, jobs `klt-sim-a610e88262ca` (tt), `-baf15b090f40` (ff), `-7d2da164281f` (ss), `-eef2fb7c986d` (fs), `-c59c423d02f7` (sf); client = the campaign pin `0.5.0+ge8ca621a6961`; all 1800/1800 corners pass the validity gates |
| grading | `grade --campaign 20261010-n200 --offset-n 200` | local, stdlib |
| yield evidence | `python3 sim/run_klt_yield.py generate --campaign-id 20261010-n200 --source sim/klt-corner-verification/campaigns/20261010-n200 --offset-n 200 --rows offset` | local, pinned native engine |

Selection is explicit: `--offset-n` declares the draw count (the saved
requests must carry exactly it; a wrong or undeclared N is a chain problem
and `check` rejects an `--offset-n` that disagrees with the campaign's own
declaration) and `--rows offset` analyses the offset row only, so no noise
population is run or re-analysed and none is cited. The N = 60 default and
the both-rows form are unchanged byte for byte (a unit test regenerates the
historical index and compares).

Result, from the report itself and recorded under `declared` in `index.json`:

- 45 populations, each exactly 200 attempted / 200 usable, no exclusions, 200
  distinct recorded sample seeds each, never pooled.
- The pinned engine reports `sample_size.verdict = sufficient` at all 45
  points (required N 183, observed half-width below the 0.01 target), and the
  derived over-limit control `detected` at 45/45.
- Zero observed failures of the +/-15 mV window at any point. As in the N = 60
  report this is a lower bound ("at least 98.17 % at 95 % confidence"), not
  proof of 100 % yield. No yield target is ratified, so none is declared.
- The ratified Row 1 statistic (3 x population sigma net of staircase
  quantization) is a separate number, worst 11.41 mV at `ff_125c_1.08v`
  against the unchanged 15 mV Target (Stretch 8 mV still fails, as before).
  Several populations are flagged non-normal by the engine's own warnings;
  the empirical estimate is the reported one.
- Issue [#82](https://github.com/2AMLogic/sg13g2-comparator/issues/82) is not
  settled by a larger sample; its discrepancy warning is carried in the index.
- The campaign unit is 61,709,133 B and needed an exact budget exception,
  `spec/decision-records/0005-offset-n200-evidence-size-exception.md`.

Reproduce / verify (the host `RUSTC_WRAPPER` may point at an absent
`sccache`; clear it for the one-off source build of the native extension):

```bash
RUSTC_WRAPPER= python3 sim/run_klt_yield.py check --campaign-id 20261010-n200 \
  --source sim/klt-corner-verification/campaigns/20261010-n200 --offset-n 200 --require-cited
```

### The same workflow at the DR-0004 band edges (#577)

The 0.55 V and 0.65 V edges reuse this offset-only N = 200 form unchanged, each
under its own campaign id, from a staged (stored) source campaign whose
requests carry `dut_vcm` overridden to the edge's absolute common mode:
`campaigns/20261201-577-vcm-m050-n200/` and `campaigns/20261201-577-vcm-p050-n200/`.
Each holds the `klt yield` report, this index, and an `edge-report.{json,md}`
with every corner's quantization-corrected 3sigma and its one-sided upper
confidence bound (per corner and Bonferroni-simultaneous). Verify with the
source restored to its staged path (see
`sim/comparator-offset-cm-band/campaigns/20261201-577-vcm-*-n200.md`):

```bash
KLT_YIELD_CMD='uvx --from "klayout-tools[yield]==0.9.2" klt' python3 sim/run_klt_yield.py check \
  --campaign-id 20261201-577-vcm-m050-n200 --source sim/.work/issue-577/20261201-577-vcm-m050-n200 \
  --offset-n 200 --rerun
```

### The same workflow on the 8 um input pair (#634)

The draft DR-0033 candidate reuses this offset-only N = 200 form with the
issue #92 `XM1.w=8u XM2.w=8u` override on the inlined DUT, at `dut_vcm`:
`campaigns/20261207-issue634-offset-n200-w8/`. It holds the `klt yield` report,
this index, and a `population-report.{json,md}` with every corner's
quantization-corrected 3sigma, its one-sided upper confidence bound (per
corner and Bonferroni-simultaneous), its per-draw yield and the engine's
Anderson-Darling verdict, skewness and kurtosis. 44/45 populations have 200
usable draws, so the grade is INCOMPLETE; the simultaneous bound is above
15 mV at the five 125 C / 1.08 V corners. Verify with the source restored to
its staged path (see
`sim/klt-corner-verification/campaigns/20261207-issue634-offset-n200-w8.md`):

```bash
python3 sim/run_offset_population.py yield --campaign 20261207-issue634-offset-n200-w8 \
  --root sim/.work/issue-634 --yield-campaign 20261207-issue634-offset-n200-w8 --check
```

## Verdict

**Item 6 is cited and renders `unmet` / `undersized_sample`.** The pinned
`klt signoff` refuses a report whose own `sample_size.verdict` is
`insufficient`. Every one of the 45 offset populations is: N = 60 draws with
zero failures gives a 95 % Clopper-Pearson lower bound of 94.0 %, and `klt
yield`'s default precision target (interval half-width 0.01) needs N = 183.
Nothing here relaxes that target, declares a yield target the spec does not
ratify, or reads zero failures at N = 60 as 100 % yield. The negative control
is declared and `detected` at all 45 points. Reaching `met` needs a larger
campaign at the same ratified seeds-and-N discipline or a ratified
statement of the precision wanted; both are out of scope here and are not
claimed.

## The statistical rows

| DR-0002 row | Ratified statistic | What the `klt yield` report holds | Cited for item 6 |
|---|---|---|---|
| 1 Offset | 3 x population sigma of `vos_mv`, net of the 3 mV staircase's `step^2/12`, worst PVT point <= 15 mV (Stretch <= 8 mV) | per PVT point (N = 60): the fraction of `vos_mv` draws inside +/-15 mV, Clopper-Pearson interval, normal fit and Cpk, derived over-limit negative control | yes (`offset.yield.json`) |
| 2 Noise | grid-wide mean of the per-point two-rung probit-slope sigma, <= 1.0 mV rms (Stretch <= 0.6) | per PVT point and rung (N = 80): the fraction of 0/1 trials that resolve in the correct direction at +/-1 mV overdrive (`hit_plus >= 0.5`, `hit_minus <= 0.5`); `hit_zero` is the injection guard and is not a yield measurement | no (`noise.yield.json`) |

A yield is **not** either ratified statistic:

- The per-draw +/-15 mV fraction is not the quantization-corrected 3-sigma
  criterion. Both appear together in `index.json` (`ratified_statistic`,
  recomputed here and required to equal the existing grader's value at all 45
  points). The worst point is 12.09 mV against the 15 mV Target.
- A Bernoulli hit fraction is not an input-referred noise sigma. The ratified
  noise statistic is in each point's `ratified_statistic`; its grid-wide mean
  is 1.289 mV against a 1.0 mV Target, which **fails**. The noise report
  declares no target yield and no negative control, so it is committed as
  evidence of the populations but is not cited, and nothing borrows the passing
  offset report to imply a noise claim.

## Reproduce

```bash
# One command: validates the source chain, derives the inputs, runs the pinned
# native engine, writes sim/klt-yield/campaigns/<id>/ (refuses an existing id).
python3 sim/run_klt_yield.py generate --campaign-id 20261010-d73a9ac

# Engine-free consistency check (what CI's unit tests run): inputs regenerate
# byte-for-byte from the source, hashes match the index, the manifest pin matches,
# and the index itself re-derives from the validated populations, the committed
# reports and the grader — every yield/interval number, ratified statistic
# (value and agreement flag, so a stored `true` cannot conceal a wrong number),
# population identity and completeness (point, source corner, seeds, attempted/
# usable/excluded), declared block, ratified summary, report settings, and the
# rendered index.md; each mismatch is reported with its JSON path (issue #255).
python3 sim/run_klt_yield.py check
# ... and re-run the engine, requiring byte-identical reports:
python3 sim/run_klt_yield.py check --rerun
```

Tool provenance (`index.json`'s `tool` block: reported version, command, pin
values) is read back as recorded history by `check`, not re-executed: the
checker never pretends to have run the historical invocation, and a superseded
campaign generated under an older pin still re-derives byte-for-byte. Verifying
the pinned engine itself — version against today's `manifests/klt-pin.json`,
known-answer preflight, byte-identical reports — is exclusively `--rerun`'s
job, which needs the native engine (see above).

The engine defaults to the pinned build,
`uvx --from 'klayout-tools[yield] @ git+https://github.com/2AMLogic/klayout-tools@<manifests/klt-pin.json commit>' klt`.
For a release pin (`klt_version` without `+g<sha>`, e.g. `0.8.0`) the command is
`uvx --from 'klayout-tools[yield]==<klt_version>' klt` and the PyPI wheel carries
the native extension. The `yield` extra is required (`klt yield` needs the `klt_yield_native` Rust
extension; the pinned git form builds it from source and needs a Rust
toolchain). Override with `--klt` or `$KLT_YIELD_CMD`. Before relying on any
output the workflow checks the reported version against `manifests/klt-pin.json`
and runs a known-answer sample set; a missing extension, wrong version or wrong
answer is an execution failure and writes nothing.

Tests: `PYTHONPATH=sim python3 -m unittest kltsim.tests.test_yield_reports`
(engine-free; runs in CI). The tests that execute the pinned native engine
(nominal equivalence against direct analysis, over-limit failure, control
detection, byte-identical re-run) are `kltsim/tests/engine_yield_reports.py`:
CI has no native extension and forbids skipped tests, so they are not
auto-discovered. Run them with `KLT_YIELD_CMD` set to the pinned engine; they
fail, never skip, without it:

```bash
KLT_YIELD_CMD='uvx --from "klayout-tools[yield] @ git+https://github.com/2AMLogic/klayout-tools@<commit>" klt' \
  PYTHONPATH=sim python3 -m unittest kltsim.tests.engine_yield_reports
```

## What is in a campaign directory

```
campaigns/20261010-d73a9ac/
  inputs/offset.samples.json   derived sample-set document, one measurement per PVT point
  inputs/noise.samples.json
  offset.yield.json            klt yield output, verbatim
  noise.yield.json
  index.json / index.md        report -> spec row / PVT point map
```

`index.json` records, per population: the source corner, the attempted, usable,
errored and inconclusive counts, every excluded draw with its reason, the
per-sample seed, the limits, confidence, the empirical yield with its interval,
the sample-size and negative-control verdicts, the per-measurement warnings,
and the ratified statistic. It also records the source envelope and request
hashes (the saved invocation chain `kltsim.grade` already validates), the tool
pin, and the report and samples hashes.

Provenance and exclusions:

- Source: campaign `20261009-d73a9ac` (`offset_mc` N = 60, `transient_noise`
  N = 80 per PVT point, base seed 20260916). The same `kltsim.grade` validation
  as the grader applies: request/invocation hash chain, DUT, supply and
  temperature probes, validity gates, malformed or duplicate measurement lists.
  A draw that fails it is **excluded and counted** (`errored` when no value,
  `inconclusive` when a value exists but is not trusted), never analysed; a
  population that is missing, duplicated, not N, or has fewer than 2 usable
  draws stops generation. All 45 + 45 populations are complete today: no
  exclusions.
- Deterministic (non-sampled) corners are ignored; the PVT populations are
  never pooled (the engine itself warns that a pooled estimate is a worst-case
  envelope, not a distribution anyone sampled).
- Original envelopes are read only and stay byte-identical. The derived
  `inputs/*.samples.json` are new files.
- Noise draws are not reproducible (ngspice-46 TRNOISE ignores klt's per-sample
  seed, klayout-tools#2963), so the recorded seeds identify samples, not
  noise streams.

## Negative controls

- **Derived over-limit control (the yield control).** Each offset population
  declares `negative_control`: the same draws plus a forced offset of twice the
  limit (30 mV), checked at generation to be entirely outside +/-15 mV. `klt
  yield` reports it `detected` at 45/45 points. The unit tests prove the control
  is derived from, and shifts, exactly the nominal draws, that a draw on the
  boundary is refused, that an in-limit "control" is `not_detected`, and that
  an over-limit population with a declared target yield makes the analysis
  `fail`.
- **Mismatch-off smoke (the injection control).** The committed smoke
  evidence `.../smoke/offset_mc-mismatch-vs-negctrl.envelope.json` (N = 4,
  `tt` 1.2 V 27 C) shows zero spread with mismatch models off and a non-zero
  spread with them on. It shows the injection mechanism moves the spread. It
  is **not** a known-bad yield control: the off population sits inside the
  limits. It is referenced from `index.json` by hash.
- Upstream `klt yield-samples` ([klayout-tools#2563](https://github.com/2AMLogic/klayout-tools/issues/2563),
  open as of 2026-10-10) is not assumed. The controls here are caller-derived
  sample-set documents consumed by the supported `klt yield` input; the
  nominal-equivalence tests analyse the real committed envelope directly
  (one base corner kept) and require the derived document to give an identical
  `n`, distribution, yield and capability.

## How signoff pins it

`klt yield` reports carry no `provenance`; the pinned `klt signoff` pins the
document named by the report's `samples` field, so the manifest's item 6
`content_hash` is the sha256 of `inputs/offset.samples.json`, not of the
report. The report was produced from the repo root so `samples` is a
repo-relative path. Because the native grader answers `undersized_sample`
before it compares pins, a stale pin is not visible in its output while the
item is `unmet`; `python3 sim/run_klt_yield.py check` (which unit tests run)
compares the manifest pin, the index and the files, and fails if any differs.
Tampering with the samples copy was verified to fail it.

## Limits and open questions

- **Realization and issue [#82](https://github.com/2AMLogic/sg13g2-comparator/issues/82).**
  This analyses the already-committed `klt sim` realization. That campaign's
  offset reads about 13 % above the DR-0002 historical record, and the
  cause (old harness loop versus new process) is undetermined. This work does
  not settle it and does not replace the ratified record.
- N = 60 per point is the ratified Row 1 basis; the yield-precision target is
  therefore unmet at every point (see Verdict).
- Row 2 noise is a lower bound in the DR-0002 sense (the regeneration stage's
  own noise is not injected); the Target already fails on the ratified statistic.
- Related, not blocking: #132 (evidence budgets and sparse CI) governs the
  size of this directory; klayout-tools#2960 and #2963 are the existing noted
  tool gaps for population statistics and the TRNOISE seed contract.

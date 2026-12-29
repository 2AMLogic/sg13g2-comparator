# Extracted whole-latch offset Monte Carlo: the 24 missing grid points and 10 re-runs, via the released client on batch, 2026-12-05 (issue #61, acceptance rows 1 and 3, partial)

The 45-point offset Monte Carlo grid now has data at **45 of 45** points, each compared on **60 of 60** samples
(`reports/mc-rollup.20261205.md`). Before this record 20 points had data, 9 of them with samples missing. Two things
made that one pass possible, and both are measured here rather than assumed: the batch fleet now accepts a **released**
client, and a 30-unit shard job of this bench runs in seconds, so a point is 2 to 4 shard jobs per side instead of 20.
**Nothing ran locally.** Each sigma below is a single-point Monte Carlo sigma; **no DR-0002 verdict** is claimed and
item 7 stays `unmet` (see "Not established").

## Live verification of the selected client (bounded probe, acceptance row 1)

Before any grid was submitted, the committed 3-sample probe request `requests/offset_mc.mc.probe.json` (tt / 27 C /
1.20 V, `monte_carlo.n` 3) ran end to end on the batch fleet from the released client. Record:
`reports/batch-mc-probe.offset_mc.20261205.json`.

- Client `klt 0.9.2` (git `046ba74652fc096bd97071fc3237f7159dd40183`), installed from PyPI as `klayout-tools==0.9.2`.
  It is the build `manifests/klt-pin.json` pins (`klt_version` 0.9.2, `klt_commit` `046ba746...`). The earlier
  per-point records in this directory name development clients (three carry no client field; their reports do).
- Fleet runner `runner_klt_version: 0.9.0`, `runner_compatibility: match`;
  `runner_request_features.status: supported` for `corners.params`, `options.osdi_preload` and
  `options.stage_model_inputs` (SG13G2 OSDI preload accepted). Engine ngspice 47 on the worker (`engine_host:
  worker`). Jobs `klt-sim-2acb7c52da75` (schematic, c7i.4xlarge, 10 s) and `klt-sim-e8ece96bb7ee` (extracted,
  m7i.4xlarge, 27 s), both Spot, both `done` exit 0.
- Envelope `status: pass`, 9 rows passed, 0 failed, 0 errored. Its 9 rows equal the 2026-10-31 probe
  (`batch-mc-probe.offset_mc.20261031.json`, dev client `0.8.1.dev897`) value for value, so the released client
  reproduces the development client's probe.
- How the client was chosen: this host's default `klt` is `0.10.1.dev488`, and its dry run warned that the runner's
  version could not be read before launch and that the runner refuses a client of a different major.minor. The
  fleet launch template `eda-batch-runner` (default version 14, created 2026-11-14) resolves to AMI
  `ami-09c14f55df4958cbd` (`eda-batch-runner-20261114-838a0d689f6f`), in place since 2026-11-14 and consistent
  with the runner klt 0.9.0 the 2026-11-14 record measured; every job below reports that same AMI and runner.

## Requests and run shape

The committed `requests/offset_mc.mc.json` was **not** edited (it is a derived file checked by `make_requests.py
--check`). Each run used a throwaway copy outside the repository tree with three axes restricted and the `netlist`
path made absolute; `monte_carlo` (N = 60, seed 20260916, `vary: mismatch`), `options.timeout_s` 900, the three
measurement cards and the OSDI preload are the committed request's, verbatim. The corners expand temperature-major,
supply-minor, so the corner order of each run is:

| run | process | temperatures (C) | `vdd_val` (V) | points | units per side | shard jobs per side | submitted request sha256 (first 12) |
|---|---|---|---|---|---|---|---|
| `tt-m40-132` | tt | -40 | 1.32 | 1 | 60 | 2 | `3105ae19b8d4` |
| `ff-108-120` | ff | -40, 27, 125 | 1.08, 1.20 | 6 | 360 | 12 | `5a72c517172c` |
| `fs-108-132` | fs | -40, 27, 125 | 1.08, 1.32 | 6 | 360 | 12 | `f95f671a3e8a` |
| `sf-108-132` | sf | -40, 27, 125 | 1.08, 1.32 | 6 | 360 | 12 | `e6a40993d220` |
| `ss-120-132` | ss | -40, 27, 125 | 1.20, 1.32 | 6 | 360 | 12 | `ce66f3dd7c99` |
| `ff-132-m40-125` | ff | -40, 125 | 1.32 | 2 | 120 | 4 | `c1aca3096f26` |
| `fs-120-27` | fs | 27 | 1.20 | 1 | 60 | 2 | `3cf17727382e` |
| `sf-120-m40-125` | sf | -40, 125 | 1.20 | 2 | 120 | 4 | `c8296a97f310` |
| `tt-125c-108-132` | tt | 125 | 1.08, 1.32 | 2 | 120 | 4 | `5d4fb0b34cd5` |
| `tt-108-m40-27` | tt | -40, 27 | 1.08 | 2 | 120 | 4 | `983c6c3d9aa4` |

The 34 points are 24 that had no record plus 10 re-runs of points whose earlier record was missing samples (the failed
tt / -40 C / 1.32 V run, and 45, 48 or 57 of 60 on the other nine). The first five runs cover 25 points: the 24 that had
no record and the failed tt / -40 C / 1.32 V re-run (the first run). The last five re-run the other 9 points. The 11 points already complete at
60 of 60 were **not** re-run. The full sha256 of each submitted request is in every per-point record
(`provenance.request_sha256`).

Command, for the first run; the others differ only in the request file, the output directory and
`--max-concurrent-jobs` (3):

```bash
uvx --from klayout-tools==0.9.2 klt pex layout/comparator/comparator.gds <request.json> \
  --deck sg13g2 --top comparator --pdk ihp-sg13g2 --pdk-root /home/ubuntu/share/pdk \
  --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss --backend batch \
  --max-units-per-job 30 --max-concurrent-jobs 4 --wait-for-capacity 600 \
  --outdir <out> -o <out>/comparator.pex.spice --format json \
  --envelope-out <out>/../envelope.submit.json --submit-only
# collect: the same command with --attach <out>/pex-submit.json in place of --submit-only, and no
# --wait-for-capacity (see "What went wrong"); --envelope-out <out>/../envelope.json
```

`--max-units-per-job` is 30, not the 3 of the earlier points. That is a client-side grouping only: the same units,
seed and measurement cards. The probe had measured 3 units in 27 s of job time, and in these runs every 30-unit job
finished in 14 to 64 s (schematic 14 to 52 s, extracted 27 to 64 s) on c7i, m7i or m6i 4xlarge Spot instances.
`--max-concurrent-jobs` was 4 on the first two submits and 3 on the others, to leave fleet capacity for other
work. The collect of the ff / 1.08 and 1.20 V run was invoked with 3, the value its envelope then records; a collect
launches nothing, so the flag had no effect there.

## What went wrong in the run

- Nothing was lost. 136 shard jobs, all `done` with exit code 0; no `batch_no_capacity`, no `lost_shard`, no
  `unfinished` leg; every envelope `status: pass` with 0 failed and 0 errored rows.
- The bare form `klt pex --attach <outdir>/pex-submit.json` was refused for the first run: the schema-2 manifest
  records `--wait-for-capacity 600`, and `klt sim --attach` rejects that flag ("attach launches nothing"). This is
  [klayout-tools#5683](https://github.com/2AMLogic/klayout-tools/issues/5683), reproduced here on the released
  0.9.2. The refusal consumed nothing (the manifest and both shard maps were byte-identical afterwards). Every
  collect therefore re-gave the layout, request and deck flags, without `--wait-for-capacity`. Each manifest was
  copied before its collect.

## Statistical basis

One PVT point per row; `vary: mismatch`; N = 60 requested and **60 compared** on both sides at every point; seed
20260916. Sigma is the sample (N-1) sigma of `vos_mv` over the 60 paired samples, quantized by the 3 mV `lowcount`
staircase, with about 9 % relative uncertainty. It is not a corner-matrix result and not a sigma of the grid.

**Seed scope (read this before comparing samples across records).** The request does not declare
`monte_carlo.seed_scope`, so klt's default `per_corner` applies: a sample's mismatch draw is keyed on the seed, the
**point's position in the submitted request's expanded corner list** and the sample index. The same PVT point
submitted alone therefore gets other dies than the same point submitted second in a two-point request, and `seed
20260916` alone does not reproduce a record. Each new record states its `corner_index_in_request` and the request's
corner order under `provenance.monte_carlo_seeding`. Two consequences, both visible in the data:

- Of the 10 re-runs, the 6 that were the first corner of their request reproduce the superseded record **exactly**
  (largest absolute difference 0 mV over every overlapping sample, on both sides where the old record had one). That
  is a same-seed check of the released client against six development clients and of 30-unit against 3-unit shards.
- The other 4 were the second corner of a two-point request, so they are a different 60-die draw of the same point:
  every sample differs from the superseded record. Their sigmas move by sampling amounts (table below), not by a
  client difference. Across the 45 grid points, two points with the same corner index agree on a median 44 % of
  their quantized samples (0 to 100 %); two points with different indices agree on a median 23 % (10 to 40 %).

| point | superseded record | old compared | corner index now (0-based) | sigma sch / ext, old (on its compared samples) | sigma sch / ext, new (all 60) |
|---|---|---|---|---|---|
| ff/-40C/1.32V | `batch-mc-offset-ff-40c-n60.20261031.json` | 57/60 | 0 of 2 | 2.93 / 3.34 | 2.93 / 3.27 |
| ff/125C/1.32V | `batch-mc-offset-ff-125c-132v-n60.20261101.json` | 45/60 | 1 of 2 | 3.15 / 3.42 | 2.95 / 2.95 |
| fs/27C/1.20V | `batch-mc-offset-fs-27c-n60.20261031.json` | 57/60 | 0 of 1 | 3.03 / 3.23 | 3.03 / 3.36 |
| sf/-40C/1.20V | `batch-mc-offset-sf-m40c-n60.20261103.json` | 57/60 | 0 of 2 | 2.99 / 3.31 | 2.99 / 3.32 |
| sf/125C/1.20V | `batch-mc-offset-sf-125c-n60.20261103.json` | 57/60 | 1 of 2 | 3.18 / 3.44 | 3.05 / 2.96 |
| tt/-40C/1.32V | `batch-mc-offset-tt-m40c-132v-n60.20261103.json` | 0/60 | 0 of 1 | 3.01 / none | 2.99 / 3.27 |
| tt/-40C/1.08V | `batch-mc-offset-tt-m40c-108v-n60.20261103.json` | 57/60 | 0 of 2 | 3.23 / 3.38 | 3.23 / 3.36 |
| tt/27C/1.08V | `batch-mc-offset-tt-108v-n60.20261101.json` | 57/60 | 1 of 2 | 3.26 / 3.50 | 3.00 / 3.04 |
| tt/125C/1.08V | `batch-mc-offset-tt-125c-108v-n60.20261103.json` | 57/60 | 0 of 2 | 3.43 / 3.74 | 3.43 / 3.78 |
| tt/125C/1.32V | `batch-mc-offset-tt-125c-132v-n60.20261103.json` | 48/60 | 1 of 2 | 3.08 / 3.54 | 2.94 / 2.96 |

(Old sigmas are restated per side over the samples both the old and the new record hold, so they can differ
slightly from the superseded report's paired-sample numbers. The failed tt / -40 C / 1.32 V record had no extracted
value at all.) The superseded files are kept unchanged and the roll-up lists them.

## Result (10 envelopes, all `status: pass`; 34 points, 60 of 60 samples each)

Per point, `vos_mv` in mV. `mean` is over the 60 samples of that side; `same` counts samples whose two sides fall on
one 3 mV step (within half a step of each other).

| point | compared | sigma sch | sigma ext | ratio | 3 sigma sch | 3 sigma ext | mean sch | mean ext | same | corner index (1-based) |
|---|---|---|---|---|---|---|---|---|---|---|
| ff/-40C/1.08V | 60/60 | 3.13 | 3.36 | 1.08 | 9.39 | 10.09 | +0.65 | -0.35 | 14/60 | 1 of 6 |
| ff/-40C/1.20V | 60/60 | 2.84 | 3.01 | 1.06 | 8.51 | 9.02 | -0.20 | -0.75 | 19/60 | 2 of 6 |
| ff/-40C/1.32V | 60/60 | 2.93 | 3.27 | 1.12 | 8.78 | 9.80 | +0.65 | -0.40 | 15/60 | 1 of 2 |
| ff/27C/1.08V | 60/60 | 3.64 | 3.32 | 0.91 | 10.91 | 9.97 | +0.80 | -0.30 | 13/60 | 3 of 6 |
| ff/27C/1.20V | 60/60 | 3.29 | 3.54 | 1.08 | 9.87 | 10.62 | -0.00 | -0.85 | 18/60 | 4 of 6 |
| ff/125C/1.08V | 60/60 | 3.71 | 3.75 | 1.01 | 11.13 | 11.25 | +0.65 | -0.65 | 18/60 | 5 of 6 |
| ff/125C/1.20V | 60/60 | 3.10 | 3.31 | 1.07 | 9.30 | 9.94 | +0.05 | -0.40 | 17/60 | 6 of 6 |
| ff/125C/1.32V | 60/60 | 2.95 | 2.95 | 1.00 | 8.85 | 8.84 | -0.00 | -0.95 | 17/60 | 2 of 2 |
| fs/-40C/1.08V | 60/60 | 3.23 | 3.36 | 1.04 | 9.70 | 10.09 | +0.60 | -0.35 | 14/60 | 1 of 6 |
| fs/-40C/1.32V | 60/60 | 2.84 | 3.03 | 1.07 | 8.52 | 9.09 | -0.10 | -0.85 | 19/60 | 2 of 6 |
| fs/27C/1.08V | 60/60 | 3.75 | 3.37 | 0.90 | 11.25 | 10.12 | +0.65 | -0.25 | 12/60 | 3 of 6 |
| fs/27C/1.20V | 60/60 | 3.03 | 3.36 | 1.11 | 9.09 | 10.09 | +0.65 | -0.35 | 15/60 | 1 of 1 |
| fs/27C/1.32V | 60/60 | 3.20 | 3.56 | 1.11 | 9.59 | 10.69 | -0.05 | -0.75 | 18/60 | 4 of 6 |
| fs/125C/1.08V | 60/60 | 3.84 | 3.76 | 0.98 | 11.52 | 11.28 | +0.60 | -0.60 | 16/60 | 5 of 6 |
| fs/125C/1.32V | 60/60 | 3.00 | 3.22 | 1.07 | 8.99 | 9.66 | +0.10 | -0.40 | 15/60 | 6 of 6 |
| sf/-40C/1.08V | 60/60 | 3.23 | 3.41 | 1.06 | 9.70 | 10.24 | +0.60 | -0.30 | 15/60 | 1 of 6 |
| sf/-40C/1.20V | 60/60 | 2.99 | 3.32 | 1.11 | 8.97 | 9.97 | +0.60 | -0.30 | 15/60 | 1 of 2 |
| sf/-40C/1.32V | 60/60 | 2.79 | 3.03 | 1.09 | 8.37 | 9.09 | -0.05 | -0.85 | 20/60 | 2 of 6 |
| sf/27C/1.08V | 60/60 | 3.63 | 3.28 | 0.90 | 10.88 | 9.84 | +0.65 | -0.25 | 13/60 | 3 of 6 |
| sf/27C/1.32V | 60/60 | 3.05 | 3.50 | 1.15 | 9.15 | 10.49 | -0.10 | -0.85 | 20/60 | 4 of 6 |
| sf/125C/1.08V | 60/60 | 3.68 | 3.75 | 1.02 | 11.03 | 11.25 | +0.60 | -0.65 | 20/60 | 5 of 6 |
| sf/125C/1.20V | 60/60 | 3.05 | 2.96 | 0.97 | 9.15 | 8.89 | +0.05 | -0.90 | 18/60 | 2 of 2 |
| sf/125C/1.32V | 60/60 | 2.95 | 3.07 | 1.04 | 8.84 | 9.20 | +0.10 | -0.45 | 17/60 | 6 of 6 |
| ss/-40C/1.20V | 60/60 | 3.14 | 3.33 | 1.06 | 9.42 | 9.98 | +0.60 | -0.25 | 14/60 | 1 of 6 |
| ss/-40C/1.32V | 60/60 | 2.68 | 3.03 | 1.13 | 8.03 | 9.09 | -0.10 | -0.85 | 19/60 | 2 of 6 |
| ss/27C/1.20V | 60/60 | 3.76 | 3.19 | 0.85 | 11.28 | 9.58 | +0.60 | -0.15 | 16/60 | 3 of 6 |
| ss/27C/1.32V | 60/60 | 3.05 | 3.57 | 1.17 | 9.15 | 10.72 | -0.05 | -0.70 | 19/60 | 4 of 6 |
| ss/125C/1.20V | 60/60 | 3.57 | 3.34 | 0.94 | 10.72 | 10.03 | +0.45 | -0.50 | 21/60 | 5 of 6 |
| ss/125C/1.32V | 60/60 | 3.09 | 3.13 | 1.01 | 9.27 | 9.39 | +0.25 | -0.35 | 19/60 | 6 of 6 |
| tt/-40C/1.08V | 60/60 | 3.23 | 3.36 | 1.04 | 9.70 | 10.09 | +0.60 | -0.35 | 14/60 | 1 of 2 |
| tt/-40C/1.32V | 60/60 | 2.99 | 3.27 | 1.09 | 8.97 | 9.80 | +0.60 | -0.40 | 14/60 | 1 of 1 |
| tt/27C/1.08V | 60/60 | 3.00 | 3.04 | 1.01 | 9.00 | 9.13 | +0.00 | -0.80 | 19/60 | 2 of 2 |
| tt/125C/1.08V | 60/60 | 3.43 | 3.78 | 1.10 | 10.30 | 11.34 | +0.75 | -0.45 | 13/60 | 1 of 2 |
| tt/125C/1.32V | 60/60 | 2.94 | 2.96 | 1.01 | 8.83 | 8.89 | +0.15 | -0.90 | 16/60 | 2 of 2 |

Read together with the 11 points kept from the earlier records (`reports/mc-rollup.20261205.md`), the 45-point grid
spans, per point:

- schematic sigma 2.68 to 3.84 mV (mean 3.18), extracted sigma 2.95 to 3.78 mV (mean 3.34);
- extracted over schematic ratio 0.85 to 1.17, above 1 at 37 of 45 points, mean 1.06;
- largest extracted 3 sigma 11.34 mV (tt / 125 C / 1.08 V), largest schematic 3 sigma 11.52 mV (fs / 125 C / 1.08 V).

Each point's extracted 3 sigma is below the quoted DR-0002 Row 1 Target of 15 mV. No ratio is further from 1 than
about 1.3 standard uncertainties of a ratio (roughly 13 %, from two sigmas at 9 % each), so **no per-point
schematic-versus-extracted sigma difference is established**, and no DR-0002 verdict follows: the roll-up's `within`
column only restates the comparison, the 11 earlier points came from development clients, and item 7 requires a
cited full-grid `klt pex` report.

Three observations that are not verdicts:

- The extracted mean of `vos_mv` is negative at all 34 points (-0.15 to -0.95 mV) while the schematic mean lies
  between -0.20 and +0.80 mV, the same sign and size as the static thresholds in the transient-noise records. It is
  a layout-induced systematic offset, not a sigma.
- The extracted sigma is the larger one at 37 of 45 points. The direction is consistent, but the points are not
  independent (next bullet) and the per-point excess is within sampling uncertainty, so whether the extraction adds
  offset mismatch is **not established** by these records.
- Per-point sigmas are correlated across points that share a corner index, because those points evaluate the same 60
  dies at different PVT. Differences between two points' sigmas are therefore not independent evidence about the
  PVT points.

Data: one record per point, `batch-mc-offset-<proc><temp><vdd>-n60.20261205.json`, in the same shape as the earlier
per-point records (all 180 rows, both sides), plus one additive `provenance` block naming the client, the fleet jobs,
the request hash and the corner index. The full envelopes are not committed. `pass` on a row only says both sides
produced a value; no tolerance is applied.

## Extraction model and body-bias disclosure (quoted from the envelopes; `...` marks an omission)

- `body_bias.status: "biased"`, 0 unbiased devices, `unbiased_pmos_body_nets: []`.
- Extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47` from
  `layout/comparator/comparator.gds` with `--deck sg13g2 --top comparator --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss`;
  64 devices, 18 nets; the same hash 43 of the 45 roll-up records carry (two early ones state no hash).
- `extraction.model.resistance`: "single lumped series resistance per net, distributed as a star across that net's
  device terminals (issue #592) -- not a per-segment, distributed RC ladder, *unless* `--distributed-rc` names this
  net via `--critical-net` ...".
- `extraction.model.capacitance`: "net-to-ground for every net's own (non-coupled) area/perimeter, plus net-to-net for
  the vertical-overlap coupling `coupling` describes below -- a coupled net pair gets a direct capacitor between their
  two hub nodes, not just capacitors to the deck's ground/substrate net".
- `extraction.model.coupling`: "vertical overlap (crossover) unconditionally ... plus lateral (same-layer, sidewall)
  coupling, but only for a net pair naming one of the caller's declared `--critical-net` nets (issue #976) ... Any
  same-layer pair with neither side named `--critical-net`, and fringe shielding in general, are still not modelled".
  No `--critical-net` was declared.
- `extraction.model.frequency`: "quasi-static -- one frequency-independent R and C per net; no skin effect, no
  distributed transmission-line behavior".
- `model_mismatch.kind: count_only` (schematic 12 nmos / 12 pmos, extracted 38 / 26: finger decomposition), so
  device representation is folded into every delta alongside the parasitics.

## Not established / still open

- The transient-noise Monte Carlo grid: 11 of 45 points with a committed fit (two more have a record without a
  fit), 32 without any record.
- Any DR-0002 offset or noise verdict, `td_c`, and the item-7 citation: `klt signoff` accepts only a `klt pex`
  report, the committed one is still the single-corner run, and the manifest citation, `content_hash` and signoff
  report are unchanged. Item 7 stays `unmet`.
- 11 offset points keep their development-client records (complete at 60 of 60, not re-run). Three of those records
  carry no `klt_version` key (their reports name the client) and two carry no envelope `status`, which the roll-up
  prints as `None`.
- The client reports KLayout 0.30.14 in its provenance; `manifests/klt-pin.json` records 0.30.12. Not resolved here.
- A future request that must reproduce a point independent of its position in the corner list should declare
  `monte_carlo.seed_scope: "point"`. That changes a committed, generated request and is left as a decision.

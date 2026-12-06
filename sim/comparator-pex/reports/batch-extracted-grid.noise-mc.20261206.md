# Extracted whole-latch transient-noise Monte Carlo: all 45 grid points, one batch job per side, via the released client, 2026-12-06 (issue #61, acceptance rows 1 and 3, partial)

The 45-point transient-noise Monte Carlo grid now has data at **45 of 45** points, each side compared on
76 to 80 of 80 trials, and every trial of a side ran inside **one** batch job (`reports/mc-rollup.20261206.md`).
The 13 earlier noise records were made with 3-trial shard jobs and repeat noise streams across jobs: they hold
19 to 50 distinct trials of 80 per side. They are kept unchanged and superseded. **Nothing ran locally.** Each
sigma below is a single-point Monte Carlo sigma for one injected source density; **no DR-0002 verdict** is
claimed and item 7 stays `unmet` (see "Not established").

## Live verification of the selected client on this bench (bounded probe, acceptance row 1)

Before any grid was submitted the committed 3-sample probe request `requests/noise.mc.probe.json`
(tt / 27 C / 1.20 V, `monte_carlo.n` 3) ran end to end on the batch fleet from the released client. Record:
`reports/batch-mc-probe.noise.20261206.json`.

- Client `klt 0.9.2` (git `046ba74652fc...`), the `manifests/klt-pin.json` build, installed from PyPI as
  `klayout-tools==0.9.2`. Fleet runner `runner_klt_version: 0.9.0`, `runner_compatibility: match`,
  `runner_request_features.status: supported`; engine ngspice 47 on the worker. Jobs `klt-sim-48ad3ac08abc`
  (schematic, c7i.4xlarge, 9 s) and `klt-sim-7c92029f70fd` (extracted, m7i.4xlarge, 11 s), both `done` exit 0.
  Envelope `status: pass`, 9 rows passed, 0 failed, 0 errored.
- It does **not** reproduce the 2026-10-31 probe trial by trial (`batch-mc-probe.noise.20261031.json`,
  development client), and it is not expected to: klt warns on every run that `trnoise()` sources are not
  governed by `monte_carlo.seed`, and the noise is redrawn each time. No trial has the same three values on
  either side. What the probe verifies is the path: the fleet runner accepts the released client's request and
  both legs produce values with the SG13G2 OSDI models loaded.

## Why one batch job per side: the noise streams

The earlier points used `--max-units-per-job 3`. Counted from their committed samples
(`make_noise_record.py --recount`), each of the 13 earlier records has 19 to 50 distinct outcomes per side out
of 76 to 80 trials, with one set of three values recurring in up to 12 trials: separate jobs drew the same
noise. Two measurements on this run fixed the shape:

1. **One job, 80 units** (`reports/batch-mc-probe.noise-onejob.20261206.json`, tt / 27 C / 1.20 V, the
   run-shape probe, submitted before the grid): 79 of 79 compared trials distinct on each side (the 80th
   extracted trial errored).
2. **Jobs draw from one common sequence** (`make_noise_record.py --shared`, on committed records): the 3-unit
   probe's schematic trials 0 and 1 are the one-job run's trials 1 and 2, value for value. Between the one-job
   run and the grid's job of the same corner, 54 of 79 schematic trials recur at trial offsets of 9 to 19, and
   35 of 79 extracted trials at offsets of 32 to 43.

So the trials of one job all differ, and two jobs of one corner repeat each other's outcomes at a nearby
offset. klt's disclosure is that ngspice seeds `trnoise()` from the process id; the sequence itself is not
observable from here, only these consequences for a run shape. Every point was therefore submitted with
`--max-units-per-job 80`, one job of 80 units per side, and each record states its distinct-trial counts. Two
things follow and are carried in the records: the seed (20260916) reproduces none of this noise, and points
and sides of the grid share streams, so their per-point sigmas stand but their differences are not independent.

## Requests and run shape

The committed `requests/noise.mc.json` was **not edited**. Each run used a throwaway copy outside the
repository tree with the process axis restricted and the `netlist` path made absolute; `monte_carlo`
(N = 80, seed 20260916, `vary: mismatch`), `options.timeout_s` 900, the three measurement cards and the OSDI
preload are the committed request's, verbatim. The corners expand temperature-major, supply-minor, so each
request's corner order is -40, 27, 125 C, each at 1.08, 1.20, 1.32 V, and each shard job is one corner's 80
trials.

| run | process | points | shard jobs per side | submitted request sha256 (first 12) | `--max-concurrent-jobs` |
|---|---|---|---|---|---|
| `g-fs` | fs | 9 | 9 | `ff2ef6c39a68` | 3 |
| `g-sf` | sf | 9 | 9 | `7930f059efa3` | 3 |
| `g-ff` | ff | 9 | 9 | `dc5504646338` | 4 |
| `g-ss` | ss | 9 | 9 (one never started) | `c5621bcb8891` | 4 |
| `g-tt` | tt | 9 | 9 | `80381b0a8363` | 4 |
| `r-ss-m40c-132v` | ss | 1 (-40 C, 1.32 V) | 1 | `f4de279433e3` | 2 |

The full sha256 of each submitted request is in every per-point record
(`provenance.submitted_request_sha256`).

Command, for the fs run; the others differ only in the request file, the output directory and
`--max-concurrent-jobs`:

```bash
uvx --from klayout-tools==0.9.2 klt pex layout/comparator/comparator.gds <request.json> \
  --deck sg13g2 --top comparator --pdk ihp-sg13g2 --pdk-root /home/ubuntu/share/pdk \
  --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss --backend batch \
  --max-units-per-job 80 --max-concurrent-jobs 3 --wait-for-capacity 600 \
  --outdir <out> -o <out>/comparator.pex.spice --format json \
  --envelope-out <out>/../envelope.submit.json --submit-only
# collect: the same command with --attach <out>/pex-submit.json in place of --submit-only, and no
# --wait-for-capacity (klayout-tools#5683, as on 2026-12-05); --envelope-out <out>/../envelope.json
```

klt warns at this shard size that 80 units exceed the 3-unit serial upper bound for the fleet's 3600 s
whole-job ceiling (`options.timeout_s` x units, not a runtime estimate). Measured: every schematic job finished
in 17 to 81 s and every extracted job in 33 to 75 s. The committed `timeout_s` was kept.

## What went wrong in the run

- No capacity refusal. 90 grid jobs, all on Spot 4xlarge instances (m6i, c7i, m7i) from AMI
  `ami-09c14f55df4958cbd`, runner klt 0.9.0 (`match`); 3306 s of job time in total. The 45 schematic jobs are
  all `done` exit 0. 24 of the 45 extracted jobs report `failed` exit 4, which is klt's verdict exit code for a
  job with at least one errored unit, not a crash: each of those jobs holds 1 to 4 extracted trials that ngspice
  aborted with `timestep_too_small` (next section).
- One shard never ran, by my own doing. A 600 s cap I put around the `g-ss` submit ended it while schematic
  shard 2 (`klt-sim-35b3654cd088`, the ss / -40 C / 1.32 V trials) was being launched. klt does not launch such
  a shard again, to avoid billing it twice, and its `--attach` waited for it and then reported the 80 units as
  never run. The point was then run again in full, both sides, as `r-ss-m40c-132v` (jobs `klt-sim-87c1f0ff04c0`,
  schematic, 22 s; `klt-sim-3cc7e00bd81e`, extracted, 41 s). Its record comes from that run; the `g-ss`
  envelope supplies the other 8 ss points. Every later submit ran detached from that cap and was polled to its
  exit.
- No unit was lost otherwise, and no envelope is committed: the five grid envelopes are 2.7 to 14 MB. Each
  per-point record names its own two jobs.

## Statistical basis

One PVT point per row; plain corner sections, **no mismatch models**, as the schematic bench; N = 80 trials
requested per point, each trial one transient with the three rungs (overdrive 0, +1.0 and -1.0 mV, each with its
own `trnoise()` source at the bench's 36.27 nV/sqrt(Hz)).

- **Compared:** 3556 of 3600 trials (98.8 %) have a value on both sides; 21 points compare 80 of 80. 44
  extracted trials, spread over 24 points, errored with `timestep_too_small` (the documented `trnoise()`
  limitation at the clock edge) and are kept as a finding, not re-run: a re-run would be a different noise
  stream, not the same trial. No schematic trial errored.
- **Distinct:** 3552 of the 3556 compared schematic trials and all 3556 extracted trials have an outcome no
  other trial of their side has. The 4 repeated schematic outcomes are fully settled all-HIGH triplets, which
  can coincide by chance; `distinct` is a lower bound on distinct streams.
- **Fit:** `p(od) = Phi((od - theta) / sigma)` by unweighted least squares on the three rungs, a rung at 0 or n
  HIGH clamped to `p = (k + 0.5) / (n + 1)`. The routine is now committed (`make_noise_record.py`);
  `--check-fits` reproduces the 16 side-fits of the 8 records dated 2026-11-01 to within 2e-3 mV.
- **Uncertainty:** about 13 % 1-sigma sampling scatter per point at N = 80, from the bench's own calibration.
  The schematic and extracted sides of a point may share streams (above), which pairs their comparison; the
  offset between the two jobs of a point is not measured.

## Result (45 records; per point, sigma in mV)

Table A: trials and jobs. `distinct` is schematic / extracted. An extracted job's `failed` is the verdict exit
code for its errored trials.

| point | compared | distinct | schematic job | extracted job |
|---|---|---|---|---|
| ff/-40C/1.08V | 80/80 | 80 / 80 | done, 29 s | done, exit 0, 62 s |
| ff/-40C/1.20V | 79/80 | 79 / 79 | done, 42 s | failed, exit 4, 43 s |
| ff/-40C/1.32V | 79/80 | 79 / 79 | done, 27 s | failed, exit 4, 63 s |
| ff/27C/1.08V | 80/80 | 80 / 80 | done, 81 s | done, exit 0, 41 s |
| ff/27C/1.20V | 77/80 | 77 / 77 | done, 54 s | failed, exit 4, 62 s |
| ff/27C/1.32V | 80/80 | 80 / 80 | done, 29 s | done, exit 0, 43 s |
| ff/125C/1.08V | 79/80 | 79 / 79 | done, 24 s | failed, exit 4, 43 s |
| ff/125C/1.20V | 79/80 | 79 / 79 | done, 22 s | failed, exit 4, 42 s |
| ff/125C/1.32V | 78/80 | 78 / 78 | done, 56 s | failed, exit 4, 53 s |
| fs/-40C/1.08V | 77/80 | 75 / 77 | done, 19 s | failed, exit 4, 35 s |
| fs/-40C/1.20V | 80/80 | 80 / 80 | done, 31 s | done, exit 0, 35 s |
| fs/-40C/1.32V | 80/80 | 80 / 80 | done, 20 s | done, exit 0, 46 s |
| fs/27C/1.08V | 79/80 | 79 / 79 | done, 19 s | failed, exit 4, 59 s |
| fs/27C/1.20V | 79/80 | 79 / 79 | done, 20 s | failed, exit 4, 43 s |
| fs/27C/1.32V | 78/80 | 78 / 78 | done, 19 s | failed, exit 4, 62 s |
| fs/125C/1.08V | 80/80 | 80 / 80 | done, 19 s | done, exit 0, 40 s |
| fs/125C/1.20V | 80/80 | 80 / 80 | done, 17 s | done, exit 0, 36 s |
| fs/125C/1.32V | 79/80 | 79 / 79 | done, 18 s | failed, exit 4, 33 s |
| sf/-40C/1.08V | 77/80 | 77 / 77 | done, 36 s | failed, exit 4, 72 s |
| sf/-40C/1.20V | 80/80 | 80 / 80 | done, 18 s | done, exit 0, 35 s |
| sf/-40C/1.32V | 78/80 | 78 / 78 | done, 18 s | failed, exit 4, 57 s |
| sf/27C/1.08V | 80/80 | 80 / 80 | done, 19 s | done, exit 0, 34 s |
| sf/27C/1.20V | 80/80 | 80 / 80 | done, 19 s | done, exit 0, 35 s |
| sf/27C/1.32V | 78/80 | 78 / 78 | done, 17 s | failed, exit 4, 54 s |
| sf/125C/1.08V | 80/80 | 80 / 80 | done, 17 s | done, exit 0, 33 s |
| sf/125C/1.20V | 80/80 | 80 / 80 | done, 18 s | done, exit 0, 35 s |
| sf/125C/1.32V | 78/80 | 78 / 78 | done, 40 s | failed, exit 4, 44 s |
| ss/-40C/1.08V | 78/80 | 78 / 78 | done, 21 s | failed, exit 4, 42 s |
| ss/-40C/1.20V | 77/80 | 77 / 77 | done, 22 s | failed, exit 4, 54 s |
| ss/-40C/1.32V | 79/80 | 79 / 79 | done, 22 s | failed, exit 4, 41 s |
| ss/27C/1.08V | 77/80 | 77 / 77 | done, 21 s | failed, exit 4, 44 s |
| ss/27C/1.20V | 80/80 | 80 / 80 | done, 21 s | done, exit 0, 67 s |
| ss/27C/1.32V | 80/80 | 80 / 80 | done, 22 s | done, exit 0, 42 s |
| ss/125C/1.08V | 78/80 | 78 / 78 | done, 22 s | failed, exit 4, 40 s |
| ss/125C/1.20V | 80/80 | 80 / 80 | done, 22 s | done, exit 0, 75 s |
| ss/125C/1.32V | 80/80 | 80 / 80 | done, 22 s | done, exit 0, 41 s |
| tt/-40C/1.08V | 80/80 | 79 / 80 | done, 45 s | done, exit 0, 43 s |
| tt/-40C/1.20V | 80/80 | 79 / 80 | done, 21 s | done, exit 0, 43 s |
| tt/-40C/1.32V | 76/80 | 76 / 76 | done, 54 s | failed, exit 4, 42 s |
| tt/27C/1.08V | 80/80 | 80 / 80 | done, 23 s | done, exit 0, 42 s |
| tt/27C/1.20V | 79/80 | 79 / 79 | done, 22 s | failed, exit 4, 46 s |
| tt/27C/1.32V | 80/80 | 80 / 80 | done, 21 s | done, exit 0, 43 s |
| tt/125C/1.08V | 80/80 | 80 / 80 | done, 22 s | done, exit 0, 46 s |
| tt/125C/1.20V | 79/80 | 79 / 79 | done, 22 s | failed, exit 4, 48 s |
| tt/125C/1.32V | 79/80 | 79 / 79 | done, 50 s | failed, exit 4, 44 s |

Table B: trials that decided HIGH (`v(dout)/vdd > 0.5`) at overdrive 0 / +1.0 / -1.0 mV, and the fit.
`ext slope` is `rough` when an extracted rung is clamped and `not resolved` when the extracted rungs do not
rise with overdrive (next section).

| point | HIGH sch | HIGH ext | sigma sch | sigma ext | theta sch | theta ext | ext slope |
|---|---|---|---|---|---|---|---|
| ff/-40C/1.08V | 38 / 66 / 20 | 58 / 78 / 12 | 1.26 | 0.62 | -0.05 | -0.36 | resolved |
| ff/-40C/1.20V | 40 / 63 / 19 | 61 / 77 / 18 | 1.30 | 0.68 | -0.05 | -0.50 | resolved |
| ff/-40C/1.32V | 36 / 62 / 16 | 58 / 78 / 12 | 1.23 | 0.61 | +0.08 | -0.38 | resolved |
| ff/27C/1.08V | 37 / 65 / 21 | 63 / 79 / 17 | 1.33 | 0.63 | -0.03 | -0.50 | resolved |
| ff/27C/1.20V | 37 / 64 / 18 | 56 / 77 / 18 | 1.20 | 0.74 | -0.04 | -0.46 | rough: d_plus |
| ff/27C/1.32V | 42 / 62 / 17 | 58 / 80 / 22 | 1.29 | 0.80 | -0.02 | -0.51 | rough: d_plus |
| ff/125C/1.08V | 44 / 59 / 17 | 57 / 75 / 29 | 1.37 | 1.05 | -0.04 | -0.64 | resolved |
| ff/125C/1.20V | 43 / 60 / 19 | 64 / 76 / 23 | 1.41 | 0.71 | -0.07 | -0.61 | resolved |
| ff/125C/1.32V | 37 / 69 / 16 | 59 / 77 / 24 | 1.01 | 0.82 | -0.04 | -0.58 | resolved |
| fs/-40C/1.08V | 43 / 60 / 20 | 57 / 75 / 17 | 1.40 | 0.71 | -0.14 | -0.45 | resolved |
| fs/-40C/1.20V | 35 / 63 / 16 | 59 / 79 / 10 | 1.21 | 0.56 | +0.11 | -0.36 | resolved |
| fs/-40C/1.32V | 40 / 64 / 15 | 58 / 79 / 12 | 1.16 | 0.61 | +0.01 | -0.37 | resolved |
| fs/27C/1.08V | 37 / 64 / 18 | 59 / 78 / 16 | 1.23 | 0.67 | +0.01 | -0.44 | resolved |
| fs/27C/1.20V | 37 / 63 / 17 | 65 / 78 / 15 | 1.23 | 0.56 | +0.03 | -0.51 | resolved |
| fs/27C/1.32V | 36 / 62 / 14 | 61 / 77 / 15 | 1.15 | 0.61 | +0.08 | -0.47 | resolved |
| fs/125C/1.08V | 42 / 63 / 19 | 62 / 78 / 24 | 1.32 | 0.78 | -0.07 | -0.59 | resolved |
| fs/125C/1.20V | 41 / 63 / 14 | 65 / 80 / 24 | 1.16 | 0.71 | +0.02 | -0.63 | rough: d_plus |
| fs/125C/1.32V | 40 / 63 / 15 | 60 / 78 / 21 | 1.17 | 0.75 | +0.00 | -0.53 | resolved |
| sf/-40C/1.08V | 35 / 64 / 13 | 48 / 75 / 17 | 1.04 | 0.84 | +0.07 | -0.31 | resolved |
| sf/-40C/1.20V | 40 / 63 / 16 | 58 / 77 / 9 | 1.22 | 0.56 | +0.01 | -0.33 | resolved |
| sf/-40C/1.32V | 37 / 64 / 15 | 60 / 74 / 6 | 1.12 | 0.47 | +0.03 | -0.34 | resolved |
| sf/27C/1.08V | 39 / 64 / 15 | 61 / 77 / 15 | 1.16 | 0.64 | +0.03 | -0.44 | resolved |
| sf/27C/1.20V | 38 / 67 / 14 | 65 / 78 / 19 | 1.04 | 0.63 | +0.02 | -0.55 | resolved |
| sf/27C/1.32V | 37 / 64 / 13 | 59 / 77 / 14 | 1.06 | 0.62 | +0.05 | -0.43 | resolved |
| sf/125C/1.08V | 39 / 61 / 17 | 66 / 79 / 21 | 1.32 | 0.64 | +0.05 | -0.59 | resolved |
| sf/125C/1.20V | 37 / 65 / 17 | 64 / 80 / 20 | 1.19 | 0.66 | +0.03 | -0.56 | rough: d_plus |
| sf/125C/1.32V | 33 / 67 / 13 | 68 / 78 / 19 | 0.96 | 0.55 | +0.09 | -0.62 | rough: d_plus |
| ss/-40C/1.08V | 42 / 62 / 13 | 0 / 3 / 0 | 1.12 | 1.60 | -0.02 | +3.83 | not resolved |
| ss/-40C/1.20V | 37 / 60 / 12 | 24 / 28 / 24 | 1.13 | 10.10 | +0.09 | +4.50 | not resolved |
| ss/-40C/1.32V | 30 / 65 / 12 | 0 / 0 / 0 | 0.98 | 1.68 | +0.20 | +5.08 | not resolved |
| ss/27C/1.08V | 37 / 62 / 18 | 43 / 75 / 6 | 1.26 | 0.62 | -0.01 | -0.10 | resolved |
| ss/27C/1.20V | 38 / 65 / 14 | 65 / 80 / 13 | 1.10 | 0.53 | +0.05 | -0.47 | rough: d_plus |
| ss/27C/1.32V | 35 / 65 / 11 | 59 / 79 / 6 | 1.00 | 0.48 | +0.13 | -0.31 | resolved |
| ss/125C/1.08V | 35 / 61 / 14 | 64 / 77 / 23 | 1.17 | 0.69 | +0.12 | -0.63 | resolved |
| ss/125C/1.20V | 41 / 68 / 11 | 63 / 80 / 22 | 0.94 | 0.71 | -0.01 | -0.57 | rough: d_plus |
| ss/125C/1.32V | 35 / 67 / 15 | 68 / 80 / 17 | 1.06 | 0.55 | +0.07 | -0.56 | rough: d_plus |
| tt/-40C/1.08V | 38 / 68 / 18 | 64 / 78 / 6 | 1.13 | 0.44 | -0.04 | -0.37 | resolved |
| tt/-40C/1.20V | 35 / 65 / 19 | 59 / 80 / 9 | 1.25 | 0.54 | +0.04 | -0.34 | rough: d_plus |
| tt/-40C/1.32V | 33 / 59 / 18 | 60 / 75 / 5 | 1.34 | 0.43 | +0.09 | -0.35 | resolved |
| tt/27C/1.08V | 41 / 63 / 17 | 63 / 80 / 19 | 1.25 | 0.66 | -0.02 | -0.53 | rough: d_plus |
| tt/27C/1.20V | 34 / 65 / 16 | 62 / 78 / 12 | 1.13 | 0.55 | +0.08 | -0.43 | resolved |
| tt/27C/1.32V | 36 / 65 / 18 | 64 / 80 / 16 | 1.22 | 0.59 | +0.04 | -0.50 | rough: d_plus |
| tt/125C/1.08V | 39 / 61 / 18 | 71 / 79 / 24 | 1.36 | 0.58 | +0.03 | -0.70 | resolved |
| tt/125C/1.20V | 34 / 66 / 17 | 64 / 79 / 25 | 1.13 | 0.73 | +0.05 | -0.65 | rough: d_plus |
| tt/125C/1.32V | 35 / 64 / 13 | 68 / 79 / 22 | 1.07 | 0.60 | +0.11 | -0.65 | rough: d_plus |

Read together:

- schematic sigma 0.94 to 1.41 mV (mean 1.18), static threshold theta -0.14 to +0.20 mV; no schematic rung is
  clamped and no schematic output is unresolved at the 5 ns sample;
- extracted sigma 0.43 to 1.05 mV (mean 0.64) at the 42 points with a resolved slope, static threshold -0.70 to
  -0.10 mV; 13 of those points have the `d_plus` rung clamped at n, so their extracted fit is rough;
- extracted over schematic sigma is 0.32 to 0.81 (mean 0.54) at all 42 points.

Four observations that are not verdicts:

- The extracted latch has the smaller input-referred sigma at every resolved point. The same injected input
  noise is applied to both sides, so the difference is in how the two latches respond: the extracted netlist is
  the layout's 64 fingers with drawn junction geometry and 177 fF of parasitic capacitance against the
  schematic's 24 devices, the representation difference `devonly-attribution.20261011.md` measured on decision
  delay. It is not evidence that the layout is less noisy in general: device noise is not simulated, and 13
  fits rest on a clamped rung.
- The extracted static threshold is negative at all 42 points, the sign and size of the offset grid's extracted
  mean (`batch-extracted-grid.offset-mc.20261205.md`). It is a layout-induced systematic offset, not a sigma.
- The schematic leg has the magnitude of the ratified schematic record and a narrower band ("Against the
  ratified schematic record"). The 45 points share streams, which correlates them; the narrower band is not
  evidence of a tighter PVT dependence.
- Per-point schematic sigma is above 1.0 mV at 42 of 45 points, extracted sigma above it at 1 of 42. The
  DR-0002 Row 2 Target (<= 1.0 mV rms) is quoted unchanged; the roll-up's `within` column only restates this
  comparison and is not the ratified compliance statistic.

## Three points with no extracted slope

At the three ss / -40 C points the extracted latch does not follow the applied overdrive within the 5 ns
window:

| point | extracted HIGH at 0 / +1.0 / -1.0 mV | extracted outputs between 0.1 and 0.9 at 5 ns | fit |
|---|---|---|---|
| ss/-40C/1.08V | 0 / 3 / 0 of 78 | 11 (0.11 to 0.87), all at +1.0 mV | sigma 1.60 mV, theta +3.83 mV: two rungs clamped, `not resolved` |
| ss/-40C/1.20V | 24 / 28 / 24 of 77 | 13 (0.10 to 0.89) | sigma at the search bound (10.1 mV): the rungs are flat, `not resolved` |
| ss/-40C/1.32V | 0 / 0 / 0 of 79 | 0 | sigma 1.68 mV, theta +5.08 mV: three rungs clamped, `not resolved` |

The schematic at the same three points decides at the rails in every trial (sigma 0.98 to 1.13 mV, threshold
-0.02 to +0.20 mV). Across the grid 60 of 10,668 extracted outputs lie between 0.1 and 0.9 at the 5 ns sample,
at 10 points, and no schematic output does. This is the slow-cold end of the decision-time finding of the
regeneration grid (`td_a` +134 to +148 % extracted at ss / 125 C in
`batch-extracted-ss125.regeneration.20261114.md`, no extracted `td_c` at any corner): the extracted latch is
still resolving when the noise bench samples it. The records keep the least-squares compromise as
`fit.extracted` and mark it `slope_resolved: false`; the roll-up does not compare those three sigmas with the
Target. They are findings, not DR-0002 results.

## The 13 earlier noise records (kept, superseded)

Per point the roll-up now keeps the 2026-12-06 record and lists the earlier one as superseded. `--recount` and
`--check-fits` on the earlier files give:

| point | earlier record | compared | distinct sch / ext | earlier sigma sch / ext; the committed routine against its counts | new compared | new distinct sch / ext | new sigma sch / ext |
|---|---|---|---|---|---|---|---|
| ff/-40C/1.32V | `batch-mc-noise-ff-40c-n80.20261031.json` | 80 | 31 / 24 | 0.89 / 0.65; not converged | 79 | 79 / 79 | 1.23 / 0.61 |
| ff/27C/1.32V | `batch-mc-noise-ff-27c-132v-n80.20261101.json` | 80 | 24 / 22 | 0.81 / 0.91; reproduced | 80 | 80 / 80 | 1.29 / 0.80 |
| ff/125C/1.32V | `batch-mc-noise-ff-125c-132v-n80.20261101.json` | 77 | 36 / 27 | 0.79 / 1.19; reproduced | 78 | 78 / 78 | 1.01 / 0.82 |
| fs/27C/1.20V | `batch-mc-noise-fs-27c-n80.20261031.json` | 77 | 36 / 19 | 0.86 / 0.58; not converged | 79 | 79 / 79 | 1.23 / 0.56 |
| sf/27C/1.20V | `batch-mc-noise-sf-27c-n80.20261031.json` | 80 | 47 / 37 | 0.91 / 0.60; not converged | 80 | 80 / 80 | 1.04 / 0.63 |
| ss/-40C/1.08V | `batch-mc-noise-ss-m40c-108v-n80.20261101.json` | 80 | 34 / 36 | 0.97 / 0.62; reproduced | 78 | 78 / 78 | 1.12 / 1.60 |
| ss/27C/1.08V | `batch-mc-noise-ss-27c-108v-n80.20261101.json` | 76 | 28 / 41 | 1.03 / 0.51; reproduced | 77 | 77 / 77 | 1.26 / 0.62 |
| ss/125C/1.08V | `batch-mc-noise-ss125-n80.20261031.json` | 77 | 37 / 31 | no top-level fit (probit-scale fit under `counts`) | 78 | 78 / 78 | 1.17 / 0.69 |
| tt/-40C/1.20V | `batch-mc-noise-tt-m40c-n80.20261101.json` | 80 | 29 / 41 | 0.78 / 0.70; reproduced | 80 | 79 / 80 | 1.25 / 0.54 |
| tt/27C/1.08V | `batch-mc-noise-tt-108v-n80.20261101.json` | 78 | 42 / 28 | 0.89 / 0.88; reproduced | 80 | 80 / 80 | 1.25 / 0.66 |
| tt/27C/1.20V | `batch-mc-noise-nominal-n80.20261031.json` | 80 | 28 / 22 | no top-level fit (probit-scale fit under `counts`) | 79 | 79 / 79 | 1.13 / 0.55 |
| tt/27C/1.32V | `batch-mc-noise-tt-132v-n80.20261101.json` | 77 | 39 / 32 | 0.92 / 0.72; reproduced | 80 | 80 / 80 | 1.22 / 0.59 |
| tt/125C/1.20V | `batch-mc-noise-tt-125c-n80.20261101.json` | 77 | 26 / 50 | 0.96 / 1.38; reproduced | 79 | 79 / 79 | 1.13 / 0.73 |

- The earlier records hold 19 to 50 distinct trials per side, so their N = 80 intervals were too narrow and
  their point estimates rest on a quarter to two thirds of the trials they state.
- For the 8 records dated 2026-11-01 the committed routine reproduces the stated fit. For the 3 dated
  2026-10-31 it finds a lower sum of squares from the same counts, so those fits had not converged; the
  largest is ff / -40 C / 1.32 V extracted, stated 0.65 mV against a least-squares 0.85 mV. Two records dated
  2026-10-31 carry a fit on the probit scale under `counts`, a different objective with no top-level `fit`.
- Earlier and new sigmas do not move at random. On the schematic side the +1.0 mV HIGH fraction is lower now
  at all 13 points (mean 0.92 then, 0.81 now) while the 0 and -1.0 mV fractions are unchanged (0.49 / 0.18
  then, 0.47 / 0.21 now), so every earlier schematic sigma is the smaller one. The next section places both
  sets against the ratified schematic record. On the extracted side the 0 mV fraction is higher now at 9 of 13
  points and the -1.0 mV fraction lower at 9 of 13: its threshold moved further negative. None of this is a
  client difference in the circuit solve: the offset grid's same-seed re-runs reproduced the development
  clients exactly.

## Against the ratified schematic record

The schematic bench's own record
(`sim/comparator-transient-noise/records/20260921-154729-41cbc7f.md`: local ngspice-46 on another host,
independent noise per point, two-rung probit slope) is the ratified Row 2 evidence. Read with its estimator
(`two_rung` in each record), the schematic leg of this grid gives:

| schematic side, two-rung sigma | points | mean | range | mean HIGH at 0 / +1.0 / -1.0 mV |
|---|---|---|---|---|
| ratified record (2026-09-21) | 45 | 1.335 mV | 0.889 to 2.710 mV | 0.51 / 0.77 / 0.22 |
| this grid (2026-12-06) | 45 | 1.183 mV | 0.940 to 1.419 mV | 0.48 / 0.81 / 0.20 |
| the 13 points with an earlier record: earlier records | 13 | 0.863 mV | 0.775 to 1.006 mV | 0.49 / 0.92 / 0.18 |
| the same 13 points: this grid | 13 | 1.179 mV | 0.989 to 1.288 mV | 0.47 / 0.81 / 0.21 |
| the same 13 points: ratified record | 13 | 1.281 mV | 0.889 to 1.654 mV | 0.51 / 0.78 / 0.21 |

- This grid has the ratified record's magnitude; the earlier records are the outlier, with a +1.0 mV fraction
  0.11 to 0.14 above both. That the earlier records repeat noise streams across jobs is the measured defect
  that sets them apart; which part of it produced their steeper characteristic is not established here.
- The ratified record's spread is wider: its three largest sigmas (2.71, 2.38 and 1.91 mV at tt, ff and sf /
  125 C / 1.08 V, where its +1.0 mV fraction is 0.66 to 0.71) are 1.32 to 1.38 mV here (fraction 0.75 to
  0.76). Each is about two binomial standard deviations of one rung at N = 80; whether that is sampling or a
  host or engine difference (ngspice-46 on macOS against ngspice-47 on the fleet) is not established.
- This compares schematic legs and says nothing about the extracted latch, whose two-rung sigma is defined at
  30 of 45 points and whose three-rung fit rests on a clamped rung at 13 others.

## Extraction model and body-bias disclosure (quoted from the envelopes; `...` marks an omission)

- `body_bias.status: "biased"`, 0 unbiased devices, `unbiased_pmos_body_nets: []`.
- Extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47` from
  `layout/comparator/comparator.gds` with `--deck sg13g2 --top comparator --pdk ihp-sg13g2 --pins
  clk,dout,doutb,vbias,vdd,vinn,vinp,vss`; 64 devices, 18 nets. Every record of this grid carries that hash, and
  it is the hash of every earlier post-layout record.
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

Any DR-0002 offset or noise verdict, `td_c`, and acceptance row 4: the item-7 citation, `content_hash` and
signoff regeneration. `klt signoff` accepts only a `klt pex` report for item 7, the committed one is the
single-corner run, and the per-point Monte Carlo records derive from envelopes that are not committed. Item 7
stays `unmet`.

Data: one record per point, `batch-mc-noise-<proc>-<temp>c-<vdd>v-n80.20261206.json`, derived by
`make_noise_record.py` from the collected envelope (all compared trials, both sides; `counts`, `fit`, `trials`,
`counts_distinct`, `fit_distinct`, the errored rows with their codes, and a `provenance` block naming the
client, the point's two jobs, the request hash and the corner index). `pass` on a row only says both sides
produced a value; no tolerance is applied.

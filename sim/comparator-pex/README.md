# `sim/comparator-pex/` -- post-layout `klt pex` attempt (issue #61, T1 item 7)

**Historical first-attempt outcome (for the current state read the updates dated 2026-12-05 and 2026-12-06 at the end of this file: the 45-corner PVT grid is one committed `klt pex` report cited for item 7, both Monte Carlo grids are complete, and every DR-0002 row has a statement on the extracted netlist, Row 4a by the direct Q_kick instrument and Row 5b by the full-cycle power instrument since the earlier updates; item 7 stays `unmet`). On that first attempt the schematic-vs-extracted spec re-run did NOT run: no spec row had an extracted-side value, so there was no delta to report,
and T1 item 7 stayed
`unmet`.** What exists is the extraction itself, a complete and reproducible
`klt pex` setup, and the exact reasons the simulation leg cannot run on the
available backends. Nothing here is a pass, and nothing was relaxed
(DR-0002 is untouched).

## Update 2026-10-09 (later): single-corner extracted run now works locally

The host's ngspice is now 46 (matches `sim/toolchain.json`), so the OSDI
v0.4 blocker in "Why nothing simulated" (item 1) no longer applies; the
text below it is kept as the record of the earlier attempt. The same
`klt pex` command, unchanged, now produces real `delta[]` rows
(`--backend local`, nominal requests only, 54 s):

- Envelope: `layout/comparator/pex_report.json` (this is the cited item-7
  artifact; the extracted netlist `comparator.pex.spice` is byte-identical,
  sha256 `9bd443be...980a`). Table: `reports/delta-nominal-20261009.{md,json}`
  (`make_delta_table.py`).
- Basis: **one corner, tt / 1.20 V / 27 C; deterministic transients; no MC,
  no seeds, no sigma.** Status `error`: 29 pass, 0 fail, 1 errored.
- Findings (single-corner observations, not statistics):
  - Decision delay is much slower extracted: `td_a` (50 mV overdrive) 0.710 ns
    -> 2.040 ns (+187 %), `td_b` (1 mV) 0.963 -> 2.682 ns (+178 %). Part of
    this is the layout's 64 fingers with drawn junction geometry versus the
    schematic's 24 devices with none, not only routing RC; the two are not
    separated here.
  - `td_c` (0.1 mV overdrive): schematic 1.106 ns; extracted has no value.
    The extracted `dc` output is already high at 18 ns (before the input
    flips to +0.1 mV), so it resolved to the opposite side at -0.1 mV and
    never makes the rising transition the measure waits for. This is
    consistent with an extracted systematic offset larger than 0.1 mV at
    this corner (in the extracted netlist `vinn` carries 0.197 fF, 6.0 %, more
    lumped ground C than `vinp`: `Cvinn` 3.4536 fF vs `Cvinp` 3.2566 fF,
    `layout/comparator/comparator.pex.spice` lines 630 and 640). That asymmetry
    is a candidate cause, not a measured one; one run cannot size the offset:
    offset sigma needs the MC bench, which was not run.
  - `dc_first` reads `pass` at +30126069 % in the delta table, but it is **not
    a meaningful delta** and must not be read as a pass. It is the same
    flipped-decision artifact as `td_c`. The row samples the decision node
    before the input flip (`.meas tran dc_first find v(dcn) at=18n`): the
    schematic sits at ~0 (3.32e-6) and the extracted netlist has already
    resolved high (0.99999). The percentage is a logic-level flip divided by
    a near-zero denominator. The `pass` status only means both legs produced
    a value; the request sets no limit on this row. It is the same
    observation as the `td_c` finding, not separate evidence.
  - Kickback is smaller but not eliminated: `ad_pos` -8.0 %, `ad_neg`
    -14.1 %, `apmax` -1.3 %; `bc1` -79.6 % (a tiny-magnitude current row).
  - Rows with no change beyond 0.1 %: supply, end-state, bias current
    (`i_stat` -0.08 %), common-mode levels.
- Renderer semantics (issue #181): `make_delta_table.py` keeps klt's raw status and
  `delta_pct` as measurement availability and adds a separate, explicitly mapped
  interpretation: logic rows (`d*_first`/`d*_end`) as states against the bench's own
  0.1/0.9 polarity checks (no percentage), `td_a`/`td_c` as absolute values against
  DR-0002 Row 3 (1.5 ns at 50 mV, 2.0 ns at 0.1 mV) on PVT-grid corners; every
  other key is ungraded. Tests: `tests/test_delta_table.py`. The 20261009 table
  above is historical and unchanged.
- Decision validity (issue #240): a delay only counts toward "met at every PVT grid
  point" if the matching decision states are correct at the same canonical corner:
  `td_a` needs `regeneration.da_first` low and `da_end` high (`v(dan)` at 18/55 ns),
  `td_c` needs `dc_first`/`dc_end` (`v(dcn)`); `kickback.*` states are a different
  bench and never count. A wrong, indeterminate or missing (absent row or null) state
  gives "not established", with invalid-point and state-row counts in the summary and per-corner reasons in
  `delay_decision_validity`; each delay row also carries `decision_validity`. The
  numeric within/EXCEEDS verdict and raw values are unchanged, and EXCEEDS still
  reports NOT MET. A delay measured after a flipped decision therefore cannot be
  read as a compliant decision time. No bound changed; reports are not regenerated.
- Not run: the 45-point PVT grids and the offset / noise Monte Carlo rows.
  `klt sim --backend batch` was re-probed and refused:
  `batch_no_capacity` ("no capacity in any of the 30 pools after 3
  attempts"). No local grid was launched as fallback (host rule). The
  derived DR-0002 quantities (kickback mV, tau) were not recomputed against
  the spec limits; only schematic-vs-extracted raw deltas are recorded.
- DR-0002 is untouched; nothing was relaxed.

## Update 2026-10-10: batch re-probe

`klt sim --backend batch` on the staged PVT regeneration request was refused again
(`batch_no_capacity`, 30 pools). Record: `reports/batch-probe.regeneration.pvt.20261010.{md,json}`.
The PVT and Monte Carlo rows remain not run; no local grid was launched.

A second probe the same day (`reports/batch-probe.regeneration.pvt.20261010-b.{md,json}`) was refused identically (`batch_no_capacity`, 30 pools).

A third probe (`reports/batch-probe.pvt.20261010-c.md`) ran the full `klt pex` over both staged PVT requests on `--backend batch`, and this time capacity was granted. Result: all 1350 delta rows errored (`reports/pex.batch-probe.pvt.20261010-c.json`). A direct `klt sim` submit (`reports/batch-probe.regeneration.pvt.20261010-c.json`, job `klt-sim-f07e181de148`) shows the cause: `batch_runner_version_mismatch` (runner klt 0.5.0, client 0.7.0), the same as on 2026-10-09. The blocker is now the runner image, not capacity. The `model_mismatch` block in both pex envelopes is a count-only (finger) difference with identical model sets, not a flavour divergence (filed upstream as klayout-tools#3054).

## Update 2026-10-11: extracted-device-only diagnostic leg (issue #191)

A controlled attribution study, **not compliance evidence**; the original full
PEX above remains the item-7 artifact and DR-0002 is untouched. Three legs on
the same regeneration stimulus and wrapper (tt / 1.20 V / 27 C, deterministic,
no sigma): schematic, extracted-device-only, full PEX.

- `make_devonly.py [--check]` derives `dut/comparator.devonly.sp` from
  `layout/comparator/comparator.pex.spice` (sha256 `9bd443be...980a`): 64
  fingers kept with model/W/L/AS/AD/PS/PD verbatim; 252 terminal series R
  collapsed onto their parent nets; 16 ground C and 52 coupling C removed; the
  DC substrate tie kept. It refuses unknown elements/directives, non-terminal
  series R, duplicate or orphan terminal R, unresolved `__t` device nodes and
  C on terminal nodes (`tests/test_devonly.py`). Also generates
  `dut/tb_regeneration.devonly.sp` and `requests/regeneration.devonly.{nominal,pvt}.json`
  (checked in CI with the other generators).
- Report: `reports/devonly-attribution.20261011.{md,json}` (rendered by
  `make_devonly_report.py` from `reports/devonly-nominal-sim.20261011.json` and
  the `klt pex` re-run, which reproduced the 20261009 schematic/full values
  exactly). `td_a` 0.710 -> 1.536 -> 2.040 ns. The increments (+0.826 ns
  device representation/junction geometry, +0.504 ns routing RC) are
  conditional differences in a nonlinear circuit, not an additive
  decomposition; finger count and junction geometry are not separated from
  each other. `td_c` has a value on the device-only leg (2.230 ns) and none on
  full PEX.
- PVT: the 45-point device-only request went to `--backend batch` once
  (`reports/devonly-pvt-batch.20261011.json`, job `klt-sim-5e70ae964e3a`): all
  45 points errored, `batch_runner_version_mismatch` (runner klt 0.5.0). No
  local grid was launched.

## Static switching threshold bench (issue #662) -- DIAGNOSTIC

A fine-step static-offset bench for the whole latch, mismatch off, on the
schematic, extracted-device-only and full-PEX netlists. **Not compliance
evidence for Row 1** or any other row, and not a sigma.

- `make_threshold.py [--check]` generates `dut/tb_threshold.{schematic,devonly,pex}.sp`
  (the three differ in the `.include` line only) and
  `requests/threshold.<leg>.{nominal,pvt,fine,history}.json`.
- Each PVT point uses three independent transients with one `comparator_dut`
  each. This gives each latch its own extracted `.GLOBAL vsubs` and DC tie.
  Mode 0 drives the latch directly. Mode 1 adds +0.5 mV in series with
  `vinp`. Mode 2 swaps the inputs and reverses the search direction.
  Each transient bisects `vinp - vinn` over eight reset-and-evaluate cycles
  with a 0.025 mV final step.
- With `PDK_ROOT` set, run
  `python3 sim/comparator-pex/run_threshold.py <leg> <kind> <dir>` for each
  generated request. The collector runs `pvt` on batch (45 PVT points,
  135 transients, 600 s capacity wait) and the three probes locally at
  tt / 27 C / 1.20 V. It verifies the generated request and plain
  `mos_<process>` sections before launching klt. The raw `<leg>.<kind>.json`
  and companion `<leg>.<kind>.invocation.json` bind the section list and the
  SHA-256 hashes of the submitted request and returned envelope, and list every
  model file klt resolves (`cornerMOSlv.lib` and its includes, from
  `klt sim --dry-run`). The collector refuses a run during which those files
  changed. Keep both files together. The collector locks each leg and kind before starting klt.
  If publication stops between files, repeat the same command in the same
  directory to verify and finish the staged pair without resubmitting.
  The collector records the request and model inventory before submission in
  `.<leg>.<kind>.json.klt/models.json` and saves the returned job ID there even
  if klt's receipt write fails. After a poll timeout, repeat the same command
  in the same directory to attach to the original job. If the client stopped
  before either ID was saved, reconcile the launch with the fleet. Use
  `--attach JOB_ID` with the verified ID, or start a new campaign directory
  after confirming that no job launched.
  If all 135 units report `batch_job_interrupted` without measurements, the
  collector archives the envelope and invocation under
  `.<leg>.pvt.json.klt/interrupted-<job_id>/`. Repeat the command with
  `--resume` in the same directory. The collector verifies the archived pair,
  job ID, request and model inventory before calling klt with `--resume` and
  the original output directory. Klt can collect the original job if it
  finished or replace it if it stayed interrupted. The invocation records
  `resumed_from_job`. Jobs that finish with measured failures are published.
- `make_threshold_report.py [--check] <envelope_dir> <out_stem>` reduces the
  envelopes and writes the per-corner record. It requires the expected bench
  and included DUT content hashes in every envelope, for grids and probes,
  batch closure verification against the staged inputs, and the hashes of
  both files in the dated artifact manifest. It verifies the invocation and
  the executed `analysis_args` for every returned run. Each shift or probe
  comparison requires matching model identities. The digest covers the source
  hashes of the MOS library and its includes before klt rewrote include paths,
  followed by the OSDI binary names and hashes in ngspice preload order.
  Local probes use `environment.osdi_preload`. For batch, the staged list must
  match the collected inventory and every worker must confirm each staged
  library file's hash and the same complete `runner_osdi_preload` list.
  The report names incompatible inputs and withholds affected comparisons.
  Grid, nominal and history use a 100 ps maximum step. Fine uses 20 ps.
  The reducer verifies `set measureprec=15` in the local or worker ngspice
  init record and a 15-digit `.meas` check in each passing transient.
  Bracket widths and control verdicts use the measured voltages before
  rounding. A bracket wider than 0.05 mV is unresolved. Each control uses
  the measured direct bracket width as its tolerance. The only numerical
  slack is for floating-point error.
- With klt, ngspice and the pinned SG13G2 models installed, run the
  standalone full-PEX comparison at −0.478125 mV with
  `OMP_THREAD_LIMIT=1 python3 sim/comparator-pex/threshold_integration.py`.
- Status: **recorded, DIAGNOSTIC** (issue #662, 2026-12-30):
  [`reports/threshold.pvt.20261230.md`](reports/threshold.pvt.20261230.md) (JSON twin beside it). All three
  45-corner grids and nine probes ran on the independent-transient bench; every bracket is resolved, every
  injection and swap control passes, and no input is withheld from comparison. The schematic and device-only
  thresholds are 0.000 mV at all 45 corners, and full PEX is -0.725 to -0.375 mV (mean -0.515 mV), so the whole
  deterministic shift appears at the device-only -> full-PEX step (paired Monte-Carlo mean: -0.91 mV, a different
  quantity). This is not Row 1 compliance evidence and changes no DR-0002 bound or design. The grids ran on the
  Spot batch fleet (`klt-sim-b91ffb23bbc9`, `klt-sim-844b4fe394bf`, `klt-sim-f2fa83a133b4`) and the probes
  locally; the host's klt was updated during the campaign, and the report's input table gives the version of each
  envelope. The raw files are under
  `manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json`; the report ends with the commands
  that fetch them and run `--check`. The 2026-12-26 and 2026-12-29 manifests (`...-issue662-threshold`) describe
  the earlier shared-substrate bench and are superseded by this record. For a later campaign, generate with
  `make_threshold_report.py <dir> sim/comparator-pex/reports/threshold.pvt.<YYYYMMDD>`,
  then repeat with `--check`. For a second run on the same date, for example,
  the stem `threshold.pvt.20261229-b` uses the manifest
  `comparator-pex-20261229-issue662-threshold-b.manifest.json` and the store
  prefix `sim/comparator-pex/reports/20261229-issue662-threshold-b`.
  Local probes need `OMP_THREAD_LIMIT=1` on a loaded host, because the
  installed `spinit` asks for 8 threads.

## What ran, and what it proved

| Artifact | What it is |
|---|---|
| `layout/comparator/comparator.pex.spice` | The lumped-RC netlist `klt pex` extracted from `layout/comparator/comparator.gds` (`--deck sg13g2 --top comparator`, `--pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss`, `--pdk ihp-sg13g2`). 64 devices, 18 nets, 8 pins. sha256 `9bd443be...980a`. |
| `reports/pex.attempt-20261009.json` | The verbatim `klt pex --format json` envelope (klt 0.7.0+g4cbdfa769875, KLayout 0.30.12, `--backend local`). `status: error`; 30 `delta[]` rows, all `error`, all values `null`; `coverage.nothing_checked: true`. Carries `extraction.model` and `body_bias` verbatim. |
| `reports/batch-probe.regeneration.nominal.json` | The `klt sim --backend batch` probe of the nominal regeneration request (see "Why nothing simulated"). |

Facts from the extraction (these are extraction results, **not** simulation
results; the layout is the one whose `content_hash` is pinned by items 3 and 4):

- `body_bias.status: "biased"`, 0 unbiased devices, `unbiased_pmos_body_nets: []`.
  The disclosure item 7 requires is therefore the clean one.
- `extraction.model` is the lumped model: one series R per net terminal and one
  ground C per net, vertical-overlap coupling only (no lateral coupling: no
  `--critical-net` was declared), quasi-static (no frequency dependence), no
  distributed RC. It does not model fringe shielding or same-layer coupling.
- Totals: 252 R (593.6 ohm summed), 16 ground C (177.0 fF), 52 coupling C
  (2.39 fF).
- Per-net lumped C (fF), from `klt extract --parasitics`: `vinp` 3.26,
  `vinn` 3.45, `ln` 17.27, `lp` 17.11, `tail` 7.64, `clk` 15.14,
  `dout` 6.54, `doutb` 6.71. The input pair sees 0.197 fF (6.0 %, relative
  to `vinp`) more ground capacitance on `vinn` than on `vinp` (`Cvinn vinn
  vsubs 3.453621e-15` vs `Cvinp vinp vsubs 3.256586e-15`,
  `layout/comparator/comparator.pex.spice` lines 630 and 640). That is an observation about the
  extracted netlist; what it costs in offset or kickback is exactly the
  measurement that did not run.
- Extraction warnings carried by the envelope: layer 63/0 (26 shapes) is outside
  the sg13g2 deck's connectivity graph (already disclosed for item 4 in
  `manifests/README.md`).
- Extracted devices are the layout's 64 fingers with drawn `AS/AD/PS/PD`
  junction geometry; the schematic leg has 24 devices with no junction
  geometry. Part of any extracted delta will be that, not routing parasitics.

## Why nothing simulated

Every spec row needs the PSP103 OSDI compact model. Both places a `klt sim`
leg can run fail on that, independently of this design:

1. **Local (this host).** `ngspice-42` supports OSDI v0.3 only; the PDK's
   `psp103.osdi` targets v0.4 (built for ngspice 46, `sim/toolchain.json` pins
   `ngspice_min_major: 46`). `pre_osdi` prints
   `NGSPICE only supports OSDI v0.3 but ".../psp103.osdi" targets v0.4!`
   and the deck never elaborates. `python3 sim/run_corners.py --check-env`
   shows the same `toolchain: DRIFT` (floor 46, installed 42). Host tools are
   not changed from a sweep, so this was not worked around. The schematic
   leg cannot run either, so the existing harness records cannot be
   reproduced on this host.
2. **Batch fleet.** `options.osdi_preload` is refused outright for
   `--backend batch`; with `options.stage_model_inputs: true` the job is
   accepted, runs on a Spot `m7i.4xlarge`, and fails in 5 s with
   `batch_runner_version_mismatch`: the fleet runner image is klt **0.5.0**,
   the client 0.7.0. klt 0.5.0 has no `osdi_preload` support at all, so the
   corner could not be elaborated even if the version gate were bypassed.
   No grid was launched locally as a fallback (host rule).

The multi-corner PVT requests (`requests/*.pvt.json`, 45 points) and the Monte
Carlo rows (offset sigma, input-referred noise) were therefore **not run and
not submitted**: a one-corner probe already fails on the runner, so a 45-point
submit would only repeat it 45 times. Offset sigma and noise additionally need
`monte_carlo` sample counts and seeds committed with the result
(`CLAUDE.md`); they have no extracted-side result of any kind here.

| DR-0002 spec row | Bench (whole latch, `comparator_dut`) | Extracted-side result |
|---|---|---|
| Decision time vs overdrive / metastability | `comparator-regeneration` | not run (request: `requests/regeneration.{nominal,pvt}.json`) |
| Kickback | `comparator-kickback` | not run (`requests/kickback.{nominal,pvt}.json`) |
| Offset sigma (whole latch) | `comparator-offset-transient-mc` | request `requests/offset_mc.mc.json` (N=60/pt) and 3-sample probe: `reports/batch-mc-probe.20261031.md`; full grid not run |
| Input-referred noise (transient) | `comparator-transient-noise` | request `requests/noise.mc.json` (N=80/pt); 3-sample probe: `reports/batch-mc-probe.20261031.md`; one-point N=80 extracted run at tt/27C/1.20V: `reports/batch-mc-noise-nominal-n80.20261031.md`; 45-point grid not run |

`comparator-offset-mc` and `comparator-preamp-noise` are not in scope: they
instantiate `comparator_dut_analog`, the loop-broken sub-model, which has no
layout counterpart.

## How the setup works (so the run is a re-run, not a rewrite, once a backend exists)

`klt pex` swaps exactly one `.include` line for the extracted netlist and
reuses everything else byte-for-byte, and the layout covers only the core cell
`comparator`, not the `comparator_dut` wrapper (bias mirror `XMB`). So:

- `dut/comparator.schematic.sp` is the schematic leg: the `.subckt comparator`
  device cards from `design/comparator.spice`, verbatim, with the header pin
  order changed to the extractor's (`clk dout doutb vbias vdd vinn vinp vss`).
  Regenerate/verify with `make_reference.py [--check]`. **Pin order matters:**
  `klt pex` checks pin count only; the extractor writes pins alphabetically
  while the design's `comparator` declares them in signal order, and the
  testbench instantiates positionally (upstream
  [klayout-tools#2890](https://github.com/2AMLogic/klayout-tools/issues/2890)).
- `dut/tb_{regeneration,kickback}.sp` carry the stimulus lines of the committed
  benches verbatim, one `.include`, and the `comparator_dut` wrapper defined
  inline (`XMB` is identical on both legs and is not in the layout, which is a
  scope limit of the extracted leg). The wrapper is derived from the
  `.subckt comparator_dut` block of `design/comparator.spice`: header and the
  `XMB` bias-mirror card verbatim, the core instance re-pinned to the
  extractor's order (`x1 clk dout doutb ibias vdd vinn vinp vss comparator`).
  `make_testbenches.py [--check]`.
- `requests/*.json` are `klt sim` requests built from the benches' `tb.json`
  by `make_requests.py`: the `.meas` cards are the benches' `meas tran` lines
  verbatim; derived quantities (`tau_ps`, `kick_*_mv`, ...) are not requests
  and would be recomputed from the reported raw values in the delta table.
  `*.nominal.json` is one corner (mos_tt, 27 C, 1.20 V); `*.pvt.json` is the
  45-point grid (5 process x 3 supply x 3 temperature).
  `make_requests.py [--check]`.

### Freshness check (CI) and intentional regeneration

The committed `dut/*.sp` and `requests/*.json` are generated adapter inputs,
not evidence: they must always equal what the three generators derive from the
current `design/comparator.spice` (core and `comparator_dut` wrapper),
`sim/dut.json` (`dut_ib`, `dut_vcm`) and the source benches'
`sim/comparator-{regeneration,kickback}/testbench/` (stimulus fragment,
`.options`, `tran` analysis, `meas tran` cards). CI checks this in the
`harness-unit-tests` job (issue #123). Locally, from the repository root
(stdlib Python only; no PDK, ngspice, klt or batch submission):

```bash
python3 sim/comparator-pex/make_reference.py --check
python3 sim/comparator-pex/make_testbenches.py --check
python3 sim/comparator-pex/make_requests.py --check     # nominal and PVT
python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
```

`--check` never writes. On drift it exits non-zero and names each `missing:`
or `stale:` path. After an intentional source change, regenerate and commit
the result in the same change:

```bash
python3 sim/comparator-pex/make_reference.py
python3 sim/comparator-pex/make_testbenches.py
python3 sim/comparator-pex/make_requests.py
```

The check covers only these current generated inputs. `reports/`,
`layout/comparator/pex_report.json` and any campaign or result envelope are
append-only evidence and are never regenerated or compared by it.

Reproduce the committed envelope (changes nothing outside `/tmp`):

```bash
export PDK_ROOT=$HOME/share/pdk          # parent of ihp-sg13g2/
klt pex layout/comparator/comparator.gds \
  sim/comparator-pex/requests/regeneration.nominal.json \
  sim/comparator-pex/requests/kickback.nominal.json \
  --deck sg13g2 --top comparator --pdk ihp-sg13g2 --pdk-root "$PDK_ROOT" \
  --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss --backend local \
  --outdir /tmp/pex -o /tmp/comparator.pex.spice --format json
```

On a host whose ngspice loads OSDI v0.4 the same command yields real
`delta[]` rows. On this host it reproduces the `error` envelope above.

## Update 2026-10-30: batch probe passes; PVT/MC grids still open (issue #61)

`make_requests.py` now emits the supply as a `corners.params` axis (current klt rejects
`vdd_val` under `supply_v`) with `options.stage_model_inputs: true` and `timeout_s` 600 (was 3480; see `reports/batch-pvt-sizing.regeneration.20261030-b.md`), and the
four `requests/*.json` were regenerated. A one-corner batch probe of the regenerated nominal
request completed with 12/12 measurements: `reports/batch-probe.regeneration.nominal.20261030.md`.
The full PVT `klt pex` submit had not completed when the client wait cap expired; no PVT, Monte
Carlo or item-7 citation result exists yet, and item 7 is unchanged.

The 45-unit extracted job `klt-sim-c4adab23fc10` never reported past `elapsed_seconds: 14` (status frozen at
03:23:27Z) and `--attach` returned nothing within 280 s: `reports/batch-pvt-attach.regeneration.20261030-c.md`.
Still no PVT result; `klt pex` cannot shard a grid.

That job later finished `failed` (exit 4): 5 of 45 units passed (all `sf/novdd`, about 424 s each) and 40 were
killed at the 600 s `timeout_s`, so 600 s is too tight for the extracted netlist (sized from a 173 s schematic
sample). No delta table or item-7 verdict: `reports/batch-pvt-outcome.regeneration.20261030-d.md`.

A 3-unit extracted-side batch sample (tt / 27 C) finished in 230 s but errored on all 3 units: `td_c` reported "out of
interval" on the extracted netlist while the schematic side passed: `reports/batch-extracted-sample.regeneration.20261030-e.md`.
That is a post-layout finding to diagnose before the full grid is re-run; item 7 is unchanged.

## Update 2026-10-31: whole-latch MC requests expressed and probed (issue #61)

The offset and transient-noise Monte Carlo rows are now `klt sim` requests (`requests/{offset_mc,noise}.mc.json`,
generated with their bodies `dut/tb_{offset_mc,noise}.sp`). A 3-sample extracted probe of each ran on the batch
fleet end to end: `reports/batch-mc-probe.20261031.md`. The full grids, and so any sigma, are not run.

The extracted transient-noise row was then run at one point (tt / 27 C / 1.20 V, N = 80 trials per rung, via sharded
batch): `reports/batch-mc-noise-nominal-n80.20261031.md`. It shows a static extracted threshold of about -0.7 mV
(schematic about -0.1 mV) and no resolvable sigma difference at this N. The 45-point grid and any DR-0002 noise
verdict are not run.

## Upstream (`2AMLogic/klayout-tools`) friction

Already filed, and hit here: #2570 (no ihp-sg13g2 batch AMI), #2851 and #2948
(runner/client version skew), #2901 (older runner silently drops newer request
options), #2872 (`klt pex` drops `klt sim`'s per-corner diagnostics, so the
envelope cannot say why every row errored), #2890 (pin order). New, filed with
this change: **#2956** (a local ngspice that cannot load the OSDI library is
reported as "measurement produced no value", with no preflight or diagnostic
code).

## What closes the gap

Any one of: a worker with ngspice >= 46 (matching `sim/toolchain.json`) run as
a single-corner local `klt pex`; a fleet runner image with klt >= 0.7 and
`ihp-sg13g2` OSDI support (then the `*.pvt.json` requests plus an MC
`monte_carlo` request go to batch). Then cite the resulting envelope as item 7
in `manifests/sg13g2-comparator.json` and re-render
`manifests/t1-signoff-report.json`. The committed report is `status: error`
and must not be cited.

## Update 2026-10-31: offset Monte Carlo at the nominal point, N = 60 (issue #61)

`reports/batch-mc-offset-nominal-n60.20261031.md`: whole-latch offset, tt / 27 C / 1.20 V, seed 20260916, via sharded
batch. Sigma of `vos_mv` is 3.03 mV schematic and 3.41 mV extracted (single-point MC sigma, quantized at 3 mV; no
DR-0002 verdict). The 45-point offset grid and the noise Monte Carlo are still not run; item 7 stays `unmet`.

## Update 2026-10-31 (later): offset Monte Carlo at ss / 125 C / 1.08 V, N = 60 (issue #61)

`reports/batch-mc-offset-ss125-n60.20261031.md`: sigma of `vos_mv` is 3.42 mV schematic and 3.75 mV extracted at the
slow/hot/low-supply point (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002 verdict).
The remaining 43 offset points and the noise grid are still not run; item 7 stays `unmet`.

## Update 2026-10-31 (later still): transient-noise Monte Carlo at ss / 125 C / 1.08 V, N = 80 (issue #61)

`reports/batch-mc-noise-ss125-n80.20261031.md`: 77 of 80 trials compared; 3 extracted trials aborted with `timestep
too small` (envelope `status: error`, kept as a finding). Extracted static threshold about -1.3 mV (schematic about
-0.1 mV; nominal point about -0.7 mV); sigmas not distinguishable at this N. One-point result, no DR-0002 verdict; the
remaining noise and offset grid points are not run; item 7 stays `unmet`.

## Update 2026-10-31 (latest): offset Monte Carlo at ff / -40 C / 1.32 V, N = 60 (issue #61)

`reports/batch-mc-offset-ff-40c-n60.20261031.md`: 57 of 60 samples compared; one 3-sample shard never started on the
fleet (`batch_poll_timeout`, envelope `status: error`, kept as a finding). Sigma of `vos_mv` is 2.86 mV schematic and
3.34 mV extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002 verdict). The
remaining 42 offset points and the noise grid are still not run; item 7 stays `unmet`.

## Update 2026-10-31 (final): transient-noise Monte Carlo at ff / -40 C / 1.32 V, N = 80 (issue #61)

`reports/batch-mc-noise-ff-40c-n80.20261031.md`: 80 of 80 trials compared, envelope `status: pass`. Extracted static
threshold about -0.5 mV (schematic about -0.1 mV); sigmas not distinguishable at this N. The noise Monte Carlo now has
the same three PVT points (tt, ss, ff) as the offset Monte Carlo. One-point results, no DR-0002 verdict; the remaining
grid points are not run; item 7 stays `unmet`.

## Update 2026-10-31 (failed attempt): offset Monte Carlo at sf / 27 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-sf-27c-n60.20261031.md`: the extracted side of all 60 samples came back `lost_shard`
(`Broken pipe` at collect), so there is no comparison and no extracted sigma at the skew corner; the schematic side
produced 57 of 60 values. Recorded as a failed run, not a result. Item 7 stays `unmet`; the skew-corner offset evidence
is still missing.

## Update 2026-10-31 (re-run): offset Monte Carlo at sf / 27 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-sf-27c-n60.20261031-b.md`: re-run of the earlier failed sf attempt, now complete (60 of 60
samples compared, envelope `status: pass`). Sigma of `vos_mv` is 2.99 mV schematic and 3.41 mV extracted (single-point MC
sigma, quantized at 3 mV; no difference established; no DR-0002 verdict). The remaining 41 offset points and `fs`, and the
noise grid, are still not run; item 7 stays `unmet`.

## Update 2026-10-31 (sf noise): transient-noise Monte Carlo at sf / 27 C / 1.20 V, N = 80 (issue #61)

`reports/batch-mc-noise-sf-27c-n80.20261031.md`: 80 of 80 trials compared, envelope `status: pass`. Extracted static
threshold about -0.5 mV (schematic about -0.25 mV); sigmas not distinguishable at this N. The noise Monte Carlo now has
tt, ss, ff and sf points. One-point results, no DR-0002 verdict; the remaining grid points are not run; item 7 stays
`unmet`.

## Update 2026-10-31 (fs offset): offset Monte Carlo at fs / 27 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-fs-27c-n60.20261031.md`: 57 of 60 samples compared; one 3-sample extracted shard was lost when
the client's `--attach` was interrupted by my own wait cap (envelope `status: error`, kept as a finding). Sigma of
`vos_mv` is 3.02 mV schematic and 3.23 mV extracted (single-point MC sigma, quantized at 3 mV; no difference
established; no DR-0002 verdict). The offset Monte Carlo now has tt, ss, ff, sf and fs points. The remaining grid
points and `fs` noise are not run; item 7 stays `unmet`.

## Update 2026-10-31 (fs noise): transient-noise Monte Carlo at fs / 27 C / 1.20 V, 77 of 80 trials (issue #61)

`reports/batch-mc-noise-fs-27c-n80.20261031.md`: 77 of 80 trials compared; one 3-trial extracted shard was lost when the
client's `--attach` was interrupted by my own wait cap (envelope `status: error`, kept as a finding). Extracted static
threshold about -0.4 mV (schematic about -0.25 mV); sigmas not distinguishable at this N. The noise Monte Carlo now has
tt, ss, ff, sf and fs points. One-point results, no DR-0002 verdict; the remaining grid points are not run; item 7 stays
`unmet`.

## Update 2026-10-31 (1.32 V offset): offset Monte Carlo at tt / 27 C / 1.32 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-132v-n60.20261031.md`: 60 of 60 samples compared, envelope `status: pass` (the point whose
submit failed on the shared vCPU quota in the previous pass). Sigma of `vos_mv` is 2.93 mV schematic and 3.40 mV
extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002 verdict). The remaining grid
points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (1.32 V noise): transient-noise Monte Carlo at tt / 27 C / 1.32 V, N = 80 (issue #61)

`reports/batch-mc-noise-tt-132v-n80.20261101.md`: 77 of 80 trials compared; one 3-trial schematic shard
(`klt-sim-edeeec291ff4`) never started on the fleet (`batch_poll_timeout` after 1800 s; envelope `status: error`, kept as
a finding), after an earlier submit was cut off by a daemon restart. Probit-fit sigma is 0.92 mV schematic and 0.72 mV
extracted, static threshold about -0.03 mV schematic and -0.47 mV extracted (single-point result; no difference
established; no DR-0002 verdict). The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (1.08 V offset): offset Monte Carlo at tt / 27 C / 1.08 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-108v-n60.20261101.md`: 57 of 60 samples compared; one 3-sample extracted shard
(`klt-sim-49b69a062f46`) never started on the fleet (`batch_poll_timeout` after 1800 s; envelope `status: error`, kept as
a finding). Sigma 3.29 mV schematic and 3.50 mV extracted (single-point MC sigma, quantized at 3 mV; no difference
established; no DR-0002 verdict). The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (1.08 V noise): transient-noise Monte Carlo at tt / 27 C / 1.08 V, 78 of 80 trials (issue #61)

`reports/batch-mc-noise-tt-108v-n80.20261101.md`: 78 of 80 trials compared; one 2-trial schematic shard
(`klt-sim-b46075ede4e5`) never started on the fleet (`batch_poll_timeout` after 1800 s; envelope `status: error`, kept as
a finding). Probit-fit sigma is 0.89 mV schematic and 0.88 mV extracted, static threshold about -0.06 mV schematic and
-0.59 mV extracted (single-point result; no difference established; no DR-0002 verdict). The remaining grid points are
not run; item 7 stays `unmet`.

## Update 2026-11-01 (125 C offset): offset Monte Carlo at tt / 125 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-125c-n60.20261101.md`: all 60 samples compared, envelope `status: pass`. Sigma 3.23 mV
schematic and 3.45 mV extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002
verdict). A first run of this point lost its data to my own output handling and was resubmitted (disclosed in the
report). The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (125 C noise): transient-noise Monte Carlo at tt / 125 C / 1.20 V, 77 of 80 trials (issue #61)

`reports/batch-mc-noise-tt-125c-n80.20261101.md`: 77 of 80 trials compared; one 3-trial extracted shard
(`klt-sim-afa888b806e0`) never started on the fleet (`batch_poll_timeout` after 1800 s; envelope `status: error`, kept as
a finding). Probit-fit sigma is 0.96 mV schematic and 1.38 mV extracted (the extracted `d_plus` rung is 77/77 and was
clamped, so no difference is established), static threshold about -0.16 mV schematic and -1.20 mV extracted
(single-point result; no DR-0002 verdict). The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (-40 C offset): offset Monte Carlo at tt / -40 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-m40c-n60.20261101.md`: all 60 samples compared, envelope `status: pass`. Sigma 3.03 mV
schematic and 3.37 mV extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002
verdict). The first submit was cut off by my own command timeout and was resubmitted (disclosed in the report). The
remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (-40 C noise): transient-noise Monte Carlo at tt / -40 C / 1.20 V, N = 80 (issue #61)

`reports/batch-mc-noise-tt-m40c-n80.20261101.md`: all 80 trials compared, envelope `status: pass`. Probit-fit sigma is
0.78 mV schematic and 0.70 mV extracted (extracted `d_plus` rung 80/80, clamped, so no difference is established), static
threshold about +0.05 mV schematic and -0.33 mV extracted (single-point result; no DR-0002 verdict). The first submit was
cut off by my own command timeout and was resubmitted (disclosed in the report). The remaining grid points are not run;
item 7 stays `unmet`.

## Update 2026-11-01 (ff / 125 C offset): offset Monte Carlo at ff / 125 C / 1.32 V, 45 of 60 samples (issue #61)

`reports/batch-mc-offset-ff-125c-132v-n60.20261101.md`: 45 of 60 samples compared; five 3-sample extracted shards were
`interrupted` on the fleet and lost when my 1500 s attach cap ended (envelope `status: error`, kept as a finding, not
resumed). Sigma on the 45 paired samples is 3.11 mV schematic and 3.42 mV extracted (single-point MC sigma, quantized at
3 mV; no difference established; no DR-0002 verdict). The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (ff / 125 C noise): transient-noise Monte Carlo at ff / 125 C / 1.32 V, 77 of 80 trials (issue #61)

`reports/batch-mc-noise-ff-125c-132v-n80.20261101.md`: 77 of 80 trials compared; three extracted trials (`mc39`, `mc50`,
`mc53`) have no value because three batch jobs reported `failed` (envelope `status: error`, kept as a finding, not
re-run). Probit-fit sigma is 0.79 mV schematic and 1.19 mV extracted (extracted `d_plus` rung 77/77, clamped, so no
sigma difference is established), static threshold about 0.0 mV schematic and -0.71 mV extracted; the extracted
`d_minus` rung (33/77 vs 11/77) is visibly higher. Single-point result; no DR-0002 verdict. The remaining grid points
are not run; item 7 stays `unmet`.

## Update 2026-11-01 (ss / -40 C offset): offset Monte Carlo at ss / -40 C / 1.08 V, N = 60 (issue #61)

`reports/batch-mc-offset-ss-m40c-108v-n60.20261101.md`: all 60 samples compared, envelope `status: pass`. Sigma 3.29 mV
schematic and 3.36 mV extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002
verdict). The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (ss / -40 C noise): transient-noise Monte Carlo at ss / -40 C / 1.08 V, 80 of 80 trials (issue #61)

`reports/batch-mc-noise-ss-m40c-108v-n80.20261101.md`: all 80 trials compared, envelope `status: pass`. The extracted
latch decides LOW in all `d_zero` and `d_minus` trials and in 65 of 80 `d_plus` trials (schematic: 40, 13 and 69 of 80
HIGH); 20 extracted `d_plus` outputs are unresolved at the 5 ns sample. Two rungs are clamped, so the probit fit (sigma
0.97 mV schematic, 0.62 mV extracted; theta -0.02 mV vs +1.55 mV) is rough. Single-point result; no DR-0002 verdict. The
noise Monte Carlo point list is now complete with the offset list; item 7 stays `unmet` until the DR-0002 rows, the
citation, hash and regenerated signoff report are done.

## Update 2026-11-01 (roll-up): per-point Monte Carlo roll-up of the recorded extracted points (issue #61)

`reports/mc-rollup.20261101.{md,json}`, generated by `make_mc_rollup.py` (checked by `tests/test_mc_rollup.py`) from the
committed per-point reports only; nothing was simulated. It lists 11 offset points and 11 noise points of the 45-point
grid, with schematic and extracted sigma, compared counts and the quoted, unchanged DR-0002 Targets. Noise points
`tt/27C/1.20V` and `ss/125C/1.08V` have no committed fit and are listed as such. Each sigma is a single-point Monte Carlo
sigma, so the roll-up is not a grid result and not a DR-0002 verdict; two noise points (ff/125C/1.32V, tt/125C/1.20V)
have extracted fits above 1.0 mV, as findings. Item 7 stays `unmet`: `klt signoff` accepts only a `klt pex` report, and
the committed one is the single-corner run, so the manifest citation and signoff report are unchanged.

## Update 2026-11-01 (ss / 27 C offset and noise): Monte Carlo at ss / 27 C / 1.08 V (issue #61)

`reports/batch-mc-offset-ss-27c-108v-n60.20261101.md`: all 60 samples compared, envelope `status: pass`. Sigma 3.23 mV
schematic and 3.36 mV extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002
verdict).

`reports/batch-mc-noise-ss-27c-108v-n80.20261101.md`: 76 of 80 trials compared; four extracted trials (`mc13`, `mc46`,
`mc53`, `mc76`) have no value because ngspice aborted with `timestep_too_small` (the documented `trnoise()` limitation),
kept as a finding, not re-run. Probit-fit sigma is 1.03 mV schematic and 0.51 mV extracted (no rung clamped); the
schematic fit is slightly above the quoted 1.0 mV Target, as a one-point restatement and not a Row 2 verdict. Nine
extracted trials are unresolved at the 5 ns sample. Several earlier submit attempts were cut off by my own session limits
and their jobs were not collected (disclosed in both reports).

`reports/mc-rollup.20261101-b.{md,json}` regenerates the per-point roll-up (12 offset and 12 noise points of the 45-point
grid); `mc-rollup.20261101.*` is kept unchanged as history, and `tests/test_mc_rollup.py` checks the newer one. The
remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-01 (ff / 27 C offset): offset Monte Carlo at ff / 27 C / 1.32 V, N = 60 (issue #61)

`reports/batch-mc-offset-ff-27c-132v-n60.20261101.md`: all 60 samples compared, envelope `status: pass`. Sigma 2.93 mV
schematic and 3.40 mV extracted (single-point MC sigma, quantized at 3 mV; no difference established; no DR-0002
verdict). The quantized values equal those of the tt / 27 C / 1.32 V point sample for sample (same seed, 3 mV staircase;
raw values differ), disclosed in the report. `reports/mc-rollup.20261101-c.{md,json}` regenerates the per-point roll-up
(13 offset and 10 noise points of the 45-point grid, counted from the committed reports); `mc-rollup.20261101-b.*` is kept
unchanged as history, and `tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7
stays `unmet`.

## Update 2026-11-01 (ff / 27 C noise): transient-noise Monte Carlo at ff / 27 C / 1.32 V, N = 80 (issue #61)

`reports/batch-mc-noise-ff-27c-132v-n80.20261101.md`: all 80 trials compared on both sides, envelope `status: pass`
(240 rows, 0 failed, 0 errored). Probit-fit sigma is 0.81 mV schematic and 0.91 mV extracted (no rung clamped, so no
difference is established), static threshold about -0.06 mV schematic and -0.24 mV extracted (single-point result; no
DR-0002 verdict). `reports/mc-rollup.20261101-d.{md,json}` regenerates the per-point roll-up from the committed reports;
`mc-rollup.20261101-c.*` is kept unchanged as history, and `tests/test_mc_rollup.py` checks the newer one. The remaining
grid points are not run; item 7 stays `unmet`.

## Update 2026-11-02 (fs / 125 C offset): offset Monte Carlo at fs / 125 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-fs-125c-n60.20261102.md`: all 60 samples compared, envelope `status: pass`. Sigma 3.23 mV
schematic and 3.57 mV extracted (single-point MC sigma, quantized at 3 mV; ratio 1.11, no difference established; no
DR-0002 verdict). `reports/mc-rollup.20261102.{md,json}` regenerates the per-point roll-up (14 offset and 11 noise points
of the 45-point grid, counted from the committed reports); `mc-rollup.20261101-d.*` is kept unchanged as history, and
`tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (fs / -40 C offset): offset Monte Carlo at fs / -40 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-fs-m40c-n60.20261103.md`: all 60 samples compared, envelope `status: pass`. Sigma 2.97 mV
schematic and 3.37 mV extracted (single-point MC sigma, quantized at 3 mV; ratio 1.14, no difference established; no
DR-0002 verdict). `reports/mc-rollup.20261103.{md,json}` regenerates the per-point roll-up (15 offset and 11 noise points
of the 45-point grid, counted from the committed reports); `mc-rollup.20261102.*` is kept unchanged as history, and
`tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (sf / 125 C offset): offset Monte Carlo at sf / 125 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-sf-125c-n60.20261103.md`: 57 of 60 samples compared, envelope `status: error` (shard job
`klt-sim-65ae84a69bdc`, extracted side, samples 0 to 2, never started on the fleet and hit `batch_poll_timeout`; not
re-run, nothing ran locally). Sigma 3.17 mV schematic and 3.44 mV extracted over the 57 paired samples (single-point MC
sigma, quantized at 3 mV; ratio 1.08, no difference established; no DR-0002 verdict).
`reports/mc-rollup.20261103-b.{md,json}` regenerates the per-point roll-up (16 offset and 11 noise points of the 45-point
grid, counted from the committed reports); `mc-rollup.20261103.*` is kept unchanged as history, and
`tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (sf / -40 C offset): offset Monte Carlo at sf / -40 C / 1.20 V, N = 60 (issue #61)

`reports/batch-mc-offset-sf-m40c-n60.20261103.md`: 57 of 60 samples compared, envelope `status: error` (shard job
`klt-sim-924c73f17b2f`, extracted side, samples 0 to 2, never started on the fleet and hit `batch_poll_timeout`; not
re-run, nothing ran locally). Sigma 2.97 mV schematic and 3.31 mV extracted over the 57 paired samples (single-point MC
sigma, quantized at 3 mV; ratio 1.11, no difference established; no DR-0002 verdict).
`reports/mc-rollup.20261103-c.{md,json}` regenerates the per-point roll-up (17 offset and 11 noise points of the 45-point
grid, counted from the committed reports); `mc-rollup.20261103-b.*` is kept unchanged as history, and
`tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (tt / -40 C / 1.08 V offset): offset Monte Carlo at tt / -40 C / 1.08 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-m40c-108v-n60.20261103.md`: 57 of 60 samples compared, envelope `status: error` (shard job
`klt-sim-c9991d25f6c6`, extracted side, samples 51 to 53, never started on the fleet; not re-run, nothing ran locally).
Sigma 3.28 mV schematic and 3.38 mV extracted over the 57 paired samples (single-point MC sigma, quantized at 3 mV;
ratio 1.03, no difference established; no DR-0002 verdict). `reports/mc-rollup.20261103-d.{md,json}` regenerates the
per-point roll-up (18 offset and 11 noise points of the 45-point grid, counted from the committed reports);
`mc-rollup.20261103-c.*` is kept unchanged as history, and `tests/test_mc_rollup.py` checks the newer one. The remaining
grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (tt / 125 C / 1.08 V offset): offset Monte Carlo at tt / 125 C / 1.08 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-125c-108v-n60.20261103.md`: 57 of 60 samples compared, envelope `status: error` (shard job
`klt-sim-024f4ac6202c`, extracted side, samples 3 to 5, recorded `lost_shard`; not re-run, nothing ran locally).
Sigma 3.41 mV schematic and 3.74 mV extracted over the 57 paired samples (single-point MC sigma, quantized at 3 mV;
ratio 1.10, no difference established; no DR-0002 verdict). `reports/mc-rollup.20261103-e.{md,json}` regenerates the
per-point roll-up (19 offset and 11 noise points of the 45-point grid, counted from the committed reports);
`mc-rollup.20261103-d.*` is kept unchanged as history, and `tests/test_mc_rollup.py` checks the newer one. The remaining
grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (tt / 125 C / 1.32 V offset): offset Monte Carlo at tt / 125 C / 1.32 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-125c-132v-n60.20261103.md`: 48 of 60 samples compared, envelope `status: error` (four
extracted shard jobs lost: three reported `interrupted`, one never started; samples 0 to 2, 33 to 38 and 48 to 50; not
re-run, nothing ran locally). Sigma 3.26 mV schematic and 3.54 mV extracted over the 48 paired samples (single-point MC
sigma, quantized at 3 mV; ratio 1.09, no difference established; no DR-0002 verdict).
`reports/mc-rollup.20261103-f.{md,json}` regenerates the per-point roll-up (20 offset and 11 noise points of the 45-point
grid, counted from the committed reports); `mc-rollup.20261103-e.*` is kept unchanged as history, and
`tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-03 (failed attempt, tt / -40 C / 1.32 V offset): offset Monte Carlo at tt / -40 C / 1.32 V, N = 60 (issue #61)

`reports/batch-mc-offset-tt-m40c-132v-n60.20261103.md`: no extracted sample has a value (57 of 60 `lost_shard`,
`Broken pipe` at collect; samples 27 to 29 lost on the schematic side), so there is no comparison and no extracted sigma at
this point. The schematic side produced 57 of 60 values (sigma 3.01 mV, not a result of this comparison). Recorded as a
failed run, not a result; the run could not be re-collected after the first `--attach` consumed the shard map, and nothing
ran locally. `reports/mc-rollup.20261103-g.{md,json}` regenerates the per-point roll-up (the point is listed with no data,
so the count of points with data is unchanged); `mc-rollup.20261103-f.*` is kept unchanged as history, and
`tests/test_mc_rollup.py` checks the newer one. The remaining grid points are not run; item 7 stays `unmet`.

## Update 2026-11-14 (ss / 125 C fill-in): the three unmeasured extracted regeneration corners, measured (issue #417)

`reports/batch-extracted-ss125.regeneration.20261114.md`: the **ss / 125 C / `vdd_val` 1.08, 1.2, 1.32** corners
that `batch-extracted-grid.regeneration.20261031.md` recorded as an unmeasured gap now have extracted-side data.
All 3 corners compared on both sides, 36 delta rows (33 passed, 0 failed, 3 errored), on the batch fleet with
nothing run locally: schematic job `klt-sim-55fa249b7bd4` (13 s), extracted job `klt-sim-48d01a80ae36` (45 s),
client `klt 0.9.2.dev1024+g8da9718f0cb6` (a development build, out of the 0.8.0 pin — see #416), throwaway request
restricted to those corners at `timeout_s` 1800 (the committed `requests/regeneration.pvt.json` is unchanged).
`td_a` +142.6 % median (+133.7 .. +148.4), `td_b` +134.9 % (+123.7 .. +145.7), `q_dec` -11.4 % (-14.9 .. -9.4) —
all inside the range the other 42 corners already span. The 3 `td_c` rows are recorded **as errored** (`out of
interval`), the same post-layout finding as at all 45 corners of the 10-31 grid; its cause is not re-isolated.
The 10-31 report is byte-unchanged. Three corners are not a grid result and carry **no DR-0002 verdict**; item 7
stays `unmet` and the remaining Monte Carlo points of #61 are untouched.

## Update 2026-11-15: `make_delta_table.py` reads the derived extract shape (issue #445)

`render()` now accepts the repo's derived-extract shape beside a `klt pex` envelope: `klt pex`
writes `delta[]` for single-request and batch runs alike, while `rows[]` is the repo's own
derived-extract convention (the shape `make_mc_rollup.py` reads), used when the full envelope
JSON is too large to commit — as in
`reports/batch-extracted-grid.regeneration.20261031.json` (540 `delta[]` rows over 45 corners;
the 6.6 MB envelope is not committed). The extract's provenance is mapped, not dropped: the
rendered table records the extract's `client` klt version as `klt_version`, carries
`klt_git_commit` as a new field, and its `envelope_status` restates klt's own status
convention from the recorded passed/failed/errored counts (error when any row failed or
errored, pass otherwise; left null when the extract records no counts). An envelope carrying
both `delta[]` and `rows[]` is refused as ambiguous, and a rendered table — which also
carries `rows[]`, plus `source_envelope`/`spec_row_prefix` — is refused, so the renderer
cannot ingest its own output. Bare `spec_row` names still need `--bench` (issue #417).
Tests: `tests/test_delta_table.py` (`DerivedExtract`), including the committed grid file
(540 rows, `pvt_grid_points` 45, non-null provenance) and a CLI run of it. No committed
report changed; `sim/` stays append-only.

## Update 2026-12-05: offset Monte Carlo grid complete at 45 of 45 points, via the released client (issue #61)

`reports/batch-extracted-grid.offset-mc.20261205.md`: the 24 offset grid points that had no record, plus re-runs of
the 10 points whose record was missing samples (including the failed tt / -40 C / 1.32 V run), measured on the batch
fleet with the released client `klt 0.9.2` (the `manifests/klt-pin.json` build; runner klt 0.9.0, `match`); nothing
ran locally. A bounded 3-sample probe ran first and reproduces the 2026-10-31 probe value for value
(`reports/batch-mc-probe.offset_mc.20261205.json`). Ten `klt pex --backend batch` runs, 136 shard jobs at 30 units
per job (a 30-unit job of this bench ran in 14 to 64 s; the earlier points used 3 units per job), all `done` exit 0,
no lost shard, no capacity refusal. Every point: 60 of 60 samples compared, envelope `pass`.

`reports/mc-rollup.20261205.{md,json}` regenerates the per-point roll-up (45 offset and 11 noise points with data of
45); `mc-rollup.20261103-g.*` is kept unchanged as history, and `tests/test_mc_rollup.py` checks the newer one. Over
the grid, per-point schematic sigma is 2.68 to 3.84 mV and extracted sigma 2.95 to 3.78 mV (ratio 0.85 to 1.17, above
1 at 37 of 45 points); the largest extracted 3 sigma is 11.34 mV. These are single-point sigmas with about 9 %
relative uncertainty: **no DR-0002 verdict**, no bound changed, item 7 stays `unmet`.

Two things to know when reading the records. (1) **Seed scope.** The requests do not declare
`monte_carlo.seed_scope`, so klt's default `per_corner` keys each sample's mismatch draw on the point's position in
the submitted request's corner list. The 6 re-runs that were first in their request reproduce the superseded record
exactly; the 4 that were second are a different 60-die draw of the same point. Each new record states its corner
index. (2) 11 offset points keep their development-client records and were not re-run. The transient-noise grid (11
of 45 points with a fit), the DR-0002 verdicts, `td_c` and the item-7 citation, hash and signoff regeneration remain
open.

## Update 2026-12-06: transient-noise Monte Carlo grid complete at 45 of 45 points, one job per side (issue #61)

`reports/batch-extracted-grid.noise-mc.20261206.md`: the whole transient-noise grid re-measured on
the batch fleet with the released client `klt 0.9.2` (the `manifests/klt-pin.json` build; runner klt
0.9.0, `match`); nothing ran locally. The run shape is what made it possible. ngspice draws each
`trnoise()` stream from the process id, not from `monte_carlo.seed`, so the 3-trial shard jobs of
the earlier points repeated noise streams across jobs: the 13 earlier noise records hold 19 to 50
distinct trials of 80 per side (counted from their committed samples). One job of 80 units gives a
distinct stream to every trial, so each point is one job per side (`--max-units-per-job 80`): 90
jobs of 17 to 81 s, 3556 of 3600 trials compared (44 extracted trials `timestep_too_small`, kept as
a finding), 3552 schematic and 3556 extracted trials distinct.

`reports/mc-rollup.20261206.{md,json}` regenerates the per-point roll-up (45 offset and 45 noise
points with data). It keeps the noise record with the most distinct trials per point, lists the 13
earlier noise records as superseded and carries a `distinct` column; `mc-rollup.20261205.*` is kept
unchanged as history, and `tests/test_mc_rollup.py` checks the newer one.

Per point: schematic sigma 0.94 to 1.41 mV; extracted sigma 0.43 to 1.05 mV at the 42 points with a
resolved slope, static threshold -0.70 to -0.10 mV (schematic -0.14 to +0.20 mV); extracted over
schematic sigma 0.32 to 0.81. At the three ss / -40 C points the extracted latch does not follow the
applied overdrive within 5 ns and has no slope. Read with the schematic bench's own estimator, the
schematic leg has the ratified record's magnitude (grid mean 1.18 mV against 1.335 mV) where the
earlier records were the outlier (0.86 mV at their 13 points). Single-point sigmas, no grid result:
**no DR-0002 verdict**, no bound changed, item 7 stays `unmet`.

New tooling: `make_noise_record.py` derives a per-point record from a collected `klt pex` envelope
(counts, the three-rung least-squares probit fit, the bench's two-rung estimator, distinct-trial
counts, provenance) and checks committed records: `--check-fits` reproduces the 2026-11-01 fits and
shows the three 2026-10-31 fits had not converged, `--recount` counts distinct trials, `--shared`
shows the outcomes two jobs of one corner share. Tests: `tests/test_noise_record.py`. Two limits
carried in every record: the request's seed reproduces none of this noise, and jobs draw from one
common sequence of streams, so points and sides of the grid share noise; per-point sigmas stand,
differences between points are not independent.

## Update 2026-12-06 (later): the 45-corner PVT grid as one `klt pex` report, cited for item 7 (issue #61)

`reports/batch-extracted-grid.pvt.20261206.md`: one `klt pex` run of the committed `requests/regeneration.pvt.json`
and `requests/kickback.pvt.json`, unmodified and in place, on the batch fleet with the released client `klt 0.9.2`
(the `manifests/klt-pin.json` build; runner klt 0.9.0, `match`); nothing ran locally. The envelope is committed
whole as `reports/pex.grid.pvt.20261206.json` (1.8 MB) and is the file `manifests/sg13g2-comparator.json` cites for
item 7. All 45 corners are compared on both sides for both benches: 1350 rows, 1305 passed, 0 failed, 45 errored.
Every errored row is `regeneration.pvt.td_c`; the envelope is `status: error`, so item 7 renders `unmet` /
`check_failed` and the frozen signoff report is byte-identical to a fresh render.

A bounded probe ran first (`reports/pex.batch-probe.nominal.20261206.json`): the two committed nominal requests from
the released client reproduce all 30 rows of `layout/comparator/pex_report.json` value for value. The grid likewise
reproduces the 2026-10-31 kickback grid (810 of 810 rows), the 2026-11-14 ss / 125 C fill-in (36 of 36) and every
row of the 2026-10-31 regeneration grid that had an extracted value.

**First full-grid DR-0002 Row 3 statement on the extracted netlist**, from `make_delta_table.py` over the envelope
(`reports/batch-extracted-grid.pvt.20261206.json`; no bound changed):

- `td_a` (50 mV overdrive, Target <= 1.5 ns): extracted 1.338 to 2.994 ns against schematic 0.596 to 0.850 ns;
  **NOT MET at 43 of 45 corners**, within at ff / 125 C / 1.08 V and 1.20 V. Decision states valid at 45 of 45.
- `td_c` (0.1 mV overdrive, <= 2.0 ns): **not established**; no extracted value at any corner and `dc_first` wrong
  at all 45 (the extracted `dcn` node is already high before the input flips).

The kickback rows carry no DR-0002 verdict (no mapping in the renderer); part of the `td_a` excess is device
representation, per `reports/devonly-attribution.20261011.md`. The Monte Carlo grids of 2026-12-05 and 2026-12-06
are unchanged: per-point records, not part of the cited report.

Tests: `tests/test_delta_table.py` (`CommittedFullGrid`: the envelope renders whole, the committed table is that
render, the nominal corner equals the single-corner report) and `tests/test_item7_citation.py` (the item-7 pin
equals the envelope's layout hash and re-hashes the GDS; every schematic-side input re-hashes; the envelope is at
the pinned build). Still open under #61: any extracted kickback or power verdict, the Row 1 and Row 2 statistics as
grid results, and the cause of the `td_c` finding; item 7 stays `unmet`. Friction filed with this run:
[klayout-tools#9107](https://github.com/2AMLogic/klayout-tools/issues/9107), an unsharded `klt pex --submit-only`
that carried `--wait-for-capacity` cannot be collected by a flag-less `--attach` in 0.9.2 (sharded submits collect).

## Update 2026-12-06 (later): DR-0002 Rows 1, 2, 4 and 5 stated on the extracted netlist (issue #61)

Two derived records, each made by its own tool from evidence that was already committed; nothing was simulated and
nothing ran locally. No bound changed. With Row 3 in `batch-extracted-grid.pvt.20261206.md`, every DR-0002 row now has a
statement on the extracted netlist.

`reports/mc-grid.20261206.{md,json}`, made by `make_mc_grid.py` from the per-point records that `mc-rollup.20261206.json`
names:

- **Row 1, offset sigma**, with DR-0002's own per-point statistic (3 sigma net of the 3 mV staircase quantization, N = 60;
  `sim/kltsim/grade.py` `three_sigma_dr_basis`): extracted 8.38 to 10.94 mV, worst at tt / 125 C / 1.08 V. Target
  <= 15 mV **met at 45 of 45 points**; Stretch <= 8 mV **not met at 45 of 45**. The schematic leg of the same records:
  7.52 to 11.12 mV, Target met, Stretch not met at 43 of 45. The roll-up's `3 sigma` column is 3 x the sample sigma and
  reads 0.4 to 0.5 mV higher; the ratified statistic is the one net of the quantization.
- The row's statistic is the sigma alone. Reported beside it, not part of the row: the paired shift, extracted minus
  schematic over the same 60 samples, is negative at 45 of 45 points (-1.30 to -0.45 mV, mean -0.91 mV; beyond two
  standard errors at 3 points). The extracted netlist carries a systematic input-referred shift of about -0.9 mV.
- Row 1 basis as run: 34 points were measured with the released client 0.9.2 and 11 keep their development-client records;
  every record declares seed 20260916, at klt's default `per_corner` seed scope, which is not the seed common across
  points that DR-0002's schematic record used.
- **Row 2, input-referred noise**, with the designated statistic (the two-rung probit-slope sigma, summarised by the
  grid-wide mean; `grade.py` `mc_probit_noise`): **not established** on the extracted leg. 12 of 45 points are valid under
  the grader's rules, 0.54 to 0.81 mV, partial mean 0.670 mV, not graded. The +1 mV rung is saturated at 14 points and the
  -1 mV rung at one, so the statistic has no value at 15; 24 points compare fewer than 80 trials (44 extracted trials
  `timestep_too_small`); the zero-overdrive rung reads 0.00 at two of the three ss / -40 C points.
- Read leniently (every point with a value: 30 of 45), the extracted mean is 1.131 mV, and one of those points is
  14.05 mV (ss / -40 C / 1.20 V), where the latch does not follow the applied overdrive. The schematic leg read the same
  way is a complete grid with mean 1.182 mV, consistent with the ratified 1.335 mV; 19 of its points are valid under the
  grader's rules.
- **A correction to the reading above.** The "extracted sigma 0.43 to 1.05 mV" of the 2026-12-06 roll-up section is the
  three-rung least-squares fit, which is not the designated statistic, and at 15 points that fit rests on a clamped,
  saturated +1 mV rung. Under the designated statistic the extracted leg has no value at those points, and its partial
  means do not support reading the extracted latch as quieter than the schematic. The saturation follows from the static
  threshold the fit shows (-0.70 to -0.10 mV extracted, against -0.14 to +0.20 mV schematic): the sign and the order are
  those of the offset shift under Row 1. The same extracted netlist reads `dc_first` wrong at all 45 corners in the
  deterministic bench and has no `td_c`; whether that and the saturated rungs have one cause is not established here.

`reports/row45-grid.pvt.20261206.{md,json}`, made by `make_row45_table.py` from the node rows of `pex.grid.pvt.20261206.json`:

- The committed requests emit node measurements, not the bench's composite keys, so each quantity is rebuilt with the
  bench's own definitions (`sim/kltsim/benches.py`). Check: the schematic leg reproduces every number DR-0002 quotes for
  its schematic record `20260916-022249-36773c7`: peak 87.66 to 143.30 mV against 87.7 to 143.3, residue 1.74 to
  15.42 uV against 1.70 to 15.40, charge estimate 8.77 to 14.33 fC/side against 8.8 to 14.3, static current 20.22 to
  20.83 uA.
- **Row 4b, signal-dependent residue**: extracted 3.18 to 16.44 uV, worst at ss / -40 C / 1.08 V and higher than the
  schematic at every point (1.06 to 2.28 times). Target <= 100 uV **met at 45 of 45 points**; Stretch <= 30 uV
  **met at 45 of 45**; both floating-input decision gates correct at every point.
- **Row 4a, injected charge**: **not certified from this envelope on either leg**. The committed request derives
  from the harness bench, which emits no Q_kick; the validated direct instrument exists only in the klt port
  (`sim/kltsim/benches.py`), where the schematic reads NOT MET at 39 of 45 points (DR-0003). The estimator
  `kick_1k_peak_mv x 100 fF` reads 7.94 to 13.38 fC/side extracted against 8.77 to 14.33 schematic, 6 to 9 % lower at
  every point. On the schematic the direct measurement is 2.2x the estimator at the binding point (DR-0003), so the
  extracted estimator is no evidence that the extracted netlist meets the 25 fC Target. Stating Row 4a needs the
  klt-port bench run through `klt pex`.
- **Row 4c, peak excursion** (a reporting requirement, unbounded): extracted 79.37 to 133.79 mV against schematic 87.66
  to 143.30 mV.
- **Row 5b, average power**: **not established**. The committed regeneration request has no `p_avg` (the 30 to 60 ns
  average). Static current 20.23 to 20.65 uA extracted, and |i_stat| x supply within 1 % of the schematic at every
  point: 21.85 to 27.26 uW, the static part alone, above the 20 uW Stretch at every point, where DR-0002 records 22.9
  to 29.5 uW total for the schematic.
- **Row 5a, coverage**: both deterministic benches at 45 in-grid points on both legs; the supply is verified by the
  regeneration bench's `vsup_v` at 45 of 45 on both legs. Neither request probes the temperature.

Both statements carry the envelope's disclosures: `body_bias` `biased` with 0 unbiased devices, and
`model_mismatch: count_only`, so device representation rides in every delta with the parasitics. All of it is one
extracted netlist, sha256 `b313a02d...b51d47`.

Tests: `tests/test_mc_grid.py` and `tests/test_row45_table.py`. Each holds its committed pair fresh, checks the quoted
bounds against `sim/klt-corner-verification/rows.json`, recomputes the per-point statistics with `grade.py`'s own
functions, exercises the rules on synthetic records, and requires every quoted schematic figure to be in DR-0002's text.

Still open under #61: the small-overdrive behaviour of the extracted netlist (`td_c`, `dc_first`, and with it any Row 2
grid mean), which is a layout or spec decision; Row 4a, which needs the klt-port kickback bench (the one with the direct
Q_kick instrument) run through `klt pex`; the 11 offset points on development clients; a maintainer's decision on
`monte_carlo.seed_scope: "point"` for the generated requests; and a `p_avg` measurement, which the committed
regeneration request does not carry. Item 7 stays `unmet` / `check_failed`.

## Update 2026-12-06 (later still): DR-0002 Row 4a stated on the extracted netlist by the direct Q_kick instrument (issue #61)

`reports/20261206-issue61-qkick.md` is the run's summary. Its two `klt pex` envelopes (the bounded probe and the
grid) are in the artifact store under `manifests/artifacts/comparator-pex-20261206-issue61-qkick.manifest.json`,
not in git, as the evidence policy of issue #318 requires. The klt sim port bench `kickback`
(`sim/kltsim/benches.py`), the one with the direct Q_kick instrument, ran through `klt pex --backend batch` with
the released client `klt 0.9.2` (the `manifests/klt-pin.json` build; runner klt 0.9.0, `match`); nothing ran
locally as evidence. Two generated inputs carry the port: `dut/tb_kickback_qkick.sp` and
`requests/kickback_qkick.{nominal,pvt}.json` (`make_testbenches.py`, `make_requests.py`, checked for freshness
like the others). The body is the port circuit's element lines verbatim behind the common prelude and wrapper,
with the supply source on `vdd_val`; the request is the bench's own models, analysis, measurement cards with
their units and Target limits, and timeout. The nominal probe ran first and reproduces the klt-port record at
tt / 27 C / 1.20 V value for value.

`reports/row4a-qkick.pvt.20261206.{md,json}`, made by `make_row4a_table.py` from the grid envelope (45 of 45
corners on both sides; 1215 rows, 1174 passed, 41 failed, 0 errored; envelope `status: fail`, which is klt's own
limit verdict on the extracted side). No bound changed.

- **Row 4a, injected charge, the worst side per point**: extracted 23.86 to 31.56 fC/side, Target <= 25 fC/side
  **NOT MET at 41 of 45 corners** (within at ss / -40 C, ss / 27 C, sf / -40 C and sf / 27 C, all at 1.08 V),
  Stretch <= 8 fC/side **NOT MET at 45 of 45**; worst at ff / 125 C / 1.32 V (30.94 / 31.56 fC), the schematic's
  binding point. Every point is valid: instrument consistent, supply and temperature probes agreeing with the
  corner, `dout_1k_end` correct. klt's own verdict on `qkick_fc` agrees with the bound at 45 of 45 on each leg.
- **The schematic leg is the instrument DR-0003 measured with**: 23.58 to 31.46 fC/side, NOT MET at 39 of 45,
  30.87 / 31.46 fC at the binding point, the six figures of DR-0003's text; against the klt-port record
  (`campaigns/20261009-d73a9ac/kickback.envelope.json`) 90 sides at 45 corners agree within 0.049 %.
- **Findings.** (1) The extracted netlist injects more than the schematic at 44 of 45 corners (-0.02 to
  +0.83 fC/side). (2) The estimator `kick_1k_peak_mv x 100 fF` moves the other way (7.93 to 13.38 fC/side
  extracted against 8.77 to 14.33), so the estimator reading of the Row 4a paragraph above does not describe the
  charge: the direct value is 2.27 to 3.07 times the estimator extracted, against 2.09 to 2.79 schematic. (3) At
  sf / -40 C / 1.20 V the schematic leg's floating-input branches start from a disturbed operating point (`cd0`
  0.0215 V, `bc0` -0.464 V, `dout_float_big_end` 3.6e-08, engine diagnostic `nonconvergence`); the 2026-10-09
  port record has the same diagnostic at that corner and the harness-bench envelope is healthy there. The point
  stays valid for Row 4a (branch A within 0.04 % of the record) and is invalid for the residue on that leg.
- Rows 4b and 4c from the same envelope's composite keys, as corroboration only: residue 3.35 to 16.54 uV
  extracted (within Target and Stretch at 45 of 45) and 2.03 to 15.63 uV schematic at 44 valid points; peak 79.34
  to 133.79 mV extracted, 87.66 to 143.28 mV schematic. The port body drives the strobe with a behavioural source
  where the harness bench uses a `pulse`, and a residue of a few uV moves with that. The statement of record
  stays `row45-grid.pvt.20261206.md`.
- Row 5a coverage: the bench's supply and temperature probes agree with the corner at 45 of 45 points on both
  legs, the first klt-pex request that carries a temperature probe.
- The grid's `--submit-only` was interrupted once by `batch_no_capacity` (the fleet over its vCPU budget, the
  600 s capacity wait exhausted) with five of six shards launched. The same command, re-run, replayed the
  recorded schematic leg and launched the sixth; no job was submitted twice.

Tests: `tests/test_row4a_table.py` (the committed table grades again to the committed statement; the bounds and
definitions against `rows.json`, `benches.py` and DR-0003's text; the record pinned to the stored bytes' sha256,
the committed inputs and the cited envelope's extraction; the rules on synthetic envelopes) and
`tests/test_freshness.py` (the two generated inputs follow the port's bench definition and circuit).
`make_row4a_table.py --check` needs the envelope, which `klt artifact get <manifest>#<name> -o <out>` fetches
hash-verified.

Still open under #61: the small-overdrive behaviour of the extracted netlist (`td_c`, `dc_first`, any Row 2 grid
mean), a layout or spec decision; Row 5b, which needs a `p_avg` measurement; the 11 offset points on development
clients; the `monte_carlo.seed_scope` decision; and DR-0003's relax-versus-redesign decision for Row 4, now with
extracted numbers. Item 7 stays `unmet` / `check_failed`.

## Update 2026-12-06 (latest): DR-0002 Row 5b stated on the extracted netlist by the full-cycle power instrument (issue #61)

`reports/20261206-issue61-pavg.md` is the run's summary. Its two `klt pex` envelopes (the bounded probe and the
grid) are in the artifact store under `manifests/artifacts/comparator-pex-20261206-issue61-pavg.manifest.json`,
not in git, as the evidence policy of issue #318 requires. The klt sim port bench `regeneration`
(`sim/kltsim/benches.py`), the one with the full-cycle average power instrument, ran through `klt pex --backend batch`
with the released client `klt 0.9.2` (the `manifests/klt-pin.json` build; runner klt 0.9.0, `match`); nothing ran
locally as evidence. Two generated inputs carry the port: `dut/tb_regeneration_pavg.sp` and
`requests/regeneration_pavg.{nominal,pvt}.json` (`make_testbenches.py`, `make_requests.py`, checked for freshness
like the others; the port has two supply sources, and both take `vdd_val`). The body is the port circuit's element
lines verbatim behind the common prelude and wrapper; the request is the bench's own models, analysis, measurement
cards with their units, Target limits and validity gates, and timeout. The nominal probe ran first and equals the
klt-port record at tt / 27 C / 1.20 V on all 21 measurements.

`reports/row5b-pavg.pvt.20261206.{md,json}`, made by `make_row5b_table.py` from the grid envelope (45 of 45
corners on both sides; 945 rows, 677 passed, 88 failed, 180 errored; envelope `status: error`, from the Row 3
quantities on the extracted side). No bound changed. This supersedes the "Row 5b ... not established" paragraph of
the Rows 4 and 5 update above, which had only the static part.

- **Row 5b, average power, one full 30 ns cycle on instance A's own supply**: extracted 29.56 to 42.47 µW, Stretch
  <= 20 µW **NOT MET at 45 of 45 corners**, least at ss / -40 C / 1.08 V and worst at ff / 125 C / 1.32 V; every
  point valid (instrument consistent, both supply probes and the temperature probe agreeing with the corner,
  instance A's two decision gates correct, no engine diagnostic). DR-0002 ratifies no Target-column power bound, so
  there is no Target verdict.
- **The schematic leg is the instrument the decision records measured with**: 27.90 to 38.78 µW, NOT MET at 45 of 45,
  the two figures and corners of DR-0003's Row 5; static current 20.22 and 20.83 µA at the two corners DR-0002 names;
  and against the klt-port record 90 values (`p_avg_uw`, `i_static_ua`) with the largest relative deviation 0.0000 %.
- **Findings.** (1) The extracted netlist draws more at 45 of 45 corners: +1.65 to +3.69 µW, a ratio of 1.058 to
  1.097 that rises with supply. (2) Almost all of it sits above the static current: the static part (current x supply)
  differs by -0.24 to +0.02 µW (positive at 36 of 45 corners), the cycle average above it by +1.64 to +3.93 µW. Per
  30 ns cycle the total added energy (paired `p_avg_uw` difference) is 49.6 to 110.6 fJ and the component above the
  static current is 49.1 to 117.8 fJ.
  (3) The Stretch is missed on both legs: the ideal reference branch alone draws 21.60 µW (20 µA x 1.08 V), and the
  whole schematic instance's minimum quiescent supply power is 21.84 µW.
- **Reading the diagnostics.** Every extracted unit carries klt's `ngspice_fatal` diagnostic, `Error in netlist line
  no. 564, new internal line no. 19:`. It is the wrapper ngspice prints around a failed `.control` command, with the
  cause dropped (klayout-tools#6401, closed after the pinned build): the echo of the three `.meas ... param` cards
  that depend on `td_c`. The tool classifies that wrapper by its text and treats any other diagnostic code as an
  engine diagnostic that invalidates the point; there is none in this run.
- Rows 3a to 3c from the same envelope, as corroboration only: `td_od50_ns` 1.338 to 2.994 ns extracted, over its
  Target at 43 of 45; `tau_ps` and `td_od01_ns` not established on the extracted leg. The statement of record stays
  `batch-extracted-grid.pvt.20261206.md`.
- Row 5a coverage: the bench's two supply probes and its temperature probe agree with the corner at 45 of 45
  points on both legs.

Tests: `tests/test_row5b_table.py` (the committed table grades again to the committed statement; the bounds and
definitions against `rows.json`, `benches.py` and the decision records' text; the record pinned to the stored bytes'
sha256, the committed inputs and the cited envelope's extraction; the rules on synthetic envelopes) and
`tests/test_freshness.py` (the two generated inputs follow the port's bench definition and circuit).
`make_row5b_table.py --check` needs the envelope, which `klt artifact get <manifest>#<name> -o <out>` fetches
hash-verified.

Still open under #61: the small-overdrive behaviour of the extracted netlist (`td_c`, `dc_first`, any Row 2 grid
mean), a layout or spec decision; the 11 offset points on development clients; the `monte_carlo.seed_scope`
decision; DR-0003's relax-versus-redesign decision for Row 4; and whether Row 5 gets a Target, now with extracted
figures. With this record every DR-0002 row has been measured on the extracted netlist; the rows without a verdict
(3b, 3c and the Row 2 grid mean) wait on the small-overdrive behaviour of the extracted latch. Item 7 stays
`unmet` / `check_failed`. Friction filed with this run:
[klayout-tools#9142](https://github.com/2AMLogic/klayout-tools/issues/9142), an errored `delta[]` row embeds its
leg's whole `fleet[]` block.

## Update 2026-12-06 (one client): the 11 offset points on development clients, re-measured with the released client (issue #61)

`reports/20261206-issue61-offsetmc.md` is the run's summary. Its envelopes (the bounded probe, the 11 points and
the refused first attempt of one of them) and the 12 submitted requests are in the artifact store under
`manifests/artifacts/comparator-pex-20261206-issue61-offsetmc.manifest.json`, not in git, as the evidence policy of
issue #318 requires. The 11 offset grid points that kept development-client records each ran as its own
single-point `klt pex --backend batch` run with the released client `klt 0.9.2` (the `manifests/klt-pin.json`
build; runner klt 0.9.0, `match`); no simulation ran locally. **60 of 60 samples at every point**, every envelope
`pass` (180 rows, 0 failed, 0 errored); 44 shard jobs of 30 units, 17 to 70 s each.

- **Each new record equals the record it supersedes value for value**: 360 values per point (3 spec rows x 60
  samples x 2 sides), largest absolute difference 0, 3960 values in all (`make_offset_record.py --compare`). The
  superseded records were made with eight development builds, `0.8.1.dev909` to `0.8.1.dev1275` (nine records),
  or state no client (two). With the six points of 2026-12-05, the same-seed check of the released client against
  development builds now stands on 17 points.
- **The grid statement reads one client at all 45 points**: `reports/mc-rollup.20261206-b.{md,json}` and
  `reports/mc-grid.20261206-b.{md,json}` (`Records by client: released 0.9.2: 45`; `Seed scope: per_corner: 45
  point(s)`). Row 1 is unchanged in every number: extracted 3 sigma 8.38 to 10.94 mV, Target met at 45 of 45,
  Stretch NOT MET at 45 of 45; schematic 7.52 to 11.12 mV, Stretch NOT MET at 43 of 45; the paired shift
  -1.30 to -0.45 mV (mean -0.91 mV), negative at 45 of 45. Row 2 is byte-identical. No bound changed. The
  `mc-rollup.20261206` and `mc-grid.20261206` pairs stay as history; the tests check the `-b` pair.
- **One capacity refusal, recorded as it happened.** At ss / -40 C / 1.08 V the extracted leg's first shard was
  refused with `batch_no_capacity` until the 600 s wait ran out (exit 4, 90 of 180 rows `lost_shard`). The same
  run resumed with `--resume`: the extracted leg re-attached and launched the missing shard; the finished
  schematic leg was re-run as two new jobs and equals the first attempt value for value. The record says so
  under `provenance.note`; the refused envelope is stored beside the others.
- **Why the new records carry the older stems.** `make_mc_rollup.py` keeps, per point, the record with the most
  compared samples and then the later file *name*, so a record named `...-fs-m40c-120v-n60.20261206.json` sorts
  before `...-fs-m40c-n60.20261103.json` and is never read. Each record here takes the stem of the record it
  supersedes with its own date, and `make_offset_record.py` refuses a name an older record beside it would keep
  out of the roll-up. A date-aware `offset_rank` would remove the trap for good; it is not changed here.

Still open under #61: the small-overdrive behaviour of the extracted netlist (`td_c`, `dc_first`, any Row 2 grid
mean), a layout or spec decision; the `monte_carlo.seed_scope` decision; DR-0003's relax-versus-redesign
decision for Row 4; and whether Row 5 gets a Target. Item 7 stays `unmet` / `check_failed`.

Tests: `tests/test_offset_record.py` (each committed record against its superseded record sample by sample,
against the stored-evidence manifest and the committed netlists, layout and klt pin, and the generator, the
comparison and the roll-up guard on synthetic envelopes); `tests/test_mc_rollup.py` and `tests/test_mc_grid.py`
check the `-b` pair. `make_offset_record.py --check <record> <envelope>` needs the envelope, which
`klt artifact get <manifest>#<name> -o <out>` fetches hash-verified.

## Update 2026-12-13: 45-corner extracted-device-only attribution study (issue #61, option a)

Diagnostic three-leg attribution across all 45 PVT corners (5 process x 3 supply x 3 temperature), **not compliance
evidence and not a statistic** (deterministic transients, no Monte Carlo, no seeds, no sigma). T1 item 7 stays
`unmet` / `check_failed` (citing `reports/pex.grid.pvt.20261206.json`), DR-0002 bounds are unchanged, and no
layout, sizing, manifest or signoff-report change is made.

- **Records (append-only)**:
  - The two raw `klt sim` envelopes are in the artifact store, not in git (they carry worker instance metadata; evidence
    policy of issue #318), under `manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json`; the
    run's summary is `reports/20261213-issue61-devonly.md`, in the same shape as the earlier #61 campaign
    ([above](#update-2026-12-06-one-client-the-11-offset-points-on-development-clients-re-measured-with-the-released-client-issue-61)).
    - `devonly-nominal-probe.20261213.json` (sha256 `e32231fdac6b...`): bounded 1-corner batch probe
      (`requests/regeneration.devonly.nominal.json`, tt / 27 C / 1.20 V, job `klt-sim-b23f74c27b69`, 28 s,
      `status: pass`). Reproduces both `reports/devonly-nominal-sim.20261011.json` (all 12 measurements identical)
      and the nominal corner of the 45-point grid below value for value.
    - `devonly-pvt-batch.20261213.json` (sha256 `a106639ab6dc...`): the committed 45-corner device-only request
      (`requests/regeneration.devonly.pvt.json`, regenerated byte-identical by `make_devonly.py --check`) run on the
      Spot batch fleet via `klt sim --backend batch --max-units-per-job 15 --max-concurrent-jobs 3 --wait-for-capacity 600`
      (3 shards: `klt-sim-4b7afeb49587`, `klt-sim-9abc4a63ad58`, `klt-sim-973f7e0e919f`, 52 to 57 s each, all `done`
      exit 0; `status: pass`, 45 of 45 corners retained, 45 passed / 0 failed / 0 errored). No local grid fallback.
  - `reports/devonly-attribution.pvt.20261213.{md,json}`: rendered 45-corner attribution table and summary, produced by
    `make_devonly_report.py --pvt` from the stored 45-corner envelope and the existing
    `reports/pex.grid.pvt.20261206.json` (schematic and full-PEX legs taken unmodified; not re-simulated). Its
    `inputs` block names each envelope by its stored name and sha256.
- **Client and runner versions**: An initial bounded probe with the pinned `klt 0.9.2` (`manifests/klt-pin.json`) was
  refused by the fleet runner (job `klt-sim-72c484eadcaa`, exit 87, `batch_runner_version_mismatch`: runner upgraded
  to `klt 0.10.0`, accepting `0.10.x` clients). Both committed device-only batch runs therefore used the released
  `klayout-tools==0.10.0` (`klt 0.10.0`, git `9152898a2cde...`) via `uvx`, matching runner `0.10.0`
  (`runner_compatibility: match`, `runner_request_features.status: supported`, `ngspice 47`, AMI `ami-01b98ef0fd8bb0910`,
  `pdk_stamp_comparison: match`, `engine_build_comparison: match`). The nominal probe reproduces the 2026-10-11
  single-corner run on all 12 measurements, so the client bump introduces no numerical divergence.
- **Extraction scope**: lumped model (as stated in `reports/devonly-attribution.20261011.md`): one series R per net
  terminal, one ground C per net, vertical-overlap coupling only; no lateral coupling, no distributed RC, quasi-static.
  The device-only leg (`dut/comparator.devonly.sp`) retains all 64 extracted fingers (`model`, `W`, `L`, `AS`, `AD`,
  `PS`, `PD` verbatim) and removes 252 terminal series R (collapsed onto parent nets), 16 ground C and 52 coupling C;
  the bias mirror `XMB` is outside the layout and identical on all three legs. Direct extraction comparison confirms
  that all SPICE elements of `layout/comparator/comparator.pex.spice` (`9bd443be...980a`, the source of
  `dut/comparator.devonly.sp`) are identical to the netlist extracted from the current GDS in
  `reports/pex.grid.pvt.20261206.json` (`b313a02d...b51d47`; the two differ by one header comment line).
- **Which term dominates the decision-time excess**:
  - `td_a` (50 mV overdrive; DR-0002 Row 3 reference <= 1.5 ns): schematic `0.596 .. 0.850 ns` (median `0.715 ns`),
    device-only `0.999 .. 2.319 ns` (median `1.536 ns`), full PEX `1.338 .. 2.994 ns` (median `2.040 ns`).
    Conditional increments: `schematic -> device-only` is `+0.379 .. +1.502 ns` (median `+0.821 ns`, **52.4 to 69.2 %**,
    median **62.1 %**, of `full PEX - schematic`), and `device-only -> full PEX` is `+0.338 .. +0.686 ns` (median
    `+0.504 ns`, 30.8 to 47.6 %). **`schematic -> device-only` is the larger conditional increment at all 45 of 45
    corners** (largest share at `-40 C`: 62.7 to 69.2 %; `27 C`: 58.4 to 65.2 %; smallest at `125 C`: 52.4 to 58.7 %).
    Even with zero routing RC, `td_a` already exceeds 1.5 ns at **24 of 45 corners** (schematic: 0, full PEX: 43; the
    other 19 full-PEX misses cross 1.5 ns only when routing RC is added on top of the extracted devices).
  - `td_b` (1 mV overdrive, ungraded): schematic `0.812 .. 1.277 ns`, device-only `1.366 .. 3.036 ns`, full PEX
    `1.820 .. 3.896 ns`. `schematic -> device-only` (`+0.496 .. +1.880 ns`, 52.2 to 67.2 %, median 61.3 %) is likewise
    the larger conditional increment at **all 45 of 45 corners** (routing RC: `+0.455 .. +0.946 ns`).
  - `td_c` (0.1 mV overdrive; DR-0002 Row 3 reference <= 2.0 ns) and `dc_first`: on device-only, `dc_first` stays LOW
    (`4.06e-09 .. 9.68e-06`) at **45 of 45 corners** (matching schematic) and `td_c` produces a valid rising-edge delay
    at **45 of 45 corners** (`1.558 .. 3.677 ns`, median `2.232 ns`; `schematic -> device-only`: `+0.556 .. +2.016 ns`;
    already above 2.0 ns at **30 of 45 corners** without routing RC). On full PEX, `dc_first` flips HIGH
    (`0.999972 .. 1`) at **45 of 45 corners** and `td_c` has **no value at 45 of 45 corners** (`device-only -> full PEX`
    has no value and is reported explicitly as such).
- **Input-referred shift attribution**:
  - The existing paired `-0.9 mV` shift (`-1.30` to `-0.45 mV`, mean `-0.91 mV`, negative at 45 of 45 corners) did
    **not** come from a deterministic bench; it came from the whole-latch offset **Monte Carlo** bench
    (`sim/comparator-offset-transient-mc`, `dut/tb_offset_mc.sp`, `requests/offset_mc.mc.json`, `N = 60` mismatch draws
    per corner, seed `20260916`, 3 mV staircase `-48 .. +48 mV`), reduced in `reports/mc-grid.20261206-b.{md,json}`
    (and corroborated by the transient-noise MC probit threshold `-0.70` to `-0.10 mV` extracted vs `-0.14` to `+0.20 mV`
    schematic in the same record).
  - **Quantitative shift on device-only: not attributed.** No existing deterministic bench in the repository can
    resolve a sub-millivolt static offset on whole-latch `comparator_dut`: `tb_offset_mc.sp` has a 3 mV staircase step
    (too coarse without mismatch dithering, and running a new 45-corner Monte Carlo is out of scope);
    `comparator-offset-mc` uses loop-broken `comparator_dut_analog` (no layout counterpart); `comparator-memory` is a
    schematic-only pre-history hysteresis bench. **Missing capability**: a deterministic fine-step static-offset /
    switching-threshold bench for whole-latch `comparator_dut` (`<= 0.05 mV` differential step or bisection/bracket
    around 0 mV, mismatch off, wired for schematic, device-only and full PEX).
    (Added 2026-12-30: that bench now exists and has been run, see
    [`reports/threshold.pvt.20261230.md`](reports/threshold.pvt.20261230.md) (issue #662, diagnostic). The text of
    this study is left as it was written.)
  - **What the regeneration bench measured at 45 corners (sampled polarity, not a threshold)**: `dc_first` (`-0.1 mV`
    input) and `db_first` (`-1.0 mV`) are each one output sample at 18 ns, 8 ns after the first clock edge at 10 ns
    (`requests/regeneration.devonly.pvt.json`). `dc_first` reads LOW at 45/45 on schematic and 45/45 on device-only and
    HIGH at 45/45 on full PEX; `db_first` reads LOW at 45/45 on full PEX. Of the 45 corners with a usable
    device-only and a usable full-PEX `dc_first`, 45 read LOW on device-only and HIGH on full PEX. These sampled
    readings are not an equilibrium switching threshold and set no strict inequality on a static offset; the
    device-only static shift stays unquantified under #61 (the existing `-0.91 mV` figure is the offset Monte Carlo's).
    As netlist context, not a measured offset,
    `dut/comparator.devonly.sp` is mirror-symmetric across all 64 fingers (up to MOSFET D/S swap with matching
    `AS/AD`/`PS/PD`), whereas `layout/comparator/comparator.pex.spice` adds asymmetric lumped ground capacitances
    (`C_nn - C_np = +0.437 fF`, `C_vinn - C_vinp = +0.197 fF`, `C_doutb - C_dout = +0.170 fF`, `C_ln - C_lp = +0.164 fF`).
- **What this study does and does not attribute**: It attributes the full-PEX decision-time excess across all 45 PVT
  corners into two **conditional differences** (`schematic -> device-only` and `device-only -> full PEX`) and shows
  that device representation/junction geometry is the larger increment at every corner, and that the sampled
  `dc_first` reading differs between device-only (LOW) and full PEX (HIGH) at 45 of 45 corners, where `td_c` is also
  missing. It does **not** yield an additive
  physical decomposition (the latch is nonlinear), does **not** separate finger count (24 -> 64) from drawn
  `AS/AD/PS/PD` junction geometry, does **not** cover routing effects outside the lumped model (no lateral coupling,
  no distributed RC, no fringe shielding), does **not** attribute the quantitative `-0.91 mV` paired MC shift on
  device-only, and makes **no** sigma or compliance claim.
- **Absolute paths in the committed device-only batch envelopes**: `klt env-provenance lint-envelope` reports two
  paths in each new `klt sim` envelope: `/usr/local/bin/ngspice` (worker image) and `/home/ubuntu/.local/bin/ngspice`
  (client host binary), recorded verbatim as klt wrote them (same convention as `pex.grid.pvt.20261206.json`).
- **Tests and freshness**: `tests/test_devonly_report.py` (synthetic three-leg, missing `td_c`, flipped `dc_first`,
  errored-corner retention, duplicate/negative rejections, `--check` and no-overwrite CLI checks, rendered-text tests
  for the historical all-error input and for a non-null full-PEX `td_c`, one read per input envelope with the file
  replaced on disk after the read (#672), other bytes at a manifest-listed path reported as a local file with no
  fetch command, plus the committed 45-corner record pinned to the manifest's sha256 and
  stored names and to the 2026-10-11 nominal values). The envelopes' bytes are in the store, so CI does not
  re-derive the record from them; fetch them hash-verified, then verify read-only:
  ```bash
  python3 sim/comparator-pex/make_devonly.py --check
  mkdir -p sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly
  klt artifact get "manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json#sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json" -o sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json
  mkdir -p sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly
  klt artifact get "manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json#sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json" -o sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json
  python3 sim/comparator-pex/make_devonly_report.py --pvt --check \
    sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json \
    sim/comparator-pex/reports/pex.grid.pvt.20261206.json \
    sim/comparator-pex/reports/devonly-attribution.pvt.20261213 \
    --probe sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json
  ```
- Follow-on rulings/issues remain separate and unchanged: option (b) (spec DR for Row 3 / small-overdrive) vs option (c)
  (layout/sizing redesign), `monte_carlo.seed_scope`, DR-0002 Row 4 on #476, and whether Row 5 gets a Target.

## Update 2026-12-29: finger count against junction size (issue #686)

**Diagnostic only**: no layout, sizing or spec change, and no compliance claim. Report:
`reports/split-fingers-junctions.20261229.{md,json}`; raw envelopes, decks and logs:
`reports/20261229-issue686-split.md` (artifact store).

- `make_split.py [--check]` writes `dut/comparator.fingers64_schjunc.sp` (64 drawn fingers, schematic junction
  totals) and `dut/comparator.fingers24_drawnjunc.sp` (24 schematic cards, drawn junction totals), with their
  testbenches and 45-corner requests. The scaling rule is in its docstring; `tests/test_split.py` asserts the
  per-transistor, per-net totals.
- **Model range caveat.** The pinned model is stated valid for W = 0.15 to 10 um. The schematic `MT` and `MSW`
  cards (40 um) and `M1`/`M2` (12 um) are outside it, so restoring them compares in-range fingers with a model
  extrapolation. The deltas below describe that simulated comparison, not an established physical penalty of
  splitting a valid device.
- In simulation the slowdown follows fingers (per-card width and count), not junction size. At `ss/-40C/1.32 V`,
  restoring `MT` alone recovers 1.463 of the 1.502 ns of `td_a`.
- `MT` against its mirror reference `XMB` (testbench, 10 um single card) is the likely mechanism: eight 5 um
  cards pass about a third of the current of one 40 um card. Splitting `XMB` into 5 um cards still leaves
  device-only `td_a` at 1.635 ns.
- The all-shared diffusion scenario (every end strip shared) gains about 0.05 ns. It is not a bound: the largest
  gain over subsets of groups was not determined.

# Extracted 45-corner PVT grid, one `klt pex` report for both benches, via the released client on batch, 2026-12-06 (issue #61, acceptance rows 2 and 4)

One `klt pex` run over the committed `requests/regeneration.pvt.json` and `requests/kickback.pvt.json` compared
**all 45 corners on both sides for both benches**: 1350 delta rows, 1305 passed, 0 failed, 45 errored. The envelope
is committed whole as `pex.grid.pvt.20261206.json` and is the file `manifests/sg13g2-comparator.json` now cites for
T1 item 7. It renders `unmet` / `check_failed`, deliberately and honestly: the 45 errored rows are
`regeneration.pvt.td_c`, which has no extracted value at any corner. **Nothing ran locally.** The measurements are
deterministic transients: no Monte Carlo, no seeds, no sigma.

The delta table of the envelope is `batch-extracted-grid.pvt.20261206.json` (`make_delta_table.py`, every row
with its availability and interpretation). Reproduce it from the repository root:

```bash
python3 sim/comparator-pex/make_delta_table.py sim/comparator-pex/reports/pex.grid.pvt.20261206.json <out_stem>
```

## Live verification of the selected client on these two benches (bounded probe, acceptance row 1)

Before the grid was submitted the two committed nominal requests (tt / 27 C / 1.20 V, one corner each) ran end to
end on the batch fleet from the released client. Record: `pex.batch-probe.nominal.20261206.json`.

- Client `klt 0.9.2` (git `046ba74652fc...`), the `manifests/klt-pin.json` build. Fleet runner
  `runner_klt_version: 0.9.0`, `runner_compatibility: match`, `runner_request_features.status: supported`
  (`corners.params`, `options.osdi_preload`, `options.stage_model_inputs`); engine ngspice 47 on the worker. Jobs
  `klt-sim-b6fed24745e0` (schematic, 14 s), `klt-sim-43588d6ce549` (extracted, 25 s, exit 4 for its one errored
  unit), `klt-sim-74191b83def6` (schematic, 14 s), `klt-sim-a1a71791257b` (extracted, 23 s), all c7i.4xlarge Spot.
- Envelope `status: error`, 29 rows passed, 0 failed, 1 errored. **Its 30 rows equal the committed single-corner
  report `layout/comparator/pex_report.json` value for value**, on both sides, including the errored `td_c` row and
  every `delta_pct`. That report was made by klt 0.7.0 with a local ngspice; the path (released client, batch
  runner, fleet engine) changes nothing in the measurement.

## Requests and run shape

Both committed requests were used **unmodified and in place**: no throwaway copy, no changed timeout. The envelope
therefore records each one as `scope: "repo"` with its sha256, and the grader can re-hash them against the tree.

| input | sha256 |
|---|---|
| `requests/regeneration.pvt.json` | `9577b5e9469489db191ce0ad395d6feb5466f5cbba11d93876b3c1c389a17120` |
| `requests/kickback.pvt.json` | `9953b917a6bd6065d1aeef8ddd84b144be40f3d9490e2dc4d2e91caf456fb587` |
| `dut/tb_regeneration.sp` | `732ab76c3df2ac89a1703d270206d34dda9b113027d6fc18845cac128d5591ba` |
| `dut/tb_kickback.sp` | `f6355950fc4c66219cd46d45b02fff7ed747b16f8e95f264f43bafccaae83727` |
| `dut/comparator.schematic.sp` (schematic DUT and `reference_netlist`) | `884cb586218637b0e84c391791fa8025d8dae957793bed01c17d9f8d0581f23f` |
| `layout/comparator/comparator.gds` (`provenance.input.content_hash`, the item-7 pin) | `583e99c6ee32474e0209d3aeaeb406393050e2bce9de4674bf091ee6a9e9d80d` |
| `pex.grid.pvt.20261206.json` (the envelope's own file hash) | `6520791acd992b07db694e230f52b1484e522f7108f7c4f053ccd91410ed75b5` |

Each request is 45 units per side (5 process x 3 supply x 3 temperature; `options.timeout_s` 600 as committed).
`--max-units-per-job 15` splits each of the four legs into 3 shard jobs of 15 consecutive corners each (the
request's corner order is process-major), so 12 jobs:

| leg | jobs (all m6i.4xlarge Spot, us-east-1d, AMI `ami-09c14f55df4958cbd`) | state, exit | elapsed |
|---|---|---|---|
| regeneration, schematic | `klt-sim-bcfe56830c65`, `klt-sim-837884b35697`, `klt-sim-53a918ef5a97` | done, 0 | 25, 25, 25 s |
| regeneration, extracted | `klt-sim-377d9540a566`, `klt-sim-5405651ceba7`, `klt-sim-07c2f7e8e4ba` | failed, 4 | 55, 57, 91 s |
| kickback, schematic | `klt-sim-023f9bce7fe6`, `klt-sim-6db1611b8d28`, `klt-sim-76085b306696` | done, 0 | 30, 24, 23 s |
| kickback, extracted | `klt-sim-a1dc90ed77f4`, `klt-sim-2ee7525c5377`, `klt-sim-ae8f5b285c18` | done, 0 | 73, 52, 56 s |

536 s of job time in total. The three `failed` jobs are the extracted regeneration shards: exit 4 is klt's verdict
code for a job with at least one errored unit (the fifteen `td_c` units of each), not a crash. Every job reports
`runner_klt_version: 0.9.0`, `runner_compatibility: match`, `runner_request_features.status: supported`, engine
build `match` and staged model inputs `match`. No `batch_no_capacity`, no lost shard, no unfinished leg,
`schematic_failed: 0`.

Command, from the repository root:

```bash
export PDK_ROOT="$HOME/share/pdk"             # parent of ihp-sg13g2/
uvx --from klayout-tools==0.9.2 klt pex layout/comparator/comparator.gds \
  sim/comparator-pex/requests/regeneration.pvt.json sim/comparator-pex/requests/kickback.pvt.json \
  --deck sg13g2 --top comparator --pdk ihp-sg13g2 --pdk-root "$PDK_ROOT" \
  --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss --backend batch \
  --max-units-per-job 15 --max-concurrent-jobs 4 --wait-for-capacity 600 \
  --outdir /tmp/pex-grid/out -o /tmp/pex-grid/out/comparator.pex.spice --format json \
  --envelope-out /tmp/pex-grid/envelope.submit.json --submit-only
# collect: the same command with --attach /tmp/pex-grid/out/pex-submit.json in place of --submit-only, and no
# --wait-for-capacity (klayout-tools#5683; the refusal is still in 0.9.2); --envelope-out /tmp/pex-grid/envelope.json
```

The submit ran 02:29:19Z to 02:34:46Z (about 27 s per shard launch) and the collect 02:35:53Z to 02:36:04Z. The
manifest and the four shard maps were copied before the collect; the manifest was byte-identical afterwards. klt
warns at this shard size that 15 units exceed the 5-unit serial upper bound for the fleet's 3600 s whole-job ceiling
(`options.timeout_s` x units, not a runtime estimate); the slowest job ran 91 s.

## Relation to the earlier records

The grid reproduces every measurement the earlier records hold, and adds the corners they lacked:

- `batch-extracted-grid.kickback.20261031.json` (development client `0.8.1.dev897`): 810 of 810 rows identical.
- `batch-extracted-grid.regeneration.20261031.json` (development client `0.8.1.dev887`): 507 of its 540 rows are
  identical, its 42 errored `td_c` rows among them. The other 33 are the rows at the three ss / 125 C corners that
  it recorded without an extracted value; they have one now, equal to the 2026-11-14 record.
- `batch-extracted-ss125.regeneration.20261114.json` (development client `0.9.2.dev1024`): 36 of 36 rows identical.
- The nominal corner equals `layout/comparator/pex_report.json`, 30 of 30 rows.

So this one envelope is a superset of the split evidence, made with the released client, and the earlier files are
kept unchanged as history.

## Result (envelope `status: error`; 45 corners; 1350 rows: 1305 passed, 0 failed, 45 errored)

`pass` on a row means both legs produced a value; the requests set no limits. Deltas are `delta_pct` with the
schematic as reference, over the 45 corners unless stated.

| row | corners with both values | median | min .. max |
|---|---|---|---|
| `regeneration.pvt.td_a` (50 mV overdrive) | 45 | +187.4 % | +115.6 .. +266.5 |
| `regeneration.pvt.td_b` (1 mV overdrive) | 45 | +178.4 % | +109.3 .. +264.1 |
| `regeneration.pvt.td_c` (0.1 mV overdrive) | 0 of 45 | n/a | all 45 errored, extracted side |
| `regeneration.pvt.i_stat` | 45 | -0.06 % | -0.08 .. +0.87 |
| `regeneration.pvt.q_dec` | 45 | -12.0 % | -24.8 .. -8.6 |
| `regeneration.pvt.vsup_v`, `da_end`, `db_end`, `dc_end` | 45 | 0.0 % | 0.0 .. 0.0 |
| `kickback.pvt.ad_pos` | 45 | -7.8 % | -9.5 .. -6.4 |
| `kickback.pvt.ad_neg` | 45 | -14.1 % | -18.5 .. -10.0 |
| `kickback.pvt.apmax` | 45 | -1.3 % | -1.4 .. -1.1 |
| `kickback.pvt.apmin` | 45 | -0.9 % | -1.2 .. -0.6 |
| `kickback.pvt.bc0`, `bc1` | 45 | +0.1 %, -21.6 % | -11.5 .. +1.1, -731.3 .. +0.1 |
| `kickback.pvt.ap0`, `bd0`, `bd1`, `cd0`, `cd1`, `bp0`, `bn0`, `bp1`, `bn1`, `da_end`, `db_end`, `dc_end` | 45 | within +-0.2 % | see the table |

`*_first` rows and `kickback.pvt.bc0` / `bc1` have schematic values that sit at or cross zero, so their percentage
deltas are near-zero-denominator artifacts and are not read as findings; the absolute values are in the table.

Decision states: `da_first` and `db_first` read low on both sides at 45 of 45 corners and every end state reads high
on both sides. **`dc_first` reads low on the schematic and high on the extracted netlist at 45 of 45 corners**
(`v(dcn)` at 18 ns: 6.6e-11 .. 1.0e-5 against 0.999972 .. 1).

## DR-0002 Row 3 on the extracted netlist (the table's `delay_compliance_extracted`)

The renderer grades `td_a` and `td_c` by their absolute extracted values against the ratified bounds at each PVT
grid point (issue #181, #240). No bound is changed.

| sub-row | bound | schematic side | extracted side | statement |
|---|---|---|---|---|
| `td_a`, 50 mV overdrive | Target <= 1.5 ns | 0.596 .. 0.850 ns, within at 45 of 45 | 1.338 .. 2.994 ns | **NOT MET**: exceeds at 43 corners, within at 2 |
| `td_c`, 0.1 mV overdrive | <= 2.0 ns | 0.910 .. 1.662 ns, within at 45 of 45 | no value | **not established**: 45 missing |

- For `td_a` the required decision states (`da_first` low, `da_end` high) are correct at all 45 graded points, so
  each delay is a valid decision time. The two corners within the Target are ff / 125 C at 1.08 V (1.338 ns) and
  1.20 V (1.418 ns). The largest is ss / -40 C / 1.32 V (2.994 ns).
- Extracted `td_a` by temperature: 1.84 .. 2.99 ns at -40 C, 1.60 .. 2.58 ns at 27 C, 1.34 .. 2.11 ns at 125 C. By
  process: tt 1.61 .. 2.49, ff 1.34 .. 2.09, ss 1.96 .. 2.99, fs 1.56 .. 2.36, sf 1.68 .. 2.65 ns.
- `td_c` is not established rather than failed: the measurement has no extracted value, and its required state
  `dc_first` is wrong at all 45 points, so there is no delay to compare. Its cause is not re-isolated here. It is
  consistent with the two Monte Carlo grids of 2026-12-05 and 2026-12-06, which put the extracted static threshold
  below -0.1 mV at every resolved point (noise threshold -0.70 .. -0.10 mV; offset mean -0.15 .. -0.95 mV): an
  input of -0.1 mV then still resolves high before the input flips.
- Part of the `td_a` excess is device representation, not routing. `model_mismatch.kind: count_only` (schematic 12
  nmos / 12 pmos, extracted 38 / 26: finger decomposition with drawn junction geometry), and
  `devonly-attribution.20261011.md` measured 0.710 -> 1.536 -> 2.040 ns for schematic, extracted-devices-only and
  full extraction at the nominal point. That is a three-leg study at one corner, not a grid decomposition.

The kickback rows carry no DR-0002 verdict: the renderer has no mapping from `ad_*`, `ap*`, `b*` to the Row 4
bounds, and the derived quantities (kickback mV, Q_kick) are not recomputed here.

## What this changes for item 7, and what it does not

- **Citation.** `manifests/sg13g2-comparator.json` item 7 now cites `pex.grid.pvt.20261206.json` with
  `content_hash` `sha256:583e99c6...`, which equals the envelope's `provenance.input.content_hash` and the sha256
  of `layout/comparator/comparator.gds`. Before, it cited the single-corner `layout/comparator/pex_report.json`,
  which stays committed and unchanged.
- **Verdict.** `klt signoff` (pinned 0.9.2) reads the envelope as kind `pex`, `status: error`, 45 corners, 1305
  passed / 0 failed / 45 errored, `coverage_state: partial` with 45 `unavailable_comparison` entries, and renders
  item 7 **`unmet` / `check_failed`**, as before. `manifests/t1-signoff-report.json` is byte-identical to a fresh
  render, so the frozen report did not change: a failed item prints no citation. The grader now also agrees that the
  evidence is at the pinned build (`build_drift: current`); the single-corner report was a different build.
- **Finding.** The post-layout decision time at 50 mV overdrive misses its Target at 43 of 45 corners and has no
  value at 0.1 mV overdrive. That is a result about the layout as drawn, recorded as it is.

## Extraction model and body-bias disclosure (quoted from the envelope; `...` marks an omission)

- `body_bias.status: "biased"`, `unbiased_device_count: 0`, `unbiased_nets: []`, `unbiased_pmos_body_nets: []`.
- Extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47` from
  `layout/comparator/comparator.gds` with `--deck sg13g2 --top comparator --pdk ihp-sg13g2 --pins
  clk,dout,doutb,vbias,vdd,vinn,vinp,vss`; 64 devices, 18 nets; the hash the batch records since
  2026-10-30 carry. The committed `layout/comparator/comparator.pex.spice` (`9bd443be...980a`) is the netlist of the
  earlier GDS and is not read by `klt pex`.
- `extraction.model.resistance`: "single lumped series resistance per net, distributed as a star across that net's
  device terminals (issue #592) -- not a per-segment, distributed RC ladder, *unless* `--distributed-rc` names this
  net via `--critical-net` ...".
- `extraction.model.capacitance`: "net-to-ground for every net's own (non-coupled) area/perimeter, plus net-to-net for
  the vertical-overlap coupling `coupling` describes below -- a coupled net pair gets a direct capacitor between their
  two hub nodes, not just capacitors to the deck's ground/substrate net".
- `extraction.model.coupling`: "vertical overlap (crossover) unconditionally ... plus lateral (same-layer, sidewall)
  coupling, but only for a net pair naming one of the caller's declared `--critical-net` nets (issue #976) ... Any
  same-layer pair with neither side named `--critical-net`, and fringe shielding in general, are still not modelled".
  No `--critical-net` was declared. `extraction.parasitic_integrity`: 16 nets checked, 0 with findings.
- `extraction.model.frequency`: "quasi-static -- one frequency-independent R and C per net; no skin effect, no
  distributed transmission-line behavior".
- `extraction.pdk.version: "fetched:0.3.0"`; deck `sg13g2` `sha256:cf6dfead...3d8e9` (`released: true`). Each
  job's worker environment notes "pdk stamp unreadable" on the one diagnostic line and reports the staged model
  inputs as a `match` by sha256.

## Absolute paths in the committed envelopes

`klt env-provenance lint-envelope` reports absolute paths in both new files: `/usr/local/bin/ngspice` and `/opt/pdk`
(the fleet image's engine and PDK root, in each job's `worker_environment`) and the client host's engine path
(`$HOME/.local/bin/ngspice`, written out with the worker's login in the file; one `client_ngspice_binary` per leg).
In the grid envelope the two image paths recur in every one of the 45 errored rows, because each row carries its
leg's `fleet` block. They are recorded as klt wrote them; nothing was edited out of an evidence file. The same three paths are in
committed batch envelopes since 2026-11-08 (`sim/comparator-kickback-cm-band/campaigns/20261108-405-probe/`).
With `--allow-prefix /usr/local/bin/ngspice --allow-prefix /opt/pdk` the lint leaves the four
`client_ngspice_binary` findings, which name no person beyond the worker's generic login.

## Not established / still open

- Any DR-0002 verdict for kickback or power on the extracted netlist, and the Row 1 and Row 2 statistics as grid
  results: the offset and transient-noise Monte Carlo grids of 2026-12-05 and 2026-12-06 stand as per-point records
  made from envelopes that are not committed.
- Why the extracted latch resolves high at -0.1 mV at every corner, and what in the layout or its device
  representation causes the `td_a` excess. A layout or spec decision, not something this record settles.
- Item 7 stays `unmet`. It can read `met` only through a passing `klt pex` report, which needs a `td_c` value on the
  extracted side; the request is not edited to remove the row.
- Friction for `2AMLogic/klayout-tools` (generic), filed as
  [klayout-tools#9107](https://github.com/2AMLogic/klayout-tools/issues/9107): an unsharded `klt pex --submit-only`
  that carries `--wait-for-capacity` cannot be collected in klt 0.9.2. The flag-less `--attach` is refused with
  `resume_fingerprint_mismatch`, because the submit receipt hashes the request with an emptied `batch` block kept
  (the asynchronous receipt is not covered by the #5194 fix), and the flag that would make the hashes agree is
  itself refused with `--attach` (#5683, closed as completed in a later build than 0.9.2). A sharded submit
  (`--max-units-per-job`) keeps `batch.max_units_per_job` in the block and collects; that is why the first,
  unsharded probe of this run (jobs `klt-sim-863e6541e72f`, `klt-sim-d5a6449337d1`, `klt-sim-14d3c2743255`,
  `klt-sim-1b22fe5aa96f`) was left uncollected and repeated sharded. The receipt was not edited to get past the
  check.

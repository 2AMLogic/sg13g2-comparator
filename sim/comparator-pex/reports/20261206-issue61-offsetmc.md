# The 11 offset Monte Carlo points on development clients, re-measured with the released client on batch, 2026-12-06 (issue #61)

The 45-point offset Monte Carlo grid had 34 points measured with the released client `klt 0.9.2` and 11 that kept records made with development clients. Those **11 points were re-measured** on the batch fleet with the released client, each as its own single-point `klt pex` run: **60 of 60 samples compared at every point**, every envelope `status: pass` (180 rows, 0 failed, 0 errored). **Each new record equals the record it supersedes value for value**: 360 values per point (3 spec rows x 60 samples x 2 sides), largest absolute difference 0, 3960 values in all. With them the grid statement reads **one client at all 45 points** (`reports/mc-grid.20261206-b.{md,json}`, from `reports/mc-rollup.20261206-b.{md,json}`). No simulation ran locally: only the extraction step of `klt pex`, on the dispatch worker as in every `klt pex` run. The Row 1 statement of record is unchanged in every number; its basis is now one client. No bound changed and item 7 is unchanged (`unmet` / `check_failed`).

## Live verification of the client on this bench (bounded probe, acceptance row 1)

Before the points, the committed 3-sample probe request `requests/offset_mc.mc.probe.json` ran end to end on the batch fleet from the released client: jobs `klt-sim-4f41496e7d7c` (schematic, m6i.4xlarge Spot, us-east-1f, 11 s) and `klt-sim-800bfae68389` (extracted, 15 s), both `done` exit 0. Envelope `status: pass`, 9 passed, 0 failed, 0 errored. Its 9 rows equal the 2026-12-05 released-client probe record (`reports/batch-mc-probe.offset_mc.20261205.json`) and the 2026-10-31 development-client probe record (`reports/batch-mc-probe.offset_mc.20261031.json`) on all 18 values, largest absolute difference 0.

- Client `0.9.2` (git `046ba74652fc096bd97071fc3237f7159dd40183`), installed from PyPI as `klayout-tools==0.9.2`: the build `manifests/klt-pin.json` pins. This host's default `klt` is `0.10.1.dev673`, so the pinned build was used through `uvx`.
- Fleet runner `runner_klt_version: 0.9.0`, `runner_compatibility: match`; `runner_request_features.status: supported` for corners.params, options.osdi_preload, options.stage_model_inputs (SG13G2 OSDI preload accepted); engine ngspice 47 on the worker; AMI `ami-09c14f55df4958cbd`. Every job of the grid below reports the same runner, AMI, compatibility and feature status.
- Extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47` from `layout/comparator/comparator.gds` (file sha256 583e99c6ee32474e0209d3aeaeb406393050e2bce9de4674bf091ee6a9e9d80d), the hash every record of this grid carries.

## Requests and run shape

The committed `requests/offset_mc.mc.json` was **not edited**. Each run used a throwaway copy outside the repository tree with the three axes restricted to one point and the `netlist` path made absolute; `monte_carlo` (N = 60, seed 20260916, `vary: mismatch`), `options.timeout_s` 900, the three measurement cards and the OSDI preload are the committed request's, verbatim. One point per request, so each point sits at corner index 0. Its superseded record was a single-point run as well, so the two hold the same position in a request's corner list: that is what makes the comparison below a same-seed one (see "Seed scope").

| point | record | submitted request sha256 (first 12) | schematic jobs, s | extracted jobs, s | envelope sha256 (first 12) |
|---|---|---|---|---|---|
| ff/27C/1.32V | `batch-mc-offset-ff-27c-132v-n60.20261206.json` | `832c49a55147` | `klt-sim-f6fc63d636a0` 55, `klt-sim-d39962eb6431` 19 | `klt-sim-e42b15628fb4` 62, `klt-sim-d50bfdeacfb6` 35 | `ebd4e3b0df28` |
| fs/-40C/1.20V | `batch-mc-offset-fs-m40c-n60.20261206.json` | `c5f47bd0d611` | `klt-sim-f756cce683c7` 18, `klt-sim-b30e7f4af065` 17 | `klt-sim-2dd631fa8b5c` 36, `klt-sim-270999b87dbd` 35 | `d8dba056c1c1` |
| fs/125C/1.20V | `batch-mc-offset-fs-125c-n60.20261206.json` | `091222406e01` | `klt-sim-c4caca14ba61` 19, `klt-sim-1f85d1651de4` 18 | `klt-sim-e732677197b4` 36, `klt-sim-749f358e2ff2` 34 | `9c909c0f1d73` |
| sf/27C/1.20V | `batch-mc-offset-sf-27c-n60.20261206.json` | `44fa41d77eea` | `klt-sim-a64ab93dd537` 32, `klt-sim-586f30790e62` 57 | `klt-sim-fa3b978beddf` 37, `klt-sim-e28bf6c56850` 36 | `3c89558d6bda` |
| ss/-40C/1.08V | `batch-mc-offset-ss-m40c-108v-n60.20261206.json` | `4cecd6f6428e` | `klt-sim-8cc0e39542f6` 18, `klt-sim-3fdaf8a24965` 54 | `klt-sim-fde12dfcbe73` 36, `klt-sim-76a1364ad729` 35 | `83f29dfe6e39` |
| ss/125C/1.08V | `batch-mc-offset-ss125-n60.20261206.json` | `f2e3e2e54039` | `klt-sim-8f618ae4c27c` 65, `klt-sim-d81bd76b1099` 55 | `klt-sim-25cf73d6c3a1` 35, `klt-sim-b5c4a9d677d4` 36 | `438c851aaacf` |
| ss/27C/1.08V | `batch-mc-offset-ss-27c-108v-n60.20261206.json` | `677a749438b9` | `klt-sim-9fbc5da838ec` 29, `klt-sim-712eb421e9f6` 44 | `klt-sim-d2f015115a27` 40, `klt-sim-7abfcb664fe6` 55 | `1b9dbe70c4db` |
| tt/-40C/1.20V | `batch-mc-offset-tt-m40c-n60.20261206.json` | `2668f6ee22a1` | `klt-sim-168f2e271a85` 18, `klt-sim-37b7d0e9fec1` 18 | `klt-sim-94f999777987` 36, `klt-sim-65d04f49be68` 48 | `d805273438c5` |
| tt/125C/1.20V | `batch-mc-offset-tt-125c-n60.20261206.json` | `ccd47f191617` | `klt-sim-25481961ada3` 26, `klt-sim-609faae005ee` 19 | `klt-sim-9de7e825e171` 70, `klt-sim-717b3502f4d8` 35 | `b733e0174eb5` |
| tt/27C/1.20V | `batch-mc-offset-nominal-n60.20261206.json` | `4d63d7e9565b` | `klt-sim-91576d582c16` 19, `klt-sim-b17daef5b517` 20 | `klt-sim-50aadda5bd92` 36, `klt-sim-819c53631e30` 35 | `8f3e316052d3` |
| tt/27C/1.32V | `batch-mc-offset-tt-132v-n60.20261206.json` | `d3672635e02d` | `klt-sim-feb0e539457b` 19, `klt-sim-5d92fa3eb807` 19 | `klt-sim-de272122a744` 55, `klt-sim-3808c589d0f1` 35 | `a549a73e3a92` |

44 shard jobs in the 11 collected envelopes, 1556 s of job time, each 30 units (`--max-units-per-job 30`, the 2026-12-05 shape), 17 to 70 s; all m6i.4xlarge Spot in us-east-1f. Every envelope `status: pass`; no corner carries a diagnostic. The run spanned 17:55:34Z to 18:30:40Z. The probe is `pex.offset-mc.probe.20261206.json`, sha256 `6b72e8d56901`.

Command for one point (the others differ only in the request file and the output directory), from the repository root:

```bash
export PDK_ROOT="$HOME/share/pdk"             # parent of ihp-sg13g2/
uvx --from klayout-tools==0.9.2 klt pex layout/comparator/comparator.gds /tmp/pex-offsetmc-20261206/requests/offset_mc.mc.<point>.json \
  --deck sg13g2 --top comparator --pdk ihp-sg13g2 --pdk-root "$PDK_ROOT" \
  --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss --backend batch \
  --max-units-per-job 30 --max-concurrent-jobs 2 --wait-for-capacity 600 \
  --outdir /tmp/pex-offsetmc-20261206/<point>/out -o /tmp/pex-offsetmc-20261206/<point>/out/comparator.pex.spice --format json \
  --envelope-out /tmp/pex-offsetmc-20261206/<point>/envelope.json
# per-point record (new file only; refuses a name the roll-up would pass over):
python3 sim/comparator-pex/make_offset_record.py /tmp/pex-offsetmc-20261206/<point>/envelope.json \
  --proc <tt|ff|ss|fs|sf> --temp <C> --vdd <V> --request <the request above> \
  --out sim/comparator-pex/reports/batch-mc-offset-<stem>-n60.20261206.json
python3 sim/comparator-pex/make_mc_rollup.py sim/comparator-pex/reports/mc-rollup.20261206-b
python3 sim/comparator-pex/make_mc_grid.py sim/comparator-pex/reports/mc-rollup.20261206-b.json sim/comparator-pex/reports/mc-grid.20261206-b
```
With the envelope fetched from the store, `make_offset_record.py --check <record> <envelope>` regenerates the record in memory and compares (`fresh` on all 11 when this was written).

## Same-seed comparison, point by point

`make_offset_record.py --compare <new record> <superseded record>`, over the samples both records hold:

| point | superseded record | client it was made with | values compared | largest absolute difference |
|---|---|---|---|---|
| ff/27C/1.32V | `batch-mc-offset-ff-27c-132v-n60.20261101.json` | development `0.8.1.dev1016` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| fs/-40C/1.20V | `batch-mc-offset-fs-m40c-n60.20261103.json` | development `0.8.1.dev1275` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| fs/125C/1.20V | `batch-mc-offset-fs-125c-n60.20261102.json` | development `0.8.1.dev1045` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| sf/27C/1.20V | `batch-mc-offset-sf-27c-n60.20261031-b.json` | no client field (parsed from the text report) | 360 (60 samples x 3 rows x 2 sides) | 0 |
| ss/-40C/1.08V | `batch-mc-offset-ss-m40c-108v-n60.20261101.json` | development `0.8.1.dev1012` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| ss/125C/1.08V | `batch-mc-offset-ss125-n60.20261031.json` | development `0.8.1.dev914` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| ss/27C/1.08V | `batch-mc-offset-ss-27c-108v-n60.20261101.json` | development `0.8.1.dev1012` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| tt/-40C/1.20V | `batch-mc-offset-tt-m40c-n60.20261101.json` | development `0.8.1.dev998` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| tt/125C/1.20V | `batch-mc-offset-tt-125c-n60.20261101.json` | development `0.8.1.dev981` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| tt/27C/1.20V | `batch-mc-offset-nominal-n60.20261031.json` | development `0.8.1.dev909` | 360 (60 samples x 3 rows x 2 sides) | 0 |
| tt/27C/1.32V | `batch-mc-offset-tt-132v-n60.20261031.json` | no client field (parsed from the text report) | 360 (60 samples x 3 rows x 2 sides) | 0 |

So the released client reproduces 8 distinct development builds (0.8.1.dev909 to 0.8.1.dev1275) and the two records with no client field, on 60 dies per point. It extends the 2026-12-05 same-seed check (six points, against 3-unit shards) to the rest of the grid: **each of the 11 points is the same 60-die draw as its superseded record, measured with the released client**.

**Seed scope.** The request does not declare `monte_carlo.seed_scope`, so klt's default `per_corner` applies: a sample's mismatch draw is keyed on the seed, the point's corner index in the submitted request and the sample index. That is why these 11 were submitted one per request, and why each new record states `corner_index_in_request: 0`. Whether the generated requests should declare `seed_scope: "point"` is still a maintainer's decision; nothing here makes it.

## Result: the grid statement on one client

`reports/mc-rollup.20261206-b.{md,json}` regenerates the per-point roll-up from the committed records: 45 of 45 offset points with data, every one reading a released-client record (34 dated 20261205, 11 dated 20261206); the 11 superseded files join the list of superseded records (22 offset files now), kept unchanged. The noise section is identical to `mc-rollup.20261206`. Two `envelope` cells change from `None` to `pass` (sf / 27 C / 1.20 V and tt / 27 C / 1.32 V: their old records carried no status). No sigma, mean or ratio moves.

`reports/mc-grid.20261206-b.{md,json}` restates DR-0002 Rows 1 and 2 from that roll-up (`make_mc_grid.py --check`: `fresh`). Row 2 is byte-identical to `mc-grid.20261206`. Row 1, per point at N = 60, no bound changed:

- **Extracted**: 3 sigma 8.38 mV (ff/125C/1.32V) to 10.94 mV (tt/125C/1.08V). Target <= 15 mV: met at every PVT grid point (worst 10.940 mV at tt/125C/1.08V, within 15 mV). Stretch <= 8 mV: NOT MET at 45 of 45 valid points (worst 10.940 mV at tt/125C/1.08V; limit 8 mV).
- **Schematic**: 3 sigma 7.52 mV (ss/-40C/1.32V) to 11.12 mV (fs/125C/1.08V). Target: met at every PVT grid point (worst 11.120 mV at fs/125C/1.08V, within 15 mV). Stretch: NOT MET at 43 of 45 valid points (worst 11.120 mV at fs/125C/1.08V; limit 8 mV).
- **Paired shift**, extracted minus schematic over the same samples: -1.30 to -0.45 mV (mean -0.91 mV), negative at 45 of 45 points, beyond two standard errors at 3. The systematic input-referred shift the 2026-12-06 statement recorded stands on one client.
- What changes in the text: "Records by client" reads `released 0.9.2: 45` (it read 34 released, 8 on development builds 0.8.1.dev914 to dev1275 and 3 not recorded, one of which names dev909 under `klt`), and "Seed scope" reads `per_corner: 45 point(s)` (it read 34 and 11 not recorded).

The earlier pairs stay as history: `mc-rollup.20261206` no longer regenerates from this directory, because the directory gained records; `mc-grid.20261206` still regenerates from `mc-rollup.20261206.json`, which names the files it read. `tests/test_mc_rollup.py` and `tests/test_mc_grid.py` check the `-b` pair.

## What went wrong in the run

- **One capacity refusal, recorded as it happened.** At ss / -40 C / 1.08 V the extracted leg's first shard (`klt-sim-fde12dfcbe73`) was refused at every launch with `batch_no_capacity`: "272 vCPU already running + 1 instance(s) of up to 32 vCPU exceeds BATCH_MAX_VCPU=224". The `--wait-for-capacity 600` budget ran out after 6 launch attempts and the run exited 4 at 18:15:15Z with 90 of 180 rows errored (`lost_shard`). Its envelope is stored beside the others as `pex.offset-mc.ss-m40c-108v.first-attempt.20261206.json` (sha256 `5d4d0bb8e8ce`). Three jobs of that attempt had finished (`klt-sim-27125e1c3a6d` 21 s, `klt-sim-0016ec6ae4ba` 21 s, `klt-sim-76a1364ad729` 35 s, 77 s); their results are not used.
- **The same run, resumed.** `--resume` with the same output directory (18:21:26Z to 18:26:18Z, exit 0): the extracted leg re-attached to its two shard jobs and launched the one that had never been launched (`klt-sim-fde12dfcbe73`, the same job id, 36 s); the schematic leg, complete in the first attempt, keeps no shard map to re-attach and was re-run as two new jobs (`klt-sim-8cc0e39542f6`, `klt-sim-3fdaf8a24965`). **The re-run schematic leg equals the first attempt's two jobs value for value**: 180 values, largest absolute difference 0; the re-attached extracted shard's 90 values are the same in both envelopes. That is a second same-seed check, of a leg against its own re-run. The record says so under `provenance.note`, and its `fleet` blocks carry `resumed`.
- 46 job ids in all for the grid: 44 in the collected envelopes and the two discarded schematic jobs of the refused attempt; one job id was submitted twice and launched once. Nothing else was lost, no other `batch_no_capacity`, no `lost_shard`, no unfinished leg.
- Three runs were in flight at first (up to 6 jobs); after the refusal the rest ran two at a time.

## A naming rule the roll-up had left implicit, now enforced

`make_mc_rollup.py` keeps, per point, the record with the most compared samples and then the later **file name**. A new record named `batch-mc-offset-fs-m40c-120v-n60.20261206.json` sorts *before* the older `batch-mc-offset-fs-m40c-n60.20261103.json` (`1` before `n`) and was silently passed over, together with five others of this run on a first attempt. Each record here therefore takes the **stem of the record it supersedes with its own date**, and `make_offset_record.py` refuses to write a record that an older record beside it would keep out of the roll-up (`tests/test_offset_record.py`). A date-aware order in `offset_rank` would remove the trap for every future record; that change is not made here.

## Extraction model and body-bias disclosure (the same in every envelope)

- `body_bias.status: "biased"`, `unbiased_device_count: 0`, `unbiased_nets: []`, `unbiased_pmos_body_nets: []`.
- Extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47` with `--deck sg13g2 --top comparator --pdk ihp-sg13g2 --pins clk,dout,doutb,vbias,vdd,vinn,vinp,vss`; 64 devices, 18 nets.
- `extraction.model.resistance`: "single lumped series resistance per net, distributed as a star across that net's device terminals (issue #592) -- not a per-segment, distributed RC ladder, *unless* `--distributed-rc` names this net via `--critical-net` (issue #977, Epic #709 Phase 2b): then the net's terminals are ordered along their approximate physical spread and its total R/C is broken into a chain of per-segment resistors (segment length proportional to inter-terminal distance) with a ground capacitor at each terminal node (proportional to its adjacent segment length/2), instead of one star hub -- still an approximation (terminal position is a device-placement proxy, not true per-segment routing geometry), but a strictly finer-grained one than the single-hub star".
- `extraction.model.capacitance`: "net-to-ground for every net's own (non-coupled) area/perimeter, plus net-to-net for the vertical-overlap coupling `coupling` describes below -- a coupled net pair gets a direct capacitor between their two hub nodes, not just capacitors to the deck's ground/substrate net".
- `extraction.model.coupling`: "vertical overlap (crossover) unconditionally -- where one net's conductor on an adjacent metal level sits directly over another *distinct* net's conductor, that overlap area is charged between the two nets instead of to ground (issue #760) -- plus lateral (same-layer, sidewall) coupling, but only for a net pair naming one of the caller's declared `--critical-net` nets (issue #976): facing-edge length within that layer's own minimum-spacing lookback is charged between the two nets, *additively* (not deducted from either net's substrate fringe term, unlike the vertical case -- a known simplification). Any same-layer pair with neither side named `--critical-net`, and fringe shielding in general, are still not modelled" No `--critical-net` was declared.
- `extraction.model.frequency`: "quasi-static -- one frequency-independent R and C per net; no skin effect, no distributed transmission-line behavior".
- `model_mismatch.kind: count_only` (schematic 12 nmos / 12 pmos, extracted 38 / 26: finger decomposition), so device representation is folded into every delta alongside the parasitics.
- The client reports KLayout 0.30.14; `manifests/klt-pin.json` records 0.30.12. Unchanged from 2026-12-05, not resolved here.

Tests: `tests/test_offset_record.py` (each committed record against its superseded record sample by sample, against the stored-evidence manifest and the committed netlists, layout and klt pin, and the generator, the comparison and the roll-up guard on synthetic envelopes); `tests/test_mc_rollup.py` and `tests/test_mc_grid.py` check the `-b` pair. `make_offset_record.py --check <record> <envelope>` needs the envelope, which `klt artifact get <manifest>#<name> -o <out>` fetches hash-verified.

## Not established / still open

- No DR-0002 verdict changes: Row 1 is the same statement on a cleaner basis (Target met at 45 of 45 on both legs, Stretch not met), and each sigma is still a single-point Monte Carlo sigma with about 9 % relative uncertainty.
- Item 7 stays `unmet` / `check_failed`; the cited envelope of #621 and the signoff report are not touched.
- Still open under #61: the small-overdrive behaviour of the extracted netlist (`td_c`, `dc_first`, any Row 2 grid mean), a layout or spec decision; the `monte_carlo.seed_scope` decision for the generated requests; DR-0003's relax-versus-redesign decision for Row 4; and whether Row 5 gets a Target. "The 11 offset points on development clients" is closed by this record.

## Stored evidence

The bytes of this run are in the fleet artifact store, not in git (issue #318). Manifest: `manifests/artifacts/comparator-pex-20261206-issue61-offsetmc.manifest.json` (25 objects, 2553386 B). Paths above are the manifest `name`s. Fetch one, hash-verified, with:

```
klt artifact get manifests/artifacts/comparator-pex-20261206-issue61-offsetmc.manifest.json#<name> -o <out>
python3 scripts/check_artifact_manifests.py verify manifests/artifacts/comparator-pex-20261206-issue61-offsetmc.manifest.json
```

| name | size (B) | sha256 |
|---|---:|---|
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.ff-27c-132v.20261206.json` | 148527 | `ebd4e3b0df28bb2f3e698f90d3957fef617f5ec3596bc8ee315ab36efd9974a1` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.fs-125c-120v.20261206.json` | 148577 | `9c909c0f1d732aa6639f65d97572b07fc47036d80013a9e10b7fa443cfbcb400` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.fs-m40c-120v.20261206.json` | 148577 | `d8dba056c1c15d94793f6b80bf2ce1edfc1a9b281c6dd05e3998f575de02e6da` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.probe.20261206.json` | 48341 | `6b72e8d569013073516e6f0177f95526f17924178ef738d57067ecff4b624969` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.sf-27c-120v.20261206.json` | 148057 | `3c89558d6bdabc313ad44a7e42a4796bd87eed5ddc7ca803e27b02d98fb4cfb9` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.ss-125c-108v.20261206.json` | 149053 | `438c851aaacf5c97b6ab9ac9251c344bfbc085bb01f9a561ae14a6cd181fd30f` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.ss-27c-108v.20261206.json` | 148574 | `1b9dbe70c4dbfa8f31e9a815d98c6983e70ab05f960f5da5e938cdee0de9bb79` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.ss-m40c-108v.20261206.json` | 148859 | `83f29dfe6e39e7c94bfb9db5f3eab7d169018e9d0f127baa640f334699478c0b` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.ss-m40c-108v.first-attempt.20261206.json` | 850978 | `5d4d0bb8e8cec245ca8bdd57a50ac94e59bdd98473f6bc0dd082a57aeb17b7cf` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.tt-125c-120v.20261206.json` | 148581 | `b733e0174eb51e04b2e4478392a0f26755b8833fabcee865613cd3dc17005a13` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.tt-27c-120v.20261206.json` | 148099 | `8f3e316052d3bb224c4a1e12c4e5006a1c527117b0d37c1022b74a516fea3321` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.tt-27c-132v.20261206.json` | 148432 | `a549a73e3a92de06c74d919f337f4d6e6bca5f5a4933e2b0985745969d6ef685` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/pex.offset-mc.tt-m40c-120v.20261206.json` | 148561 | `d805273438c5e45f7285b51c3f413b3e9eea019edeac1768913c915ac6efd8da` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.ff-27c-132v.json` | 1681 | `832c49a551473efb05db73d898d2abbf3c30bf8eda603b5ed5cbc364702ca7cf` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.fs-125c-120v.json` | 1681 | `091222406e01cb9771bfa9757d0dbf0c4f876b55a0dbc73b747214288ea8b1e0` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.fs-m40c-120v.json` | 1681 | `c5f47bd0d6117ca5f3a3bbdb754a374b1363f4383a7fb1a6eb50438b6d3dc1fb` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.probe.json` | 1679 | `6e36a2eb65ac01e8d7d02ce37d3b61fc8e79863a01471ff07b8697b862c30d6e` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.sf-27c-120v.json` | 1680 | `44fa41d77eea332ec80a0c597931c9c3a5a9e1d8de91e3a38801a6dbc26415dc` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.ss-125c-108v.json` | 1682 | `f2e3e2e54039ee96bb1b01b0e4492586962e9c8ef0d7eb3fa1a53922bf970fd0` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.ss-27c-108v.json` | 1681 | `677a749438b96c6d77c04cba758c58412faf8496cb6b742d878095c86bf0edc8` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.ss-m40c-108v.json` | 1682 | `4cecd6f6428e0cd9e459029f492900569b837f72fc6d35a24712c6ce1c7569b9` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.tt-125c-120v.json` | 1681 | `ccd47f1916174676a3b64f05bc264cc20995e3299289cf2f74f66deb430d8ca8` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.tt-27c-120v.json` | 1680 | `4d63d7e9565b557f7e28538a82d4eeb01bda2e890b0c2bc43a5d4efbb3789cd4` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.tt-27c-132v.json` | 1681 | `d3672635e02d6c605c1b230884884bca32425947ca39928d72983cd664cd882c` |
| `sim/comparator-pex/reports/20261206-issue61-offsetmc/requests/offset_mc.mc.tt-m40c-120v.json` | 1681 | `2668f6ee22a1b30fc0be1b663d5123e6859f05ae93c722dd94c3bc95930dd385` |

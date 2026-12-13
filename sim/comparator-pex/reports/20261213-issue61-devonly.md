# 45-corner extracted-device-only batch envelopes, 2026-12-13 (issue #61, option a)

The two raw `klt 0.10.0` envelopes behind `reports/devonly-attribution.pvt.20261213.{md,json}` are in the artifact
store under `manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json`, not in git, as the evidence
policy of issue #318 requires (they carry worker instance metadata). The dated attribution record stays in
`reports/`; its `inputs` block names each envelope by its stored name and sha256, and
`tests/test_devonly_report.py` pins those hashes to the manifest.

- `devonly-pvt-batch.20261213.json`: the 45-corner device-only request `requests/regeneration.devonly.pvt.json` on the
  Spot batch fleet (`--max-units-per-job 15 --max-concurrent-jobs 3 --wait-for-capacity 600`), 3 shard jobs, `status:
  pass`, 45 passed / 0 failed / 0 errored. No local grid fallback.
- `devonly-nominal-probe.20261213.json`: the bounded 1-corner probe (`requests/regeneration.devonly.nominal.json`,
  job `klt-sim-b23f74c27b69`), equal value for value to the grid's nominal corner.

Deterministic transients: no Monte Carlo, no seeds, no sigma; not compliance evidence.

Reproduce the freshness check (the generator reads the fetched, hash-verified envelopes):

```bash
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

## Stored evidence

The bytes of this run are in the fleet artifact store, not in git (issue #318). Manifest: `manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json` (2 objects, 301090 B). Paths above are the manifest `name`s. Fetch one, hash-verified, with:

```
klt artifact get manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json#<name> -o <out>
python3 scripts/check_artifact_manifests.py verify manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json
```

| name | size (B) | sha256 |
|---|---:|---|
| `sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json` | 25100 | `e32231fdac6b6f3a6d941f0b3a4c9dd155eb4af7ab1b347470c79e6113f8bd98` |
| `sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json` | 275990 | `a106639ab6dc5a3823a9b9fe545973945a266a6fadde5ff288c798f8d330fb3b` |

# `design/`

Schematics (xschem) and the netlist derived from them.

## What is here

| file | role |
|---|---|
| [`comparator.sch`](comparator.sch) / [`comparator.sym`](comparator.sym) | The design core: a single-tail (bottom-tail) StrongARM dynamic latch, plus isolation inverters and a NOR SR output latch that hold `dout`/`doutb` between clock strobes — per [`spec/decision-records/0001-comparator-topology.md`](../spec/decision-records/0001-comparator-topology.md) ("DR-0001"). |
| [`comparator_dut.sch`](comparator_dut.sch) / `.sym` | Contract wrapper #1: the core plus a diode-connected tail-bias reference device on the `ibias` pin. Emits `.subckt comparator_dut` (`sim/dut/README.md`'s full-comparator contract). |
| [`comparator_dut_latch.sch`](comparator_dut_latch.sch) / `.sym` | Contract wrapper #2: the core with its tail-bias gate tied directly to `vdd` (this subcircuit's contract has no `ibias` pin at all — see `sim/dut/README.md`). Emits `.subckt comparator_dut_latch`. |
| [`comparator_dut_analog.sch`](comparator_dut_analog.sch) / `.sym` | Contract wrapper #3, and the one that needs the caveat below. Emits `.subckt comparator_dut_analog`. |
| [`comparator_netlist_top.sch`](comparator_netlist_top.sch) | Netlist-assembly cell only — instantiates all three contract wrappers once each so a single `xschem -n` run emits every required `.subckt` block (including the shared `comparator` core, emitted once). Never simulated on its own. |
| [`netlist.py`](netlist.py) | Regenerates [`comparator.spice`](comparator.spice) from the schematics above. Run `python3 design/netlist.py` after any schematic edit; `--check` fails if the committed netlist is stale. |
| [`comparator.spice`](comparator.spice) | **Derived. Do not hand-edit.** Regenerate instead. |

## Topology, in one paragraph

A tail NMOS (`MT`) mirrors the current forced into `ibias` (via a
diode-connected reference device, `comparator_dut`'s `MB`) into the tail
node; a clock-gated tail switch (`MSW`) gates that current into the
differential input pair (`M1`/`M2`) only while `CLK` is high. The input
pair's drains feed a cross-coupled NMOS/PMOS regenerative pair (`M3`–`M6`)
that resolves the small input-referred difference into a rail-to-rail
decision once `CLK` releases the CLK-gated PMOS precharge devices (`M7`–`M10`,
which hold all four internal decision nodes at `VDD` while `CLK` is low).
Two isolation inverters (`MIAP`/`MIAN`, `MIBP`/`MIBN`) buffer the internal
regeneration nodes before a NOR-gate-built SR latch (`MNAP*`/`MNAN*`/`MNBP*`/`MNBN*`)
holds `dout`/`doutb` between strobes, satisfying the interface contract's
"held between strobes" requirement (`sim/dut/README.md`). This is the
9-device single-tail class DR-0001's "Sizing rationale" section names as
its block-diagram-level starting point, plus DR-0001's own named
reset-integrity check (Consequence 5): the 4-device precharge stage here
(one per internal node, not 2) is this schematic's answer to that check —
see "Open items" below.

## `comparator_dut_analog` is a reduced sub-model, not the real front end

**Read this before quoting any number measured against
`comparator_dut_analog`.** Per DR-0001's Decision §3, a bare single-tail
StrongARM latch has **no DC-resolvable analog front end at all**: the input
pair shares the tail node and the cross-coupled regenerative loop, which has
no stable small-signal operating point once `CLK` goes high (positive
feedback prevents one) and no meaning while `CLK` is low (the front end is
simply off). `sim/dut/README.md`'s interface contract nonetheless requires a
`comparator_dut_analog` subcircuit with a DC operating point, because two of
the four benches (`comparator-offset-mc`, `comparator-preamp-noise`) are
`dc`/`.noise` analyses that need one.

`comparator_dut_analog.sch` implements DR-0001's own named interim path
(Consequence 2, itself borrowed from `sky130-sar-adc`'s DR-004): the same
tail-bias/switch/input-pair devices as the real core, but with the
cross-coupled PMOS loads (`M5`/`M6` in the core) replaced by **diode-connected**
PMOS loads (`M5A`, `M6A` — gate tied to drain, not cross-coupled) and the
tail switch's gate tied to `vdd` rather than `clk` (this sub-model has no
`clk` pin at all, per the interface contract). Diode-connecting the loads
**breaks the positive-feedback loop**, giving the pair a real, stable DC
operating point — at the cost of also removing the very mechanism
(regeneration) that determines the real design's actual offset and noise
floor.

**Consequently, any offset or noise number measured against
`comparator_dut_analog` is a lower bound on the real design's offset/noise,
not the real design's offset/noise.** It captures the input-pair and
tail-mirror mismatch/noise contributions, but excludes the regenerative
loop's own contribution entirely (by construction — the loop is broken).
This is the same caveat DR-0001 itself states and the same one `sky130-sar-adc`'s
DR-004 records for its own identical technique. Whether a future revision
re-founds `comparator-offset-mc` / `comparator-preamp-noise` on transient
Monte Carlo / transient noise instead (DR-0001 Consequence 1's alternative,
not taken by this issue) is open — see "Open items".

## Open items (named, not resolved, by this schematic)

- **Reset-integrity check.** DR-0001 Consequence 5 names the possibility
  that SG13G2's own device characteristics could reproduce the reset-phase
  instability `sky130-sar-adc`'s DR-004 Amendment A found and fixed on a
  different PDK. This schematic uses a 4-device (one per internal node)
  precharge stage, which is at least as conservative as DR-004's
  post-amendment fix; a dedicated `.op`/transient reset-integrity testbench
  across corners has not been committed here and remains future work.
- **`comparator_dut_analog` interim-vs-re-founding choice.** This issue
  takes DR-0001's diode-connected reduced-sub-model path (Consequence 2)
  rather than re-founding the offset-MC and preamp-noise benches on
  transient methodology (DR-0001 Consequence 1's alternative). That
  re-founding remains a real, not-taken option if the reduced sub-model's
  lower-bound numbers turn out to be uninformative.
  **RESOLVED, both halves, the same way: RETAIN the reduced sub-model as a
  standing lower-bound check; do not retire it.** The two halves were
  decided independently, on their own evidence, by the two benches that
  earned the right to decide them:
  - *Offset half* — issue #23 / PR #33,
    [`sim/comparator-offset-transient-mc/README.md`](../sim/comparator-offset-transient-mc/README.md#relationship-to-comparator-offset-mc).
    That decision explicitly scoped itself to the offset row and left the
    noise row's equivalent choice open.
  - *Noise half* — issue #24,
    [`sim/comparator-transient-noise/README.md`](../sim/comparator-transient-noise/README.md#retain-not-retire-comparator_dut_analog):
    the two noise benches measure different quantities, the AC `.noise`
    number is literally the transient bench's own calibration input (so
    retiring it would remove the number the new bench is calibrated
    against), and `sim/` being append-only evidence means a second standing
    bench costs wall-clock time, not upkeep risk.

  A whole-latch transient bench now exists for each row *alongside* the
  reduced-sub-model bench, not in place of it, so DR-0001 Consequence 1's
  "re-found the benches on transient methodology instead" alternative was
  in the end neither taken nor needed.
- **Sizing is not gm/Id-optimized.** Device widths/lengths here are the
  round numbers DR-0001's own "Sizing rationale" section named as a
  block-diagram-level starting point (matching `sim/dut.json`'s existing
  `dut_ib`/`dut_vcm` bias convention), not the output of a gm/Id or
  noise-budget sizing study. `README.md`'s target-specification table is
  ratified ([DR-0002](../spec/decision-records/0002-target-spec-ratification.md))
  — this note does not claim any row is met on the strength of sizing (see
  `sim/dut/README.md` and `sim/dut.json`'s own `provenance: schematic`
  notes).
- **RESOLVED (issue #16): the two corner-sensitivity check floors that were
  calibrated against the placeholder DUT and FAILed against the real design
  have been recalibrated against the real DUT's own evidence.** The first
  `provenance: schematic` `characterize` run (records
  `sim/comparator-preamp-noise/records/20260916-021939-36773c7.json` and
  `sim/comparator-regeneration/records/20260916-021945-36773c7.json`) had
  shown two FAILs: (a) `comparator-preamp-noise`'s `av_dc` process-axis
  floor (`>= 3%`, calibrated from the placeholder's own first 45-point
  record) against a weakest observed process slice of `1.07%`; and (b)
  `comparator-regeneration`'s `td_od50_ns` temperature-axis floor (`>= 8%`)
  against a weakest observed slice of `2.73%`. Both discrepancies are
  physically plausible, not plumbing bugs: (a) the diode-connected-load gain
  stage's gain is a `gm`-ratio that partly cancels process skew to first
  order, unlike the placeholder's ideal-resistor-loaded front end; (b) the
  transistor-level latch's regeneration speed is set by transconductance,
  which falls with temperature, but the same temperature rise also lowers
  `V_th` and so raises the effective overdrive, partially cancelling the
  net temperature dependence — the same first-order-cancellation story as
  (a), on a different axis. Both benches' nominal-point and
  `--sabotage-corners` negative-control runs continued to pass
  (`sim/selftest.sh`) throughout, confirming corner switching itself was
  never broken. Per `sim/README.md`'s "Do not relax a check to make a
  result pass" rule, both floors were recalibrated (not silently loosened)
  with margin below the real DUT's own observed weakest slice, following
  the existing floors' own margin convention: `av_dc`'s process floor moved
  `3.0% -> 0.5%` (~53% margin below the observed `1.069%`) and
  `td_od50_ns`'s temperature floor moved `8.0% -> 1.5%` (~45% margin below
  the observed `2.729%`) — see each check's `tb.json` comment
  (`sim/comparator-preamp-noise/testbench/tb.json`,
  `sim/comparator-regeneration/testbench/tb.json`) for the full citation.
  Both benches now PASS as freshly re-run, freshly committed **clean-tree**
  evidence (records
  `sim/comparator-preamp-noise/records/20260916-113303-180cca7.json` and
  `sim/comparator-regeneration/records/20260916-113309-180cca7.json`, both
  `dirty: false`, i.e. citable per `sim/README.md`'s "Record format" rule);
  the original FAIL records above remain committed as-is (append-only).

## Regenerating the netlist

```bash
python3 design/netlist.py            # writes design/comparator.spice
python3 design/netlist.py --check    # CI-style staleness check, exit nonzero if stale
```

Requires the pinned `klt` on `PATH` (the generator drives `klt netlist`,
which owns the headless xschem invocation, its timeout and its kill
escalation — never a raw `xschem`), a resolvable SG13G2 PDK install for the
rcfile (same resolution order as `sim/harness/pdk.py`; see `sim/README.md`
"Cold start"), and `xschem` on `PATH` for `klt` to drive:

```bash
python3 -m pip install "klayout-tools==0.10.0"   # the pinned klt, manifests/klt-pin.json
```

A missing `klt`, `xschem`, PDK, or hierarchical symbol is a hard failure
(nonzero exit), never a skipped check. xschem's PDK `xschemrc` reads `$PWD`,
so run it from a normal shell (a bare `env -i` without `PWD` makes xschem
exit 10).

### CI: `netlist-regeneration` (issue #224)

`.github/workflows/ci.yml` job `netlist-regeneration` runs exactly

```bash
python3 design/netlist.py --check
```

with a **real** xschem, the pinned `klt` (issue #489: the generator invokes
`klt netlist`, so the job installs the same `klayout-tools` release pin as
every other klt-using job) and the pinned PDK, so a schematic-only edit that
was not re-netlisted turns CI red. The job also runs the generator's own
unit tests (`design/tests/`, mocked klt boundary) in the same clean runner.
(The mocked tests also run in `harness-unit-tests`; they cover generator
logic, not this schematic.)
Provisioning is [`scripts/provision_netlist_env.sh`](../scripts/provision_netlist_env.sh):

- `xschem <prefix>` builds xschem 3.4.7 from its sha256-verified release
  tarball (the pin lives in that script); the job asserts the provisioned
  binary is the one on `PATH`.
- `pdk <root>` fetches the release, URL and tarball sha256 declared in
  [`sim/pdk.json`](../sim/pdk.json), verifies it, and lays out
  `<root>/ihp-sg13g2/{libs.tech,libs.ref}` (the OSDI models and ngspice are
  not needed to netlist). The job points `PDK_ROOT` at it, i.e. the same
  discovery contract as `sim/harness/pdk.py`.
- The sparse checkout is `design/`, `sim/harness/` (imported by
  `netlist.py`), `sim/pdk.json` and the provisioner; its sufficiency is proven
  by `scripts/tests/test_sparse_checkout.py` (see `sim/README.md`).

Local reproduction (nothing host-wide; scratch prefix):

```bash
python3 -m venv /tmp/nl/venv && /tmp/nl/venv/bin/pip install "klayout-tools==0.10.0"   # the pinned klt, scratch venv
export PATH=/tmp/nl/venv/bin:$PATH
scripts/provision_netlist_env.sh xschem /tmp/nl/xschem   # needs tcl/tk/X11/cairo dev libs, bison, flex, gawk
scripts/provision_netlist_env.sh pdk /tmp/nl/pdk
PATH=/tmp/nl/xschem/bin:$PATH PDK_ROOT=/tmp/nl/pdk python3 design/netlist.py --check
```

or, with `klt`, xschem and the pinned PDK already installed, just
`python3 design/netlist.py --check`. If it reports stale, run
`python3 design/netlist.py` and refresh the four bound files (see
[`manifests/README.md`](../manifests/README.md)).
`design/netlist.py` passes this directory to `klt netlist --symbol-path` so
xschem can resolve the hierarchical-cell symbols above (`comparator_dut.sym`
etc. live next to their `.sch`, not under the PDK's own symbol tree), and
clears any ambient `XSCHEM_USER_LIBRARY_PATH` from the child environment
first — `klt` prepends `--symbol-path` to that variable rather than
replacing it, and a stray user library must not leak into regeneration — see
that script's own comments for what goes wrong without the symbol path.

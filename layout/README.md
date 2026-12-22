# layout/

Layout of the comparator: a generator, the GDS stream it draws, and the
one-command flow that regenerates and checks it (issue #58, T1 item 2).

| File | What it is |
|---|---|
| `comparator/comparator.gds` | **The committed stream.** One flat top cell, `comparator`, 31.46 x 76.00 um, dbu 1 nm. |
| `comparator/drc_report.json` | **Committed evidence (issue #59, T1 item 3).** The `klt drc --deck sg13g2 --top comparator` JSON envelope for the stream: `status: clean`, 0 violations. Cited by `manifests/sg13g2-comparator.json`. |
| `comparator/erc_supply_spec.json`, `comparator/erc_report.json` | **Committed evidence (issue #38, T1 item 11).** The `klt erc` supply-spec request and its JSON envelope for the stream: 0 findings, nothing skipped. Cited, together with `lvs_report.json`, by `manifests/sg13g2-comparator.json`. |
| `comparator/erc_tool.py` | Derives the ERC request from `common_sg13g2.py`, judges envelopes, and builds the broken temp fixtures of the negative controls. |
| `comparator/generate.py` | The generator. It draws the stream from a device table that it first reconciles with `design/comparator.spice`. |
| `comparator/check_stream.py` | Structural smoke test of a stream: top cell, ports, no host paths. |
| `common_sg13g2.py` | SG13G2 layer table, rule values and drawing primitives (boxes, contacts, vias). |
| `run_flow.sh` | One command that regenerates the stream and runs every check below. |
| `pdk_drc.sh`, `comparator/pdk_drc.py` | **Supplemental** check against IHP's own DRC deck (issue #180); see "Supplemental PDK-deck DRC". Not part of `run_flow.sh` or CI. |
| `comparator/pdk_drc_report.json` | **Committed supplemental evidence (issue #180).** Status `clean` (0 markers, 862 rules executed, both negative controls detected) after the pSD repair of issue #184. Not cited by the manifest. |

Downstream work reads the stream at `layout/comparator/comparator.gds`, top
cell `comparator`. That covers DRC #59, LVS #60, post-layout #61 and
power-delivery #38 (stage 7).

## Regenerating it

```bash
layout/run_flow.sh            # regenerate comparator.gds, then check it
layout/run_flow.sh --check    # leave the committed file alone; prove it reproduces
```

**Prerequisites.** You need [uv](https://docs.astral.sh/uv/) (`uvx`) and
network access to fetch the pinned tools into uv's isolated cache. CI and
the layout flow use `klayout-tools==0.10.0` (PyPI release, tag `v0.10.0` in
`2AMLogic/klayout-tools`). The flow keeps `klayout==0.30.12`, the engine
used for both the previous and current layout reports. klt 0.10.0 was tested
with KLayout 0.30.13. The DRC and LVS reports set
`provenance.klayout_version_mismatch` to `true`. The ERC report records
KLayout 0.30.12 but omits the flag, so it does not disclose the mismatch.
See [the manifest contract](../manifests/README.md). Nothing is installed host-wide.
No PDK install is read: every layer number and rule value is a constant in
`common_sg13g2.py`, so the result does not depend on where, or whether, a
PDK is installed. If the pinned `klt` and `klayout` are already on `PATH`
(CI installs them with `pip`), run `KLT_NATIVE=1 layout/run_flow.sh`.

The generator alone needs only the `klayout` Python module:
`python3 layout/comparator/generate.py [-o out.gds]`.

**Stages** (`run_flow.sh`; each one fails the run on error):

1. **generate.** Before drawing, `generate.py` checks its device table
   against the `.subckt comparator` block of `design/comparator.spice`:
   - the same 24 instances, with none missing and none extra;
   - `sg13_lv_*` flavour (no ThickGateOx is drawn);
   - the same gate net, drain/source nets (as an unordered pair) and bulk;
   - the same L, and a drawn total W equal to the schematic W x m;
   - the same eight pins;
   - identical unit geometry within each matched pair.

   Any difference refuses to draw. So a schematic change the layout does not
   follow cannot regenerate silently. Each of these was checked by mutating
   the netlist: W, gate net, a dropped device, HV flavour and L were all
   refused (`--netlist` points the check at a mutated copy).
2. **reproduce.** A second run from scratch must give a byte-identical
   stream (`cmp`). The GDS is written without BGNLIB/BGNSTR timestamps and
   with a fixed shape order. Output was byte-identical on KLayout 0.30.10 and
   0.30.12, and from a checkout under a different absolute path containing
   spaces.
3. **stream.** `check_stream.py` re-reads the file and checks:
   - exactly one top cell, `comparator`, and it is non-empty;
   - each of the eight ports (`vinp vinn clk vbias dout doutb vdd vss`) has a
     `Metal3.pin` (30/2) box inside drawn Metal3 that carries a
     `Metal3.text` (30/25) label of the same name, and there are no other pins;
   - no text looks like a host path;
   - every shape is a box.
4. **lvs.** `klt extract --deck sg13g2 --top comparator --pins <8 ports>`
   followed by `klt lvs` against the `.subckt comparator` block cut verbatim
   out of `design/comparator.spice` (never edited by hand), with
   `combine_devices` folding fingers and `reference.form: subckt-call`,
   `reference.deck: sg13g2`. This is the T1 item 4 evidence. It writes, all
   under `layout/comparator/` and all derived:

   | file | content |
   |---|---|
   | `lvs_extracted.spice` | the extracted netlist (layout side) |
   | `lvs_reference.spice` | the cut-out comparator subcircuit (reference side) |
   | `lvs_request.json` | the `klt.lvs.request/1` document; netlist paths are relative to the request file, so nothing is host-absolute |
   | `lvs_report.json` | the `klt lvs` envelope that the manifest cites |

   Result: `status: match`, engine `klayout` 0.30.12, 24/24 devices, 18/18
   nets, 8/8 pins (`vinp vinn clk vbias dout doutb vdd vss`, including the
   independent `vbias` pin and `vdd`/`vss`, each with an identical
   layout/reference entry in `net_correspondence`, which item 11 cites next to
   the stage 7 ERC envelope),
   0 mismatches, 0 warnings.

   Limits of the verdict, stated plainly:
   - `power_connectivity.status` is `unchecked`: with `subckt-call` the
     reference carries its own power pins, which take part in the ordinary
     compare, so the signal-only power check does not apply. This is **not** a
     geometric power-grid verification; `vdd`/`vss` are verified only as
     compared nets with matching device connectivity.
   - `body_verification.status` is `unchecked` (pre-extracted netlist form, so
     no deck establishes the tap convention). Body connections are not
     verified by this evidence.
   - Supply geometry is checked by stage 7 (ERC, #38); post-layout (parasitic)
     simulation is separate work (#61).
   - `provenance.input.content_hash` (the value the manifest pins) is the
     hash of the extracted netlist only. The tool does not tie it to the GDS
     or to `design/comparator.spice`, so `--check` proves those links itself
     (below).

   With `--check` the stage requires, in order: a fresh extraction and a fresh
   reference cut to be byte-identical (`cmp`) to the committed
   `lvs_extracted.spice` / `lvs_reference.spice` / `lvs_request.json` (so a
   changed GDS, schematic subcircuit or request fails); `klt lvs --check`
   (netlist hashes still match the envelope); a fresh run of the committed
   request to equal the committed envelope; and the verdict to be a complete
   match (non-empty, no `error` envelope, `status: match`, engine named,
   power verdict not `mismatch`, zero mismatches, 8/8 pins, 24/24 devices,
   all nets, the eight pins corresponding by name, no host path). An empty or
   error envelope fails.
5. **controls.** Two deliberately wrong references must give `mismatch`:
   - M3's gate rewired, which `klt lvs` reports as `device.unmatched`;
   - M1's W at 11.5u instead of 12u, which it reports as `device.property`.

   Without these, a `match` in stage 4 could not be told apart from a compare
   that sees nothing. They run in a temp dir; nothing from them is committed,
   and an empty or error report does not count as a mismatch.

6. **drc.** `klt drc --deck sg13g2 --top comparator --format json` on the
   stream, run from the repo root with the repo-relative path, writing the
   committed `comparator/drc_report.json`. With `--check` it instead requires
   the committed envelope to be fresh (`klt drc --check`). The stage fails
   unless `status` is `clean`, and prints the coverage gaps (quoted in
   `manifests/README.md`).

7. **erc.** `klt erc --deck sg13g2 --top comparator --findings-only` with the
   request `comparator/erc_supply_spec.json`, run from the repo root. This is
   the T1 item 11 evidence (with the stage 4 LVS report). The request is
   *derived*: `comparator/erc_tool.py spec` prints it from the layer table in
   `common_sg13g2.py`, the constants `generate.py` draws with, so no layer
   number is typed twice and `--check` fails if the committed request drifts.

   | declaration | content |
   |---|---|
   | conductors | GatPoly 5/0 (gate role), Metal1 8/0, Metal2 10/0, Metal3 30/0 (labels from Metal3.text 30/25) |
   | vias | Cont 6/0 (GatPoly-Metal1), Via1 19/0, Via2 29/0 |
   | `vdd`, `vss` | `kind: supply`. The two supplies of the eight-port `.subckt comparator` in `design/comparator.spice`; no other supply port exists. |
   | `vbias` | `kind: signal`, **not a supply**. It is an independent bias input port with its own Metal3 pin and its own LVS pin pair; this top does not tie it to vdd (that tie exists only in the `comparator_dut_latch` test wrapper). It is checked as one island that is not shorted to a supply. |
   | tie `nwell_vdd` | well = NWell 31/0; tap = Activ 1/0 & nSD 7/0 & Cont 6/0, i.e. the contacts on the n-tap bars; reaches Metal1; net `vdd` |

   The tie is *checked*, not degenerate: only the n-tap bars carry nSD (the
   PMOS rows carry pSD, the NMOS rows neither), so the narrowing removes the
   source/drain contacts and the run's `erc_coverage.skipped` is empty.

   Result: `erc_status: clean`, 0 findings. `vdd`, `vss` and `vbias` each
   resolve to one island, and the `nwell_vdd` tie is in `erc_coverage.checked`.

   Limits, stated plainly:
   - `klt erc` has no substrate layer to hang a tie on, so the committed
     request declares **no p-tap (substrate) tie**. The flow checks it in a
     temp fixture instead (below); that is a flow check, not cited evidence.
   - Diffusion and well are not conductors in the model. `vdd`/`vss`
     continuity is through contacts, Metal1-3 and vias only (klayout-tools
     #2180 caveat). Each supply already resolves to one island without
     diffusion, so the caveat's false positive does not occur here, and LVS (stage 4) independently matches
     the same devices and nets.
   - Taps are modelled at their contacts joined to Metal1, so a tap whose
     contacts do not land on Metal1 would be reported.
   - The `status` of the envelope is `not_checked`: `--findings-only`
     skips the antenna accumulation and `sg13g2` has no antenna table in the
     pinned `klt`. Item 11 does not grade `status`. Antenna is not claimed.
   - No `devices[]` carve-out is declared (`provenance.devices` is empty): the
     comparator has no poly resistor, MiM or other body spanning a rail pair.
   - `klt erc` has no `--check`, so freshness is checked by this flow:
     `--check` requires the request and a fresh run to reproduce the
     committed files byte-for-byte. `provenance.input.content_hash` (pinned
     by the manifest) is the GDS hash, the same value item 3 pins.

   Negative controls (temp copies of the stream only; committed geometry is
   never edited), each of which MUST give the named result:

   | mutation | expected |
   |---|---|
   | every Via2 under the leftmost vdd track removed | `erc.unconnected_net` |
   | Metal3 strap between the vdd and vss tracks | `erc.supply_short` |
   | nSD removed | `erc.missing_tie` |
   | `tap_requires` omitted from the tie | `erc_coverage.skipped` reason `degenerate_tap_declaration` |
   | substrate fixture with pSD removed | `erc.missing_tie` |

   The substrate fixture adds a scratch layer (200/0, standing for
   "everything outside NWell") to a temp stream and declares tie
   `psub_vss` = Activ & pSD & Cont on `vss`. Unmutated it must be clean with
   the tie checked: every p-tap bar reaches vss.

CI runs `layout/run_flow.sh --check` on every PR. That is the
`layout-reproducibility` job in `.github/workflows/ci.yml`.

## Supplemental PDK-deck DRC (issue #180)

Three tiers, kept apart on purpose:

| Tier | What | Verdict of record |
|---|---|---|
| Curated DRC | klt's `sg13g2` deck, stage 6 of `run_flow.sh`, committed `drc_report.json`, cited by the manifest | `clean`, 0 violations. **Unchanged.** |
| Supplemental verification | IHP's own KLayout deck (IHP-Open-PDK v0.3.0, the release `sim/pdk.json` pins), run by `pdk_drc.sh`, committed `pdk_drc_report.json` | `clean`: 0 markers (was pSD.b x10, pSD.i x52 before issue #184). **Not cited by the manifest.** |
| Remaining gaps | foundry signoff, density/fill, seal ring, antenna, latch-up beyond the deck's own rules | not checked (below) |

```bash
layout/pdk_drc.sh            # run; write layout/comparator/pdk_drc_report.json
layout/pdk_drc.sh --check    # require the committed report to reproduce (writes nothing)
layout/pdk_drc.sh --strict   # additionally exit 1 when the status is `violations`
```

**Prerequisites** (each missing one gives `status: unavailable` on stdout,
exit `3`, and leaves the committed report alone; unavailable is never clean):

- `uvx` (fetches the `klayout==0.30.12` Python module into uv's cache);
- the IHP-Open-PDK v0.3.0 checkout at `--pdk`, `$IHP_PDK_DIR`,
  `$PDK_ROOT/ihp-sg13g2` or `~/share/pdk/ihp-sg13g2`. Its
  `.fetched-version` must read `0.3.0` and the sha256 over its
  `libs.tech/klayout/tech/drc` tree (excluding docs, images, `testing/`) must
  equal the pin in `pdk_drc.py`; otherwise `deck_identity_mismatch`;
- a **KLayout executable >= 0.29.11** (`$KLAYOUT_BIN`, `--klayout`, or
  `klayout` on `PATH`). The deck is Ruby, so the pip `klayout` wheel (module
  only) is not enough. A host with only Ubuntu's 0.28.16 gets
  `klayout_too_old`; running the deck on it fails midway on an unsupported
  method, so it is refused up front. One way to get a binary without a
  host-wide install: `dpkg -x` the upstream `.deb` into a scratch directory and
  export its `usr/lib/klayout` in `LD_LIBRARY_PATH`.

**What is run.** The PDK's own `run_drc.py` with `--topcell=comparator
--run_mode=deep --no_density --mp=1`: the main rule set plus the PDK's
"maximal" extra set (which the PDK itself says is not fully verified). 862
rule categories are emitted. Scope is this standalone cell only.

**Report** (`pdk_drc_report.json`, deterministic, no timestamps or host
paths): the GDS path and sha256 plus the layers actually drawn; the deck
release, `.fetched-version`, tree sha256 and entry point; the KLayout version;
the invocation; every violated rule with its description and its markers
(one marker per lyrdb `<item>`, a list of all that item's values; counts are
items, never flattened values); a `targeted` table giving, for each rule the section above listed
as unchecked (Gat.c, Cnt.e/Cnt.f, the pSD, NWell and latch-up rules), whether
the deck executed it and how many markers it produced; `skipped`;
`not_covered`; and the negative controls.

**Malformed deck output fails closed.** A lyrdb with a missing
`<categories>`/`<items>` container, a blank or duplicate category, an item
whose category is blank or undeclared, or an item with no usable values is
rejected (exit 1, `FAIL: malformed deck report`) and the committed report is
not written; it can never reduce to `clean`. An empty `<categories>`
container is malformed too.

**Incomplete deck runs fail closed (issue #253).** Every deck run (the
committed stream and each negative control) must show that it completed with
the pinned deck's rule inventory before any report is built, otherwise exit 1,
`FAIL: incomplete deck run, nothing written`, and the existing report is left
untouched (`--check` and `--no-controls` included):

- *Exit status is the deck's verdict.* `run_drc.py` exits 0 when its merged
  database has no violations and 1 when it has some, but 1 is also every one
  of its error paths. So 0 is accepted only with zero markers and the deck's
  "KLayout DRC Check Passed" line, 1 only with markers and its "KLayout DRC
  Check Failed: Violations were detected" line; any other status, or a status
  that disagrees with the database, is refused.
- *Completion.* The merged `<stem>_comparator_full.lyrdb` and both rule-set
  logs (`<stem>_comparator_main.log`, `..._sg13g2_maximal.log`) must exist and
  each log must carry the deck's "completed in" line.
- *Coverage.* The database must declare every category in
  `REQUIRED_CATEGORIES` (`pdk_drc.py`): 101 from the main tables and 272 from
  the maximal set. KLayout creates an `output()` category whether or not it
  has markers, so these are present in every complete run. They were derived
  statically from the pinned deck source: literal-named `output()` calls
  whose enclosing blocks are only switches this invocation turns on (the main
  table gates, `unless PRECHECK_DRC`, `RECOMMENDED`/`$recommendedRules`,
  `CONNECTIVITY_RULES`, `$fillerRules`/`$latchUpRules`, and the maximal deck's
  immediately invoked lambdas). Deliberately not required: categories whose
  names are computed in loops/helpers (M2-M5, V2-V4, fillers, offgrid, angle,
  forbidden, pin, Seal.b, Pad.fR, Slt.e1), the layout-dependent Seal.l (needs
  an EdgeSeal boundary) and MIM.gR (needs MIM area), and everything behind
  switches left off (density, antenna, precheck). Extra categories are fine.
  A zero-marker run that passes all three checks is still `clean`;
  violations keep the existing exit semantics (`--strict` exits 1).

`test_pdk_drc.py` exercises these refusals against a fake `run_drc.py` (no
PDK or KLayout needed). `layout/tests/pinned_deck_contract.py` re-derives
`REQUIRED_CATEGORIES` from the source of a local checkout matching the pinned
tree (a static check; it does not run the deck). CI has no PDK, so it is kept
out of the CI discovery pattern (`test_*.py`) and runs by hand:
`python3 -I layout/tests/pinned_deck_contract.py`. A missing or non-pinned
deck fails that run (exit 1) rather than skipping. The checks have not yet been
exercised by a real deck run: the host that added them has only KLayout
0.28.16 (`klayout_too_old`). The committed `pdk_drc_report.json` predates them
and is not rewritten; its 862 executed categories and all-executed `targeted`
table are consistent with the contract.

**Checked vs skipped.** "Executed" means the deck emitted a result category
for the rule. A rule whose layers are not drawn here (pads, MiM, HBT, seal
ring, top metals, ...) executes vacuously, so executed is not the same as
exercised; compare against `drawn_layers`. Skipped: density (needs chip-level
fill, so a result on a standalone cell would be meaningless), antenna, and the
PDK pre-check set. Gat.c, Cnt.e, Cnt.f, NW.*, LU.* and the other pSD rules
ran on drawn Activ/GatPoly/Cont/pSD/NWell and gave 0 markers.

**Findings and repair (issue #184).** The first run (GDS sha256 `67e44380...`)
found pSD.b (min pSD space 0.31 um, 10 markers) and pSD.i (min pSD enclosure of
PFET gate 0.30 um, 52 markers). Cause: PMOS pSD used the 0.18 um Activ
enclosure (`PSD_C`) on every island, too small for pSD.i and leaving 0.04 um
implant gaps between default 0.40 um island gaps. The generator now encloses
PMOS islands by `PSD_G = 0.30` um (taps keep `PSD_C`), so neighbouring island
implants overlap and merge. Result on GDS `583e99c6...`: 0 markers, same pinned
deck, both controls detected. Device inventory, LVS netlist and sizing are
unchanged (`lvs_*` files byte-identical). Extracted parasitics differ:
`layout/comparator/pex_report.json` and `comparator.pex.spice` still describe
the previous GDS (`67e44380...`) and are not rewritten. Re-extraction on the
current GDS is recorded under `sim/comparator-pex/reports/`: every batch
record there since 2026-10-30 extracts the netlist sha256 `b313a02d...b51d47`
from `583e99c6...`, and since 2026-12-06 the T1 item-7 citation is that
grid's `klt pex` report, `pex.grid.pvt.20261206.json` (#61). `layout/tests/klayout_test_implant_geometry.py` checks the committed GDS and
that the old geometry is detected. It needs the klayout module, so it is kept
out of the stdlib-only CI discovery (`test_*.py`); it runs in the
KLayout-equipped `layout-reproducibility` CI job (issue #257), where an empty
population, a skip or a failure fails the job, and on demand locally:
`uvx --from klayout==0.30.12 python -I -m unittest discover -s layout/tests -p 'klayout_test_*.py'`.

**Negative controls.** Two temp copies of the stream, each with one deliberate
defect drawn clear of the cell (a 0.10 um Metal1 sliver; a GatPoly stripe with
a 0.05 um endcap over a scratch Activ) must each trip the named rule (M1.a,
Gat.c), which the committed stream does not trip. The committed GDS is hashed
before and after and never written. A control that is not detected fails the
run.

`layout/tests/test_pdk_drc.py` (CI, stdlib only) guards the committed report
against the committed GDS hash and the pinned deck identity, and tests the
unavailable paths. The deck run itself is local-only, because CI has neither
the PDK nor a KLayout executable.

**Follow-ups.** Tool gap (no klt runner for
a vendor Ruby deck, no `unavailable` convention):
[2AMLogic/klayout-tools#3076](https://github.com/2AMLogic/klayout-tools/issues/3076).

**Remaining physical-signoff gaps.** Not checked by anything here: foundry
signoff (this is IHP's open deck), density/fill, seal ring, antenna, and
latch-up beyond LU.* in the deck (no guard rings are drawn). Curated DRC
margins in `common_sg13g2.py` remain unverified by anything but this run.

## What is drawn

Every row is centred on x = 0. From bottom to top:

| Row | Devices | Drawn as | Placement |
|---|---|---|---|
| p-tap | substrate tie, vss | contacted p+ bar | |
| R_T | MT (w=40u l=0.5u) | 8 fingers x 5.0u, merged diffusion | |
| R_SW | MSW (w=40u l=0.13u) | 8 x 5.0u, merged diffusion | |
| p-tap | vss | | |
| R_IN | M1/M2 input pair (w=12u l=0.34u) | 2 unit cells each, 4 x 3.0u | A B B A common centroid |
| R_LN | M3/M4 NMOS latch (w=3u) | 2 unit cells each, 4 x 0.75u | A B B A common centroid |
| p-tap | vss | | |
| n-tap | vdd, inside the one NWell | contacted n+ bar | |
| R_LP | M5/M6 PMOS latch (w=3u) | 2 unit cells each, 4 x 0.75u | A B B A common centroid |
| R_RST | M7/M8 (w=6u), M9/M10 (w=3u) reset | M7/M8: 2 cells, 4 x 1.5u; M9/M10: 1 cell, 2 x 1.5u | M9 M7 M8 M8 M7 M10: M7/M8 common centroid, M9/M10 mirror |
| R_OP | output PMOS: MIAP/MIBP, NOR pull-ups MNAP1/2, MNBP1/2 | one finger each, as in the schematic | mirror-symmetric (A half / B half) |
| n-tap | vdd | | |
| p-tap | vss | | |
| R_ON | output NMOS: MIAN/MIBN, MNAN1/2, MNBN1/2 | one finger each | mirror-symmetric |
| p-tap | vss | | |

The extractor therefore sees 38 nfet + 26 pfet *fingers*.
`klt lvs --combine_devices` folds them back into the schematic's 24 devices.

**Matching strategy.** This is the part to review, because offset sigma is a
ratified row.

- **Unit cells.** Every matched device is built from identical unit cells.
  A unit cell is one Activ island with two fingers sharing a central drain:
  source | gate | drain | gate | source. Islands are never merged with their
  neighbours. So every finger of A and of B has the same length of
  diffusion, the same contacts and the same neighbouring-poly distance. A
  merged ABBA strip would give the outer devices an Activ edge the inner
  ones do not have.
- **Edge dummies.** At each end of a matched row, a field-poly stripe sits
  where the next unit's outer gate would be. The end units then see the same
  poly neighbourhood as the inner ones.
- **Common centroid.** M1/M2, M3/M4, M5/M6 and M7/M8 are placed A B B A, so
  both devices' width-weighted gate centroids are at x = 0. `generate.py`
  computes this from the drawn fingers and fails if it is not exact; it
  prints the centroids. This cancels a linear gradient along x only. It is
  1-D: there is no cross-quad, so a gradient along y is not cancelled.
  M9/M10 have one cell each and are placed mirror-symmetrically (x = -5.4 /
  +5.4 um).
- **Mirrored routing.** Gate nets ride horizontal Metal2 buses below each row
  and source/drain nets ride horizontal Metal2 buses above it. Nets cross
  between rows on vertical Metal3 tracks. The A-side nets (vinp, np, ln, lnb,
  doutb) have their tracks in the left channel. Their B-side mirrors (vinn,
  nn, lp, lpb, dout) have tracks at the same distance in the right channel.
  `clk`, `vss` and `vdd` have tracks on both sides. In the four matched rows
  every bus spans the same full width, so the A and B buses have equal
  length.
- **Residual asymmetry, not hidden.** Within a row, A and B occupy different
  bus *levels*, 0.70 um apart. So one side's M1 drain strap or gate stub is
  0.70 um longer per finger than the other's. That is a small capacitance
  mismatch on np/nn and ln/lp, and between the vinp and vinn gate
  connections. Post-layout extraction (#61) should quantify it rather than
  assume it away.

## What this layout is, and is not

- **No PDK PCells.** Devices are drawn from base layers (Activ, GatPoly,
  Cont, pSD/nSD, NWell, Metal1-3, Via1-2), with the device-defining
  dimensions exact (W per finger, L) and the rule values listed in
  `common_sg13g2.py`. That follows the `2AMLogic/sg13g2-ldo` generator
  pattern. It does not reproduce every detail of IHP's PCells.
- **Finger split.** Except for the output stage, devices are drawn
  multi-finger where the schematic declares `ng=1` (see the table above).
  Total W and L match exactly. But a 4 x 0.75u device is not electrically
  identical to a 1 x 3u one: it differs in junction area/perimeter,
  length-of-diffusion and narrow-width behaviour. The schematic-level
  results under `sim/` assumed single fingers. This is a layout decision for
  matching, and its electrical cost is #61's to measure.
- **DRC.** The stream is clean against klt's *curated* `sg13g2` deck at the
  pinned build: 0 violations, committed as `comparator/drc_report.json`
  (stage 6). That deck covers a subset of the rules: width, space and
  enclosure for Activ, GatPoly, Cont, Metal1-5 and vias. Its stated coverage
  gaps (layers drawn without rules, skipped rules, deck scope) are quoted in
  `manifests/README.md`. Rules it does not check were drawn with margin, from
  IHP's SG13G2 layout rules as cited in `common_sg13g2.py`. These include:
  - Gat.c endcap;
  - Cnt.e and Cnt.f;
  - pSD enclosure;
  - NWell enclosure and spacing;
  - latch-up tap distance.

  Those were not checked by the curated deck; the supplemental PDK-deck run
  below does exercise them (clean since issue #184). There is no
  density fill or seal ring.
- **Connectivity.** Stage 4 is the committed LVS evidence (#60); see its
  limits above (power and body verdicts `unchecked`).
- **Bodies.** NMOS bodies are the substrate, tied to vss by five p-tap bars.
  PMOS bodies are one NWell, tied to vdd by two n-tap bars. There are no
  guard rings around the input pair or the latch.
- **Labels.** Besides the eight ports, every routed internal net carries a
  `Metal3.text` label (np, nn, ln, lp, lnb, lpb, tail, tmid). Extraction
  therefore names them, which helps debugging. Pass `--pins
  vinp,vinn,clk,vbias,dout,doutb,vdd,vss` to `klt extract` to keep only
  the real ports as pins. The series-stack nodes `na`/`nb` are shared
  diffusion with no contact and extract as anonymous nets.
- **Pins.** Each port has one pin, on the edge its track reaches.
  - Bottom edge: `vinp`, `vinn`, `vbias`, `vss`.
  - Top edge: `clk`, `doutb`, `dout`, `vdd`.

  `clk`, `vss` and `vdd` are pinned on their left track only. The right
  tracks are the same nets, joined through the buses and tap bars.

## Known tool friction

- `klt lvs` crashes when the reference file also contains subcircuits that
  instantiate the selected top. `design/comparator.spice` does: its
  `comparator_dut*` wrappers instantiate `comparator`. The tool gap is filed
  generically as
  [2AMLogic/klayout-tools#2852](https://github.com/2AMLogic/klayout-tools/issues/2852).
  `run_flow.sh` works around it by cutting the `.subckt comparator` block
  into the committed `lvs_reference.spice`, derived deterministically from
  `design/comparator.spice` on every run and compared byte-for-byte in
  `--check`.
- `klt lvs --check --rerun` cannot replay a `subckt-call` report (the
  envelope does not echo `reference.form`); the flow uses cheap `--check`
  plus its own fresh-run comparison instead. Filed generically as
  [2AMLogic/klayout-tools#2907](https://github.com/2AMLogic/klayout-tools/issues/2907).

## Manifest citation (T1 item 2)

[klayout-tools#2718](https://github.com/2AMLogic/klayout-tools/issues/2718)
landed upstream (PR #2843, `3a75c3ae`), and this repo's pin now includes it.
`manifests/sg13g2-comparator.json` cites item 2 through the generic envelope
`manifests/evidence/item2-layout.envelope.json`, which names
`layout/comparator/comparator.gds` in `provenance.input.path` and pins its
content hash. Regenerating the GDS changes that hash: refresh the envelope,
the manifest pin and `manifests/t1-signoff-report.json` in the same change
(see `manifests/README.md`).

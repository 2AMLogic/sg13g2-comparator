# Work log

Merged pull requests and closed issues from the preceding 30 days, recorded by Guide. These entries describe repository activity, not engineering verification.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-30

- **Issue #688** (closed): Share staged evidence validation across the offset and kickback drivers
- **PR #697**: Share staged evidence validation across the offset and kickback drivers
- **Issue #683** (closed): Remove the Git helper’s unchecked mode for append-only evidence lookups
- **PR #698**: Remove the Git helper's unchecked mode for append-only evidence lookups
- **Issue #693** (closed): Share envelope provenance fields across the PEX charge and power reports
- **PR #696**: sim(comparator-pex): share envelope provenance fields across the PEX charge and power reports
- **Issue #691** (closed): Reuse the DR-0002 grader formulas in the PEX Monte Carlo grid
- **PR #695**: Reuse DR-0002 grader formulas in the PEX Monte Carlo grid

- **Issue #662** (closed): Run and publish the 45-corner static-offset diagnostic for schematic, device-only and PEX
- **PR #692**: sim(comparator-pex): record the three-leg static switching-threshold diagnostic (#662)

### 2026-12-29

- **Issue #686** (closed): Separate finger count from junction size in the comparator's post-layout slowdown
- **PR #690**: diag(sim): separate finger count from junction size in the post-layout slowdown (#686)
- **PR #689**: chore(loom): resync installed Loom to v0.20.203
- **Issue #552** (closed): Measure strobe-qualified kickback residue at the two DR-0004 cold edge corners
- **PR #685**: chore(loom): resync installed Loom to v0.20.200
- **PR #684**: chore(loom): resync installed Loom to v0.20.199
- **PR #554**: sim: measure strobe-qualified kickback residue at the DR-0004 cold edges

### 2026-12-28

- **PR #682**: chore(loom): resync installed Loom to v0.20.196

### 2026-12-27

- **Issue #679** (closed): Read the submitted PEX noise request once for metadata and digest
- **PR #680**: fix(pex): read the submitted noise request once
- **Issue #665** (closed): Find a sizing or bias that meets Row 2 noise and Row 4a kickback together, starting from w10
- **PR #678**: sim: close out the issue 665 Row 2 / Row 4a sizing search (unratified)
- **PR #677**: sim: continue the issue 665 Row 2 / Row 4a sizing search (partial, unratified)

### 2026-12-26

- **PR #676**: chore(loom): resync installed Loom to v0.20.187
- **PR #673**: sim: #665 Row 2 / Row 4a search from w10, first campaign (stored evidence, unratified)
- **Issue #672** (closed): Read each device-only PVT attribution input once
- **PR #675**: fix(pex): read each device-only attribution input once
- **PR #671**: chore(loom): resync installed Loom to v0.20.186

### 2026-12-25

- **Issue #529** (closed): Instrument the stored memory-series repeat envelopes for null/null pairs (needs artifact-broker roster access)
- **Issue #666** (closed): Remove six unread parameters and two unreferenced constants in sim/
- **PR #669**: chore(sim): remove six unread parameters and two unreferenced constants
- **Issue #668** (closed): Share the copied path, provenance and input-pair helpers in sim/kltsim
- **PR #670**: refactor(sim): share the copied path, provenance and input-pair helpers in kltsim
- **PR #667**: chore(loom): resync installed Loom to v0.20.184
- **Issue #476** (closed): Draft the decision record on adopting the 8 µm input pair for Row 4a kickback
- **Issue #663** (closed): Remove two uncalled functions in sim/kltsim/kickback_decision.py (load_envelope, _mark)
- **PR #664**: chore(sim): remove uncalled load_envelope and _mark from kickback_decision

### 2026-12-24

- **PR #661**: chore(loom): resync installed Loom to v0.20.176

### 2026-12-23

- **PR #659**: Bump Repo Skills 0.29.20 -> 0.29.29

### 2026-12-22

- **PR #660**: chore(loom): resync installed Loom to v0.20.165
- **PR #658**: chore(loom): resync installed Loom to v0.20.164
- **Issue #654** (closed): Move the klt pin to the 0.10 release the fleet runner accepts; the last two batch series used out-of-pin clients
- **PR #657**: chore: move the klt pin to 0.10.0 and re-freeze layout evidence

### 2026-12-21

- **Issue #655** (closed): Remove edge_offset's second copy of the staged batch-submit contract: route it through kltsim.staged_run
- **PR #656**: refactor(sim): submit edge_offset parts through kltsim.staged_run
- **PR #653**: docs: refresh the roadmap to 2026-12-21
- **Issue #609** (closed): Input common-mode range: characterize and propose a continuous window over temperature (replaces DR-0004's three-point row)
- **Issue #651** (closed): Read and hash each PEX charge and power report envelope once
- **PR #652**: fix(pex): read each Row 4a and 5b report input once
- **PR #650**: feat: assess span-enclosure feasibility for the common-mode window and record the early-stop finding
- **PR #649**: feat: grade the klt 0.10 common-mode window campaign, record DR-0036
- **Issue #470** (closed): Merge queue: add the merge_group trigger and adapt the PR-metadata gates
- **Issue #84** (closed): Auditor Capability Request: Python 3 unavailable for local CLI validation

### 2026-12-19

- **Issue #308** (closed): Remove dead _spec_meas left behind by closed #295
- **PR #643**: feat(pex): add 45-corner extracted-device-only attribution study

### 2026-12-17

- **PR #648**: Bump Repo Skills 0.27.8 -> 0.29.20

### 2026-12-16

- **PR #647**: chore(loom): resync installed Loom to v0.20.144
- **PR #644**: chore(loom): resync installed Loom to v0.20.136

### 2026-12-14

- **Issue #645** (closed): Share delta-row status counts between PEX offset and noise records
- **PR #646**: refactor: reuse point_counts in the PEX offset record generator

### 2026-12-13

- **PR #642**: chore(loom): resync installed Loom to v0.20.125

### 2026-12-09

- **PR #636**: fix(pex): derive offset MC reduction cards from the bench expressions

### 2026-12-08

- **PR #641**: chore(loom): resync installed Loom to v0.20.112

### 2026-12-07

- **PR #640**: chore(loom): resync installed Loom to v0.20.108
- **PR #639**: chore(loom): resync installed Loom to v0.20.103
- **Issue #634** (closed): DR-0033 pre-adoption campaigns: kickback reruns on both widths, N=200 offset on the 8 um pair
- **PR #638**: feat: decision-qualified kickback on both pair widths and 8 um offset
- **Issue #633** (closed): make_noise_record.py grades delta rows against "failed" but klt writes "fail": a failing noise measurement records as a passing point
- **PR #637**: chore(loom): resync installed Loom to v0.20.101

### 2026-12-06

- **Issue #625** (closed): Consolidate the klt-sim submit flag block (--retry-refused/--retry-wait/--force) repeated across campaign drivers
- **Issue #628** (closed): Share the append-only report writer across five PEX generators
- **Issue #629** (closed): Share PEX envelope validation for Row 4a kickback and Row 5b power
- **PR #635**: fix(pex): grade a failed transient-noise delta row as fail so a failing point no longer records as passed
- **PR #631**: sim(pex): bring the offset Monte Carlo grid to one client: the 11 development-client points re-measured with released klt 0.9.2
- **PR #632**: refactor(pex): share envelope validation for Row 4a and Row 5b
- **PR #630**: refactor(pex): share one report pair writer across five generators
- **PR #623**: chore(loom): resync installed Loom to v0.20.95
- **PR #627**: sim(pex): state DR-0002 Row 5b on the extracted netlist by the full-cycle power instrument
- **PR #626**: refactor: one cli.add_submit_args for campaign driver submit flags
- **PR #624**: sim(pex): state DR-0002 Row 4a on the extracted netlist by the direct Q_kick instrument
- **PR #622**: sim(pex): state DR-0002 Rows 1, 2, 4 and 5 on the extracted netlist
- **PR #621**: sim(pex): cite one 45-corner klt pex grid report for item 7, made via released klt 0.9.2 on batch
- **PR #620**: sim(pex): record the extracted transient-noise MC grid, 45 of 45 points at one job per side via released klt 0.9.2

### 2026-12-05

- **PR #619**: sim(pex): record the remaining extracted offset MC grid, 45 of 45 points at 60/60 via released klt 0.9.2 batch
- **PR #618**: chore(loom): resync installed Loom to v0.20.92

### 2026-12-04

- **PR #617**: Install Repo Skills 0.27.8
- **PR #616**: chore(loom): resync installed Loom to v0.20.87
- **PR #614**: chore(loom): resync installed Loom to v0.20.84

### 2026-12-03

- **Issue #612** (closed): Move the sizesweep unittest entry point below all test classes
- **PR #613**: test: move test_sizesweep main guard below the last test class
- **PR #610**: feat: stage and grade continuous common-mode qualification sweeps
- **Issue #160** (closed): Draft decision record: input common-mode range row for the ratified spec
- **PR #606**: chore(loom): resync installed Loom to v0.20.69

### 2026-12-02

- **Issue #602** (closed): Reuse replayed search state when planning a memory round
- **PR #605**: perf: reuse the replayed search when planning memory rounds
- **Issue #601** (closed): Remove ignored CLI flags, unused parameters, and duplicated job submission in memory runner
- **PR #604**: refactor: simplify memory runner options, params, and job submission
- **PR #596**: refactor: simplify edge campaign options and reuse the chi-square quantile
- **PR #594**: fix: validate klt manifests with the CI checker's schema before install
- **Issue #595** (closed): Remove dead code, ignored retry flags, and repeated edge subparser boilerplate in edge_offset
- **Issue #591** (closed): Share manifest validation so the evidence writer rejects duplicate entries

### 2026-12-01

- **PR #575**: chore(loom): resync installed Loom to v0.20.59
- **Issue #584** (closed): Refresh the #166 DR-0004 evidence permalinks to the merged SHA
- **Issue #581** (closed): Consolidate the three --report-name study-report pair writers and CLI wrappers
- **PR #582**: refactor(sim): consolidate study-report pair writers and CLI wrappers
- **Issue #578** (closed): Recheck nominal kickback stimulus at the SF cold corner for DR-0004
- **PR #579**: sim: recheck the SF cold-corner nominal kickback stimulus
- **Issue #577** (closed): Qualify DR-0004 edge offset with matched-seed replay and per-edge yield reports
- **PR #583**: sim: replay the #89 supplement and run both DR-0004 band edges at N = 200 with yield reports and 3sigma bounds

### 2026-11-30

- **Issue #480** (closed): Row 2 noise, Phase 3: drafting-only decision record for the design direction (follows #477 and Phase 2)
- **PR #570**: docs: draft DR-0034 Row 2 noise design-direction record (unratified)
- **PR #572**: chore: resync installed Loom surfaces

### 2026-11-26

- **Issue #479** (closed): Row 2 noise, Phase 2: publish the combined comparison against the 8 µm input-pair baseline
- **PR #569**: docs: add Phase 2 noise comparison report against the 8 µm baseline
- **Issue #564** (closed): Offset supplement report aborts on a corrupt-deflate .gz envelope (zlib.error escapes _supplement_envelope)
- **PR #565**: fix: report corrupt-deflate gz envelopes as unreadable in offset supplement report
- **Issue #563** (closed): Row 2 report aborts on a corrupt-deflate .gz envelope (zlib.error escapes validate_config)
- **PR #566**: fix: report corrupt-deflate gzip envelopes as unreadable instead of aborting
- **Issue #560** (closed): Remove redundant envelope reads during optional full-noise discovery
- **PR #561**: fix: discover optional noise configs by presence, not envelope reads
- **Issue #558** (closed): Share invocation digest checks between campaign grading and timestep smoke runs
- **PR #559**: refactor: share the invocation digest loop between grader and smoke
- **Issue #497** (closed): Measure the integration-node capacitance tradeoff between Row 2 noise and Row 3c delay
- **PR #504**: sim: integration-node capacitance study, negative result (issue #497)
- **Issue #555** (closed): Reuse draw identity checks in offset supplement pairing
- **PR #557**: fix: enforce draw identity in offset supplement pairing

### 2026-11-23

- **Issue #549** (closed): Remove six token-shadowed zero-reference definitions in sim/kltsim and sim/comparator-pex
- **PR #550**: refactor: remove six zero-reference definitions from sim modules
- **Issue #546** (closed): Consolidate nine derived-report publish epilogues onto cli.publish_report_pair
- **PR #548**: refactor(sim): consolidate derived-report publish epilogues onto cli.publish_report_pair
- **Issue #487** (closed): test_item5_spec_rows: pinned-klt skip guard uses a substring match, so a 0.9.2.dev build passes as the pin
- **PR #492**: fix: require exact klt version match to run item 5 spec-row tests
- **PR #545**: refactor: drop test-only write_*_inputs wrappers, move kickback build onto commit_build
- **Issue #543** (closed): Remove test-only write_*_inputs wrappers in kltsim; finish commit_build move for kickback driver
- **PR #541**: test: pin run_decision_cm_band build: fresh, idempotent, conflict
- **PR #539**: fix: share one commit_build helper across six build commands
- **PR #536**: fix: keep null-valued original cards from certifying probe equality in kickback_cmband
- **PR #534**: fix: exclude null-valued pairs from values_compared in cmdecision and kickback reproduction checks
- **PR #520**: refactor: route kickback CM-band comparisons through artifacts.publish
- **Issue #540** (closed): Add a cmd_build test class for sim/run_decision_cm_band.py (the one build call site with no automated test)
- **Issue #538** (closed): Consolidate six campaign/series build commit-and-print epilogues onto cli.commit_build
- **Issue #535** (closed): probe_compare: equals_165_on_original_cards counts null/null pairs as equal (latent sibling of #532)
- **Issue #532** (closed): Sibling values_compared paths still count null-vs-null pairs as compared values (kickback, cmdecision)
- **Issue #519** (closed): Route kickback CM-band comparison writers through artifacts.publish

### 2026-11-22

- **PR #530**: fix: count only measured pairs as compared values in the memory determinism repeat
- **Issue #525** (closed): Determinism repeat counts null-vs-null measurement pairs as compared values
- **PR #531**: fix: drop kickback_cmband's duplicate non-directory preflight
- **PR #528**: fix: publish supplement-report pair append-only
- **PR #526**: fix: preflight non-directory destination dirs in artifacts commit/check
- **PR #524**: fix: kickback commit_inputs refuses non-directory destination dirs
- **PR #522**: chore: ignore daemon-owned .loom/account-ranking.* dispatch state
- **PR #517**: refactor: route CM-band campaign input writers through build.commit_inputs append-only
- **PR #514**: refactor: route kickback CM-band input writers through artifacts.commit
- **PR #500**: refactor: drive netlist regeneration through pinned klt netlist, not raw xschem
- **PR #499**: fix: report insufficient evidence for empty determinism-repeat rounds
- **Issue #527** (closed): kickback_cmband._non_directory_ancestors is now redundant with the artifacts preflight
- **Issue #523** (closed): build.commit_inputs: campaign dir existing as a regular file raises a bare FileExistsError, not BuildError
- **Issue #521** (closed): gitignore: daemon-owned .loom/account-ranking.* trips check-main-clean for every builder
- **Issue #518** (closed): Route cmd_supplement_report's derived report pair through artifacts.publish
- **Issue #516** (closed): Route remaining CM-band input writers in cmband and cmdecision through build.commit_inputs
- **Issue #515** (closed): kickback_cmband.commit_inputs: out_dir existing as a regular file raises a bare FileExistsError, not KickbackCmBandError
- **Issue #513** (closed): Replace duplicated append-only input writers in kickback_cmband with artifacts.commit
- **Issue #495** (closed): Remove the empty-measurement fallback from the memory determinism repeat
- **Issue #489** (closed): Replace raw xschem call in design/netlist.py with klt netlist
- **PR #509**: refactor: source the transient-noise injected density from one constant
- **Issue #506** (closed): Source the 36.27 nV/√Hz bench injection from one place instead of per-module literals
- **PR #510**: fix: hash supplement envelopes from the bytes used to parse them
- **Issue #508** (closed): Hash offset supplement envelopes from the bytes used to parse them

### 2026-11-21

- **PR #501**: sim: measure matched PMOS load widths for Row 2 density and bench noise
- **Issue #498** (closed): Measure how matched PMOS load widths change input-referred density and Row 2 noise
- **PR #505**: fix: repair dangling issue-92-bias MC manifest link in corner-verification README
- **Issue #502** (closed): Broken relative link to the issue-92-bias MC manifest in sim/klt-corner-verification/README.md
- **PR #494**: docs: measure per-corner front-end density and complete the Row 2 factor split
- **PR #491**: sim: replace the unusable manual dpkg-deb recipe in build-osdi.sh with install-and-rerun
- **Issue #477** (closed): Row 2 noise: split the front-end term (density vs decision bandwidth), then a bounded three-candidate design study and a drafting-only decision record
- **Issue #488** (closed): Remove the unusable manual dpkg-deb fallback from the OSDI build diagnostic
- **PR #485**: signoff: declare item 5 spec_rows and cite per-row envelopes with gaps for ungradeable rows
- **Issue #478** (closed): Item 5: declare the DR-0002 row set under spec_rows and cite each row's envelope, replacing the single-envelope citation

### 2026-11-20

- **PR #486**: docs: characterize Row 2 decision bandwidth and prepare candidate noise measurements
- **PR #484**: fix: write sizesweep JSON and Markdown as one preflighted append-only pair
- **Issue #483** (closed): Remove the per-file sizesweep writer and preflight the report pair

### 2026-11-18

- **PR #473**: ci: report the append-only sim evidence gate on merge_group commits (merge queue readiness)

### 2026-11-17

- **PR #464**: chore(loom): resync installed Loom to v0.19.1306

### 2026-11-16

- **PR #459**: chore(loom): resync installed Loom to v0.19.1302

### 2026-11-15

- **PR #455**: fix: report Row 5a in the sizesweep finalist roll-up
- **PR #456**: refactor: share one chain-loading loop between the declared-contract loaders
- **PR #454**: fix(sim): make_delta_table reads the derived extract shape (rows[]) beside klt's delta[]
- **PR #450**: chore: remove dead repo-root package.json stub
- **PR #448**: ibsweep: grade swept-bias campaigns against the declared BIAS_PROBES superset
- **Issue #447** (closed): sizesweep finalist roll-up cannot report Row 5a, hiding a PASS->INCOMPLETE regression
- **Issue #452** (closed): No guard keeps the three copies of grade.load_campaign's chain-loading loop in sync (grade / declared_n / bias_probes)
- **Issue #445** (closed): make_delta_table.py cannot read the batch envelope shape (rows[] vs delta[]), the last gap before a 45-corner grid table renders
- **Issue #428** (closed): Remove the repo-root package.json stub: its last script invokes a Loom script deleted in v0.19.1244
- **Issue #440** (closed): --check regeneration drift: six committed report pairs no longer reproduce byte-identically on main
- **PR #449**: pin: move klayout-tools 0.9.1 -> 0.9.2, re-freeze layout evidence
- **Issue #438** (closed): Decide whether to chase the klayout-tools 0.9.2 pin (0.9.1 landed in #430 as the measured candidate)
- **PR #433**: refactor: route the kickback driver's smoke and probe submits through kcli
- **PR #443**: sim: probe the Row 4b band-edge kickback rejects with a forced DC operating point
- **PR #446**: sim: close the #92 bias/latch study -- Rows 3c/4a recoverable, Row 2 unclosed at 1.096 mV
- **PR #441**: refactor: factor the --report-dir citation preamble into one resolve_report_dir helper
- **PR #442**: refactor(sim): share the memory bench's round probe-index rule in round_mult
- **PR #444**: fix: canonicalise klt's params-supply corner ids in make_delta_table
- **PR #437**: refactor: wire REPEAT_POINT into its seven re-spelled readers, byte-identical
- **PR #434**: refactor(layout/tests): single-source the klayout stand-in module loader
- **PR #430**: build: move the klt pin from 0.8.0 to PyPI release 0.9.1
- **PR #436**: ci: drop four dead sparse-checkout patterns, add cone minimality guard
- **PR #439**: docs: state item 7 post-layout evidence as of 2026-11-14
- **Issue #431** (closed): Adopt the shared klt-sim smoke runner and retry wrapper in run_kickback_cm_band.py: two copies the Oct-17 sharing refactor missed
- **Issue #415** (closed): Probe the two Row 4b band-edge kickback rejects with a forced DC operating point
- **Issue #92** (closed): Joint input-pair sizing study to close the failing Target rows (Row 4 Q_kick, Row 2 noise)
- **Issue #423** (closed): Factor the --report-dir citation preamble into one helper beside _cite_note
- **Issue #422** (closed): Share the round probe-index rule in sim/kltsim/memory.py: one expression written six times
- **Issue #424** (closed): make_delta_table.py cannot canonicalise the corner ids klt emits for a corners.params supply axis, so every delay row reads ungraded
- **Issue #426** (closed): Decide `REPEAT_POINT` in sim/run_memory.py: wire into cmd_repeat, or drop
- **Issue #432** (closed): Dedupe the klayout stand-in module loader duplicated across layout/tests/test_erc_tool.py and test_pdk_drc.py
- **Issue #416** (closed): Bump the klayout-tools pin from 0.8.0 to the release the batch runner accepts
- **Issue #429** (closed): Remove five redundant CI sparse-checkout patterns, and guard cone minimality
- **Issue #418** (closed): Update the item 7 narrative in manifests/README.md to the current post-layout evidence

### 2026-11-14

- **PR #425**: feat(pex): measure the three ss / 125 C extracted regeneration corners
- **PR #427**: refactor: call build.py's sha256 helpers instead of module-local copies
- **PR #421**: refactor: delete eight unreferenced module-level definitions
- **PR #414**: docs: roadmap as of 2026-11-13
- **Issue #417** (closed): Measure the three unmeasured extracted regeneration corners (ss / 125 C)
- **Issue #420** (closed): Remove seven unreferenced module-level constants (none is a hashed report input)
- **Issue #419** (closed): Consolidate the triplicated sha256 helpers in sim/kltsim onto build.py

### 2026-11-10

- **PR #411**: chore: remove one-off scripts/diagnostics reproduction package
- **Issue #336** (closed): Remove scripts/diagnostics: completed #188 upstream-handoff package (~506 LOC)

### 2026-11-08

- **PR #407**: sim: probe the two Row 4b band-edge kickback rejects as a labelled supplement
- **Issue #405** (closed): Probe the two Row 4b band-edge kickback rejects (DR-0004 gate)

### 2026-11-05

- **PR #403**: sim: complete max-step supplement with vcm-p050 populations 60/60
- **PR #402**: sim: record partial max-step supplement re-run (4 of 6 populations 60/60)
- **Issue #89** (closed): sim: complete the two vcm-m050 CM-band offset points that abort (timestep too small) with a uniform tighter max step

### 2026-11-03

- **PR #400**: sim(pex): record failed extracted offset MC at tt/-40C/1.32V, extracted side lost
- **PR #399**: sim(pex): record extracted whole-latch offset MC, 48 of 60 samples at tt/125C/1.32V via batch
- **PR #398**: sim(pex): record extracted offset MC at tt/125C/1.08V, 57 of 60 samples via batch
- **PR #397**: sim(pex): record extracted offset MC at tt/-40C/1.08V, 57 of 60 samples via batch
- **PR #396**: sim(pex): record extracted offset MC at sf/-40C/1.20V, 57 of 60 samples via batch
- **PR #395**: sim(pex): record extracted offset MC at sf/125C/1.20V, 57 of 60 samples via batch
- **PR #394**: sim(pex): record extracted offset MC, 60 of 60 samples at fs/-40C/1.20V via batch

### 2026-11-02

- **PR #392**: sim(pex): record extracted offset MC at fs/125C/1.20V, 60 of 60 samples via batch

### 2026-11-01

- **PR #389**: sim(pex): record extracted whole-latch noise MC, 80 of 80 trials at ff/27C/1.32V via batch
- **PR #388**: sim(pex): record extracted whole-latch offset MC at ff/27C/1.32V (60/60) via batch
- **PR #387**: sim(pex): extracted whole-latch MC at ss/27C/1.08V (offset 60/60, noise 76/80) via batch
- **PR #386**: sim(pex): add per-point roll-up of recorded extracted Monte Carlo results
- **PR #385**: sim(pex): record extracted whole-latch noise MC at ss/-40C/1.08V, 80 of 80 trials via batch
- **PR #384**: sim(pex): record extracted whole-latch offset MC, 60 of 60 samples at ss/-40C/1.08V via batch
- **PR #383**: sim(pex): record extracted whole-latch noise MC at ff/125C/1.32V, 77 of 80 trials
- **PR #382**: sim(pex): record extracted offset MC at ff/125C/1.32V, 45 of 60 samples via batch
- **PR #380**: sim(pex): record extracted whole-latch noise MC at tt/-40C/1.20V, 80 of 80 trials via batch
- **PR #379**: sim(pex): record extracted whole-latch offset MC at tt/-40C/1.20V, 60 of 60 samples
- **PR #378**: sim(pex): record extracted whole-latch noise MC at tt/125C/1.20V, 77 of 80 trials via batch
- **PR #376**: sim(pex): record extracted whole-latch offset MC at tt/125C/1.20V, 60 of 60 samples via batch
- **PR #375**: sim(pex): record extracted whole-latch noise MC, 78 of 80 trials at tt/27C/1.08V
- **PR #374**: sim(pex): record extracted whole-latch offset MC at tt/27C/1.08V, 57 of 60 samples via batch
- **PR #372**: sim(pex): record extracted whole-latch noise MC at tt/27C/1.32V, 77 of 80 trials (Part of #61)

### 2026-10-31

- **PR #371**: sim(pex): record extracted whole-latch offset MC, N=60 at tt/27C/1.32V via sharded batch
- **PR #370**: sim(pex): record extracted whole-latch transient-noise MC at fs/27C/1.20V, 77 of 80 trials (Part of #61)
- **PR #369**: sim(pex): record extracted whole-latch offset MC at fs/27C/1.20V, 57 of 60 compared (Part of #61)
- **PR #368**: sim(pex): record extracted whole-latch transient-noise MC, N=80 at sf/27C/1.20V
- **PR #367**: sim(pex): record extracted whole-latch offset MC, N=60 at sf/27C/1.20V via sharded batch
- **PR #366**: sim(pex): record failed extracted offset MC attempt at sf/27C/1.20V (extracted side lost)
- **PR #365**: sim(pex): record extracted whole-latch noise MC, N=80 at ff/-40C/1.32V via sharded batch
- **PR #364**: sim(pex): record extracted offset MC at ff/-40C/1.32V, 57 of 60 samples (Part of #61)
- **PR #363**: sim(pex): record extracted whole-latch transient-noise MC, N=80 at ss/125C/1.08V via sharded batch
- **PR #362**: sim(pex): record extracted whole-latch offset MC, N=60 at ss/125C/1.08V via sharded batch
- **PR #361**: sim(pex): record extracted whole-latch transient-noise MC, N=80 at tt/27C/1.20V via batch
- **PR #360**: refactor(sim): reuse cmband's CM-band Condition grid in kickback_cmband
- **PR #359**: sim(pex): record extracted whole-latch offset MC at nominal point, N=60 via batch
- **PR #358**: sim(pex): express whole-latch MC requests and probe them on the batch fleet
- **PR #357**: sim(pex): record extracted 45-corner kickback grid via sharded batch
- **PR #355**: sim(pex): record sharded 45-corner extracted regeneration grid, 42 of 45 corners
- **Issue #356** (closed): Remove duplicated CM-band Condition table from kickback_cmband: reuse cmband's

### 2026-10-30

- **PR #353**: refactor(sim): reuse kcli._submit_with_retry in kickback and memory runners
- **PR #352**: sim(pex): record 3-unit extracted batch sample with td_c post-layout error
- **PR #350**: sim(pex): record failed 45-unit extracted regeneration batch job
- **PR #349**: refactor(scripts): share git()/resolve_tree() across evidence checkers
- **PR #348**: refactor(sim): share CM-band source-line rewrite across bench modules
- **PR #347**: sim(pex): record stalled 45-unit extracted regeneration batch job
- **PR #345**: sim(pex): size regeneration request timeout from measured unit runtime
- **PR #343**: docs(sim): record failed full regeneration PVT batch job and refused split
- **PR #342**: fix(sim): emit pex PVT supply as corners.params and record passing batch probe
- **Issue #351** (closed): Dedupe _submit_with_retry: remove two copies of kcli._submit_with_retry
- **Issue #346** (closed): Simplify: dedupe git()/resolve_tree() across three CI check scripts
- **Issue #344** (closed): Consolidate duplicated CM-band apply_transform across cmband, cmdecision, kickback_cmband


# sg13g2-comparator — agent instructions

Open-source canary block: a dynamic latched comparator on ihp sg13g2,
on IHP SG13G2, IHP's open-source 130 nm SiGe BiCMOS PDK, designed and verified by AI agents.

- **PDK**: IHP SG13G2 (https://github.com/IHP-GmbH/IHP-Open-PDK). Open-source flow: xschem + ngspice for
  design/sim, klayout-tools (`klt`) for layout work.
- **New block on this PDK; the topology is textbook.** StrongARM latch plus
  optional continuous-time preamp. Start from the literature (Razavi's
  StrongARM tutorial is canonical) and the PDK models, not from the SAR
  canaries' embedded comparators.
- **Offset claims state their statistical basis.** Monte-Carlo over shipped
  mismatch models when the PDK provides them; otherwise a labelled
  sensitivity fallback. Never present a single-corner offset as a sigma.
- **Metastability is a first-class spec row**: decision time vs overdrive,
  and the input-referred noise floor from transient-noise runs with seeds
  and run counts committed.
- **Kickback is measured**, not assumed: the bench drives realistic source
  impedances and records disturbance at the inputs.
- **Friction protocol (the canary's job)**: every time klayout-tools is
  awkward, missing a capability, or wrong for what you need, file an issue at
  `2AMLogic/klayout-tools` describing the tool gap generically — that tracker
  is scoped to the tool, so keep design-specific detail out of it and
  describe the gap, not the design.
- **Verification is the product**: no claim without a testbench; PVT corners
  on every recorded result; `sim/` results are append-only evidence.
  Before requesting review, run `python3 scripts/check_evidence_size.py --tree
  HEAD` on the final committed candidate (exit 0 = within budget, 1 = violation
  or invalid budget, 2 = measurement error) and put the tested SHA, exit status
  and measured size in the PR. Any HEAD change (amend, rebase, new commit)
  needs a fresh run. A failure goes to the decision-record/authorization policy
  in `sim/README.md` "Evidence size budget"; it grants no exception. If Python
  is unavailable, say local validation is unavailable and cite the successful
  `append-only-evidence` CI result for that exact commit; a skipped check is
  never success.
- Spec changes go through `spec/` with a decision record; agents do not
  relax the ratified spec to make results pass.

## Direction

Where this project is going, and what is next, is in [`ROADMAP.md`](ROADMAP.md).
Read it before proposing or planning work. `WORK_PLAN.md` is a generated
snapshot of the tracker, not direction.

<!-- BEGIN LOOM ORCHESTRATION -->
This repository uses [Loom](https://github.com/rjwalters/loom) for AI-powered development orchestration — see the Loom repository for the full guide (roles, labels, worktrees, configuration). When installed, Loom also writes a locally-substituted copy of that guide to `.loom/CLAUDE.md`.
<!-- END LOOM ORCHESTRATION -->

<!-- BEGIN REPO-SKILLS -->
This repository has [Repo Skills](https://github.com/2AMLogic/repo) v0.29.20 installed —
general repository hygiene and environment commands invoked as `/repo:<command>`. Run
`/repo:help` for the command list, or see `.claude/skills/repo/SKILL.md` for the full
guide. Hygiene commands apply safe, reversible fixes by default and report each
change; run with `--ask` to review first, and `--prune` to allow irreversible
removals. Managed by `install.sh` — edit outside the markers only.
<!-- END REPO-SKILLS -->

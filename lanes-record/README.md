# Claude 85437152 agent lanes of 2026-11-12: how to read this record and continue from it

This folder is a continuous record of Claude's agent lanes. It is NOT a handover: the user decided on 2026-11-12
(readme-answers NO-HANDOVER-NOW-20261112) that Claude keeps every lane and lease until he says otherwise. It exists so
that whoever continues later (Claude after a stop, or Codex when the user says so) starts at the exact stopping point
and repeats nothing.

## What is here

- `LANES_STATE.md`: readable state, refreshed about every 3 minutes while Claude's session runs. Per lane: the lane
  branch and its head, every slice branch on origin, every agent with its verdict, the worktree of every agent that was
  running or cut off (unfinished, uncommitted work can only be there), review findings, and the planner's list of what
  is left with its blockers.
- `LANES_STATE.json`: the same, machine-readable.
- `results/<lane>.json`: the FULL result of every finished agent, by label (plans with their slices, build summaries
  with host test lines and pre-gate verdicts, review findings, integrate results). The original journals are local
  files of the laptop (path in LANES_STATE.json, field journal_local); these copies travel with the cache mirror.
- The tools, also kept in `_wf/claude-85437152/lanes-20261112/`: `lanes_state.py` (writes this record),
  `lane_status.py` (one line per lane), `gen_switch.py` (continues every lane from its recorded results),
  `phase_loop.fable-original.js` (the lane workflow), `lanes_args.json` (the 14 lane definitions),
  `lanes_tasks.txt` (lane name, task id, workflow run id).

## The lanes

- Phases 7 to 20: one lane each, user decision PARALLEL-PHASES-7-20-20261112. Each lane loops: a planner picks up to 4
  slices with disjoint files; each slice is built in its own worktree on `claude/pNN-<slug>-r<round><letter>`, reviewed
  by an independent agent, fixed and re-reviewed when needed; an integrator merges the CLEAN slices into
  `claude/pNN-lane` with ordinary merges. A lane ends when its planner finds nothing buildable (it then lists every
  blocker) or after two rounds without a merge.
- Phase 5 PRIMARY effect receiver (Root releases of 2026-11-12 10:18 and 11:08 UTC): `primary-build` (stage 1, branch
  `claude/p5-primary-receiver` from f82a4948), `primary-stage2` (design on 04e44aca) and `protection-abi` (the actor /
  Source ABI and startup ordering Root asked for). The first design and its two reviews are in
  `../p5-primary-receiver/DESIGN_WORKFLOW_RESULT.json`; Root's messages about this piece are in
  `../p5-primary-receiver/ROOT_MESSAGES_NOTES.md`.

## What the record means

- A slice is reviewed only where its lane shows a review (or re-review) verdict CLEAN and an integrate entry lists its
  branch as merged. Any other slice branch is work in progress to review, not to trust.
- Evidence level everywhere: the pre-gate static part only. Windows host test runs that agents made before the
  18:10 UTC restart are UNQUALIFIED and never cited (AGENTS lesson 82, readme-answers NO-WINDOWS-TESTS-20261112); since
  the restart every lane test is UNRUN-PENDING-LINUX until a Linux Docker leg or a router leg runs it. No Docker x86
  leg, no native run, no PR, nothing merged to main. Phase acceptance needs the project's gates and the phases it depends on (5 and 6 first).
- No lane edited shared infrastructure (scripts/linux_gate.py, tests/conftest.py, tests/support, the safe-box MANIFEST,
  AGENTS, HANDOFF, docs/spec, pyproject, deps), a file changed on another owner's open branch, or a Phase 5/6 runtime
  file outside the PRIMARY receiver leases.

## Continuing a lane from its stopping point

1. Refresh the record: `C:/Python314/python.exe -I lanes_state.py <workflows dir> lanes_tasks.txt <this folder>`.
2. Measured on 2026-11-12 (resume-cache-probe): the workflow resume cache is a PREFIX (after the first changed call
   every later agent call runs again, even an unchanged one) and the model is part of the cache key. So a lane is never
   continued by "resume" after a model change or a cut-off. Use
   `C:/Python314/python.exe -I gen_switch.py <workflows dir> lanes_tasks.txt lanes_args.json <out dir> <model>`:
   it writes one self-contained workflow script per lane that embeds every finished agent's result by label, runs only
   the unfinished labels, and tells the successor of a cut-off agent where the predecessor's worktree is.
3. Without the workflow tool: for each lane read `LANES_STATE.md`, take the CLEAN merged work from `claude/pNN-lane`,
   review the unmerged slice branches, look into the listed worktrees for unfinished work, and continue with the
   planner's `remaining` list in `results/<lane>.json` (label `plan:pNN:r<round>`).

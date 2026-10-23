---
name: pr-workflow
description: Since 2026-10-23 the user wants new work reviewed through GitHub pull requests; where the open PR is and how Claude/Codex continue it
metadata:
  node_type: memory
  type: project
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-10-22T22:36:09.371Z
---

2026-10-23: the user asked (three times, app button "Create PR") for a pull request of the
session's work. GitHub CLI 2.103.0 is installed (`C:\Program Files\GitHub CLI\gh.exe`, not on old
terminals' PATH) and the user signed in himself (`gh auth login`, account prositesa).

Rule since then: new work goes to the session branch and a PR into main; main is NOT
fast-forwarded past the work until the user merges the PR. Batches that were already GREEN before
the rule (R11 batch 1, gate P4-R11-B1) are on main.

Open PR (check it, do not assume it is still open): https://github.com/prositesa/crypto/pull/4,
branch `claude/project-status-remaining-dd262f`, "R11 batch 2". Any assistant (Claude, Codex or
Kimi Code — Kimi joined the balance 2026-10-23) continuing R11 works ON THAT BRANCH (fetch it; it is pushed), pushes to it so the PR updates,
and records each step in docs/HANDOFF.md on the branch AND a one-line pointer on main. The exact
next step is in HANDOFF "Now". Merge only after the batch's whole gate is GREEN and ledger-exact,
and only when the user says so.

**Why:** he wants to review the work on GitHub before it reaches main.
**How to apply:** check `gh pr list --repo prositesa/crypto --state open` at session start; if a
PR is open for the current task, continue its branch instead of committing to main. See
[[continue-without-asking]] and [[codex-claude-cross-memory]].


2026-10-24, Codex 01a16a93-42c6-70e2-b1fe-e906acd06b6e accepted Claude 85437152's stopped
handover. The SAME PR #4 branch is now checked out in the ORIGINAL C:/Users/NSDAA/CRYPTO;
the old .claude/worktrees/project-status-remaining-dd262f checkout is detached, preserved,
and must not be edited as an active lane. Its84 uncommitted source/test files were archived,
hashed and restored byte-exact into the canonical checkout. Evidence:
.cache/continuation-20261024/{recovery,restore,evidence-map}.json.

PR #4 remains OPEN/unmerged; title now explicitly says final verification pending.
Published source checkpoints: KR4 598201443, MV14c 1cdbe35b6, MV7/public-bracket provenance
14d760171; current handoff claim4c245aed. The previous full gate on26e5f6157 ended RED:
layout saw the old launcher's stray gate-run.log, and one loopback run had an extra public
reconnect. All1110 tracked snapshot files were independently matched to that commit;
original raw RED preserved in .cache/continuation-20261024/r11-original-final-red.
The failed-only Linux diagnostic passed2; this is not whole acceptance. Existing successful
work/mutation evidence was reused; no blanket redo. Current-source focused results and open
Linux/ARM debt are in HANDOFF. R12 check/architecture/public native composition and the
loopback diagnosis are continuing in claimed disjoint files. Read HANDOFF's newest Now first;
do not recreate completed adapters or claims, do not merge to main without the user.


2026-10-24, latest user override: parallel task BRANCHES, like Claude, explicitly requested.
AGENTS section3/readme-answers2026-10-24 supersede earlier single-checkout continuation only
for claimed isolated tasks. Original CRYPTO still owns coordination/cache/sync/shared memory.
Current canonical PR4 remains claude/project-status-remaining-dd262f; uncommitted R12 command
and preview work remains IN PLACE there. Temporary review copies are under original
.claude/worktrees/codex-{kr1-risk,mv8-public,kr5-book}, NOT a second memory or canonical project.
Branches codex/kr1-risk-recovery, codex/mv8-public-read, codex/kr5-book-sync are all published.
KR5 draft PR5 is open into main and depends on PR4, which the user merges first. No main merge.
KR5 focused174 Windows+174Linux B,3mutants killed, independent source review passed; full gate,
ARM and missing original46960raw messages remain OPEN. Public extraction b043d54b6 has47Linux
focused passes. KR1 saved partial is recovered and extended (915614ab6/68bdaa5a7);20mutants
killed,545additional tests; root found typed branch-alias escape in SET-1 and requested fix
BEFORE its full gate. MV8 has active implementation, own finite128tier capacity, focused
REST/WS tests and4mutation kills; final review/Linux pending. R12 actual native calibration
is still RED from fixture data/alignment, not accepted; original failures retained.
The2old cache/.git memo entries were archived/removed locally under sync lock; worktrees moved
intact out of mirrored cache. Normal sync then EXIT0, no guard/filter/history weakening,
no allow-deletions. Read newest HANDOFF Now before taking over; don't recreate successful work.

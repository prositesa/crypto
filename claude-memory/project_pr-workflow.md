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

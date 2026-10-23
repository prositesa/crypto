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

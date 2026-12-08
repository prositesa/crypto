---
name: mybot-handover
description: "2026-12-05: Codex stopped and Claude owns every mybot phase, one agent per phase, until each is fully complete"
metadata:
  type: project
---

On 2026-12-05 the user stopped Codex and gave all mybot phases to Claude: one agent per phase, carried to complete (not partial). Handoffs: `C:\Users\NSDAA\mybot\COORDINATION.md` top lines name each phase's handoff file; mine is `CLAUDE_HANDOFF.md` on main.

**Why:** a later session must not wait for Codex or treat a phase as foreign-owned.

**How to apply:** continue unfinished phases from those handoffs and the PHASES.md rows. Related: [[mybot-coordination]]

User 2026-12-05 asked why the files on the PC were stale: keep `C:\Users\NSDAA\mybot` (detached HEAD) on `origin/main` after every merge: `git fetch` then `git checkout --detach origin/main`, never touching the local `COORDINATION.md` lines (back it up first; no reset, no commit there).

Progress percent (user 2026-12-05): report whole-project and per-phase completion with each advance; a weighted item counts only when completely finished (original-depth, wired, tried), partial = 0. Baseline 2026-12-05 at 794107a: 32/261 FEATURES rows marked done = 12% (equal weights, not yet audited).
User format (2026-12-05): give only the one line, e.g. 'نسبة المشروع: ٦٪ (١٦ بند منتهي من ٢٦٤)', no per-phase table. Add every new user requirement as a FEATURES row so the total includes it.
User 2026-12-05 (again): do not ask him questions; decide what he would want from his earlier decisions, do it and report. Only his own acts (keys, sign-ins, real-money switch, router commands, downloads a rule requires his yes for) are mentioned, not asked.
User 2026-12-05: phase workers must not stop to wait for another phase's test; tests run in parallel (mybot-build\qa-run.sh, 4 slots).

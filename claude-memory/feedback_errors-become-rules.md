---
name: feedback_errors-become-rules
description: "Every defect class found (gate, review, router, cleanup) gets one short rule in AGENTS.md section 4 in the same commit as its fix, so no assistant repeats it"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-07T05:54:29.531Z
---

When I or Codex find a class of error (a RED gate cause, a review finding, a router-only failure, a cleanup slip), write one short rule for it in AGENTS.md section 4 ("Lessons" list after the three test-authoring mistakes) in the same commit as the fix, and tell Codex in HANDOFF. Read that list at session start before writing tests or running gates.

**Why:** 2026-11-07 the user said «هاذي المشاكل والأخطاء اللي تكتشفونها تعلموها عشان ماتعيدونها» after a day of avoidable REDs (1 s functional deadline, sleep(0) spin starving a thread on arm64, a nested subprocess hang, guessed fixes before diagnosis, full gates too slow under load). Recorded in readme-answers 2026-11-07; first list is AGENTS.md section 4 items (4)-(11).

**How to apply:** fix → add the rule → commit both together. Diagnose with evidence (stack dumps, timings on the failing platform) before changing code; never stack guesses. Related: [[feedback_fix-dont-just-record]], [[feedback_docker-slot-share]].

**Added 2026-11-07 evening (user, binding until phase 20):** before any merge-supporting gate run `_wf/claude-85437152/pregate.py <worktree>` and the focused leg it prints (GREEN with a receipt); never guess a fix («ممنوع التخمين»): measure the cause first and state it; follow the parallel-work law in AGENTS.md section 4 (one writer per file, the changer runs every owner's affected tests, trains only, notices before shared-infrastructure changes, full gates run alone).

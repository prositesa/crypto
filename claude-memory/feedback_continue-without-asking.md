---
name: continue-without-asking
description: The user wants me to keep working through the phases without stopping to ask; take the recommended default and report
metadata:
  node_type: memory
  type: feedback
  originSessionId: 4dacd28e-6ae5-461e-8ef4-26ff2367b9c7
  modified: 2026-10-22T14:03:34.597Z
---

On 2026-10-15 the user said "كمل لاتسالني او توقف" (continue, don't ask me or stop) and then "المراحل كملها" (complete the phases).

On 2026-10-18 the user clarified the shared handoff between Claude, Codex and Gemini:
continue the SAME unfinished work in C:/Users/NSDAA/CRYPTO when the preceding assistant
hits its usage limit. No separate checkout, worktree, branch, task lane or replacement memory.

**Reuse completed work and evidence:** before any work or check, read the existing memory,
HANDOFF and saved results; distinguish completed steps from missing ones. Accept completed
implementation and saved successful checks, and continue from the FIRST unfinished step.
Do not rebuild or retest completed work merely because a different assistant took over.
Repeat a check only after a relevant change, a failure, or a concrete unresolved concern,
and state the reason. Record completed work, result locations and the exact next unfinished
step in the SAME HANDOFF before stopping so the next assistant does not repeat discovery.

**Why:** he was frustrated by repeated confirmation questions while long workflows waited on him; he trusts the recommended defaults.

**How to apply:** chain the work (workflow after workflow, phase after phase) and take the recommended option yourself, recording each decision in docs/spec/readme-answers.md and reporting it briefly afterwards. Local git commits at clean checkpoints are covered. Still stop only for what the safety rules require from him personally: new downloads not yet approved, anything on his router or accounts (he runs those commands), real money / GO LIVE, credentials, and prohibited actions. See [[ai-trader-desktop]].

2026-10-19: user explicitly confirms cloud work is expected to reach GitHub and the laptop
through the existing sync; continue the same project files and same shared memory. Always
record completed/unfinished work, saved results, blockers and exact next step in the existing
HANDOFF before every pause. He explicitly says not to ask him again for routine approvals.

2026-10-22: he objected when Claude re-mapped code that HANDOFF and the existing plan already
described ("everything is on GitHub and local"), and said Claude must do exactly what Codex does:
after EVERY step write in HANDOFF what was finished and the exact next step, then commit and sync.
Start from HANDOFF's NEXT line and the existing plan files; read only the files a step changes.

2026-10-23: Claude and Codex BALANCE the work in parallel without asking him for hand-overs
(«انت وياه تتوازنون مع بعض كافي هالكلام وحتى هو لازم تعلمه هالشي»). Rule in AGENTS.md section 3:
claims on the HANDOFF board; a claim idle 6 hours may be taken over (say so in "Now"); never the
same files at once. He also said "work more in parallel", including other phases.

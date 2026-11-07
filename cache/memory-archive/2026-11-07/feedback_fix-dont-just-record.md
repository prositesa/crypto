---
name: feedback_fix-dont-just-record
description: "The user wants product defects found by hardening/reviews FIXED by the finder, not only written into HANDOFF for another owner"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-05T19:50:42.828Z
---

When an adversary/review finds a product defect, fix it yourself: claim it in HANDOFF, own branch, one independent review, gates, verified merge. Do not stop at "recorded for Codex".

**Why:** 2026-11-05 the user asked «ليش تسجل الاخطاء بس بهاند اوف ليش ماتصلحها» after Claude recorded H4-D1..D7 (Recon) and H2-D1 (e-journal) for Codex instead of fixing them. Recorded in docs/spec/readme-answers.md the same day.

**How to apply:** check open PRs/HANDOFF leases for the defect's files first. Unleased → claim and fix. Leased by another assistant's open branch → work on a separate LATER branch touching only the needed lines, merge after theirs and resolve against it (never edit their branch). Ownership, gates and review rules are not waived. See [[feedback_continue-without-asking]], [[project_pr-workflow]].

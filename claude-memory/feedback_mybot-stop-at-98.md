---
name: mybot-stop-at-98
description: 2026-12-07 for mybot - at 98% of the weekly all-models limit stop everything and sync everything; Codex may continue but the user decides who
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-07T15:45:32.009Z
---

User 2026-12-07: «لما توصل ٩٨٪ من رصيدك وقف كل شي وزامن كل شي لان احتمال كوديكس يكمل — مجرد احتمال سواء هو أو انت، أنا أقرر».

**Why:** Codex might continue the mybot work; he, not me, decides who continues after the stop.
**How to apply:** check get_usage (window "Weekly · all models") on every wake-up. At 98%: stop launching agents, stop running agents/jobs cleanly, push every finished piece, record state in COORDINATION.md (own PR line) and FEATURES/PLAN decisions, save memory, give him one short Arabic message and wait for his decision; do NOT hand over by myself. Supersedes the older CRYPTO-era limit rules ([[feedback_stop-at-2-percent]]) for mybot. At 2026-12-07 usage was 73%, resets 2026-12-10 07:00 UTC.

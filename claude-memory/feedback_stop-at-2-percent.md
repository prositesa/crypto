---
name: feedback_stop-at-2-percent
description: "When the weekly quota has only 2% left, stop all work and hand over to Codex with an exact prompt so it does not repeat checks"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-10-31T04:45:05.345Z
---

User 2026-10-31: «لما يبقى من رصيدك الأسبوعي ٢ بالميه فقط وقف كل شي وسو ورابين وتسليم واضح وضوح الشمس لكوديكس مع برومبت واضح لكوديكس عشان مايعيد الفحوصات».

**Why:** work must not stop mid-way without a precise handover; Codex continues Phase 5 and must reuse every passed check instead of re-running it (quota and time).

**How to apply:** check get_usage after every step; at 98% weekly used: stop launching agents/gates, let nothing half-written stay uncommitted, update the first Now entry of docs/HANDOFF.md, and write a ready-to-paste Codex prompt (in HANDOFF and in the closing message) that lists each PR head, which gates/router runs already PASSED on which exact tree (do not repeat), what failed and why, and the exact next command per PR. Related: [[feedback_lean-agent-use]], [[project_pr-workflow]].

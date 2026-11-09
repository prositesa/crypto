---
name: feedback_stop-at-2-percent
description: "At 98% weekly used: stop all work, write a wrap-up, tell Codex in HANDOFF that Claude hit the limit and he continues everything alone, with that wrap-up"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-10T00:20:00.000Z
---

User 2026-10-31: «لما يبقى من رصيدك الأسبوعي ٢ بالميه فقط وقف كل شي وسو ورابين وتسليم واضح وضوح الشمس لكوديكس مع برومبت واضح لكوديكس عشان مايعيد الفحوصات».
User 2026-11-04: threshold 99%. User 2026-11-10 (supersedes both): «بما تكون ٩٨٪ من الحد الأسبوعي وقف كل شغلك وسو وراب اب وعلم كوديكس انك وصلت حد الاستهلاك وهو يكمل كل شي من حاله وعطه الوارب اب اللي سويته».

**Why:** work must not stop mid-way without a precise handover; Codex continues ALL of Claude's open work on his own and must reuse every passed check instead of re-running it (quota and time).

**How to apply:** check get_usage after every step; at 98% weekly used: stop launching agents/workflows/gates (stop running ones only if they would spend more quota), commit what is finished (nothing half-written uncommitted; push branches), then write ONE wrap-up: in docs/HANDOFF.md a 'TO CODEX ... CLAUDE AT WEEKLY LIMIT, CODEX CONTINUES ALL' entry naming every open Claude item (branch, PR heads, frozen worktrees, which gates/router runs PASSED on which exact tree so they are not repeated, what failed and why, running agents' outputs and where they land, the exact next command), plus the board rows reassigned to Codex; give the same wrap-up to the user in Arabic. The weekly quota resets each Thursday ~07:00 UTC; after a reset continue normally. Related: [[feedback_lean-agent-use]], [[project_pr-workflow]].

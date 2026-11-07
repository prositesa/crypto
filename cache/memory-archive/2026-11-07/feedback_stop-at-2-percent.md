---
name: feedback_stop-at-2-percent
description: "When the weekly quota has only 1% left (99% used), stop and hand the work to Codex to continue from the exact point, reusing passed checks"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-04T08:46:34.131Z
---

User 2026-10-31: «لما يبقى من رصيدك الأسبوعي ٢ بالميه فقط وقف كل شي وسو ورابين وتسليم واضح وضوح الشمس لكوديكس مع برومبت واضح لكوديكس عشان مايعيد الفحوصات».
User 2026-11-04 (supersedes the 2% threshold): «لما يكون باقي لك واحد بالميه فقط ارسلها لكوديكس يكمل من محل ماوقفت».

**Why:** work must not stop mid-way without a precise handover; Codex continues the same task and must reuse every passed check instead of re-running it (quota and time).

**How to apply:** check get_usage after every step; at 99% weekly used (1% left): stop launching agents/gates, commit what is finished (nothing half-written uncommitted), update the first Now entry and the board row of docs/HANDOFF.md, and write a ready-to-paste Codex prompt (in HANDOFF and in the closing message, in Arabic for the user) naming the branch, PR heads, which gates/router runs already PASSED on which exact tree (do not repeat), what failed and why, and the exact next command. The weekly quota resets each Thursday ~07:00 UTC; after a reset continue normally. Related: [[feedback_lean-agent-use]], [[project_pr-workflow]].

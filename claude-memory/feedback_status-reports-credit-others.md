---
name: feedback_status-reports-credit-others
description: "Before telling the user what is done or left, check Codex/Kimi branches and HANDOFF; never call written work \"not started\""
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-10-30T01:37:42.654Z
---

On 2026-10-30 Claude told the user that Phase 5 protection, reconciliation and execution tools were "not started". In fact Codex had written their logic (recon_model.py ~4.7k lines, venue_protection.py, exec_machine.py protection cover, exec_plan.py tool rules) in PR20; only the runtime wiring was missing. The user: «نصها كان مسويها كوديكس», «انت من البدايه مو شغل معهم ماتقرا وش يسوون».

**Why:** a wrong "not started" hides the other assistants' work, makes the remaining effort look bigger, and costs the user's trust.

**How to apply:** before any status answer, look at the other assistants' branches/PRs and HANDOFF rows for that scope (git ls-tree/grep on their branches, the decoded maps in .cache/claude-85437152/). In every status, separate three states: logic written (who wrote it, where), running/wired, merged on main. Name the other assistant's contribution explicitly. Related: [[feedback_lean-agent-use]], [[feedback_arabic-only]], [[reference_codex-claude-cross-memory]].

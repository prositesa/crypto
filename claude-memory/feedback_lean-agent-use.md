---
name: feedback_lean-agent-use
description: User 2026-10-29 - do not spend the plan quota on agents for small things; reuse existing work and evidence
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-10-29T15:51:07.840Z
---

The user (2026-10-29, while Claude owned phases 5-20): «وانت تشغل على اتفه الاشياء ايجينت وبهالسبب تخلص الرصيد», and «نفس الشي كل مرحله فيها انجاز كبير». The weekly Max quota was 28% used in one day, mostly by mapping workflows and double reviews of small PRs.

**Why:** the quota is the real limit on finishing the project; most phases already hold large finished work from Codex and Kimi, so re-mapping and re-checking it wastes the quota.

**How to apply:**
- No new mapping or "read and summarize" workflows: reuse the existing maps (.cache/claude-85437152/p5-p20/, p11-p19/, p7-p10/) and the evidence Codex/Kimi recorded; do not re-check what is already GREEN with unchanged inputs.
- Run gates, focused tests, merges, git and gh steps yourself with commands; no agent just to wait on a gate or merge a PR.
- Agents only for writing substantial code, plus ONE independent review per substantial PR (plan and mutants in the same agent). No separate verify agent; re-run the tests yourself.
- Small PRs (docs, small L0 models, a few lines): review them yourself or with one agent at most.
- Check the quota with get_usage before launching a workflow, and pace the work across the week.
Related: [[feedback_continue-without-asking]], [[project_pr-workflow]].

User 2026-11-07: «ليش كل شي تكلف فيه كلاودي بزياده ؟». Balance actual work: do not route every new component or producer to Claude while he owns an integration train. Root owns its new substantial source/qualification work and uses existing team capacity with disjoint ownership. Withdraw a mistaken extra assignment explicitly in HANDOFF; do not let workload rebalancing silently drop current-phase scope. Reuse retained evidence.

User 2026-11-08: explicitly asks Claude (corrected from Gemini) to help Root in parallel until complete5/6 with agreed additions if successful. After the fulltrain turn ends, a bounded released source-repair package is appropriate; Root keeps its own substantial repair/producer work. Latest release is five additional TRAIN7 static failures, not all Root work. Count Claude progress only after actual branch/file ACK; agreed addition references are not implementation or phase acceptance.

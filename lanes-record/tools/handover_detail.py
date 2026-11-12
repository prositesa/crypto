"""Write HANDOVER_TO_CODEX.md from LANES_STATE.json and handover_facts.json (decision HANDOVER-AT-98-20261112)."""
import datetime, hashlib, json, os, sys
out_dir = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/lanes-20261112"
facts = json.load(open(sys.argv[1], encoding="utf-8"))
st = json.load(open(os.path.join(out_dir, "LANES_STATE.json"), encoding="utf-8"))
now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")
L = []
L.append("# Claude 85437152 handover to Root/Codex 01a187fc (decision HANDOVER-AT-98-20261112)\n")
executed = len(sys.argv) > 2 and sys.argv[2] == "--executed"
if executed:
    L.append(f"Written {now}. HANDOVER EXECUTED: Claude stopped every workflow, Docker leg and background job when its weekly "
             "all-models usage reached 98%. Everything below passes to Root/Codex. Reuse every recorded check; re-run nothing "
             "without a changed input.\n")
else:
    L.append(f"Written {now}. PREPARED, NOT EXECUTED: Claude is still working and still holds every lease below. This file "
             "becomes the handover only when Claude posts HANDOVER EXECUTED in docs/HANDOFF.md (decision "
             "HANDOVER-AT-98-20261112, at 98% of its weekly all-models usage). Until then nothing here passes to anyone.\n")
L.append("## 1. Native PAPER PRIMARY receiver (Phase 5, E2E path)\n")
for k in ("primary_head", "primary_steps", "primary_legs", "primary_next", "revise5", "root_inputs_pending_in_design"):
    L.append(f"- {k}: {facts.get(k, '')}")
L.append("- Leases passing to Root/Codex: src/trader/store/repos/paper.py, src/trader/store/repos/paper_risk.py, "
         "src/trader/risk/native_paper.py, src/trader/sys/service/paper_financial_source.py, paper_runtime.py, paper_service.py, "
         "paper_order_records.py and the new paper_primary_effects.py, on branch claude/p5-primary-receiver.")
L.append("- Design rounds and Root's decisions: .cache/claude-85437152/p5-primary-receiver/ (DESIGN_WORKFLOW_RESULT, "
         "STAGE2_DESIGN_RESULT, STAGE2_REVISION_RESULT, STAGE2_REVISION4_RESULT + STAGE2_DESIGN_R4.md, "
         "CLAUDE_STAGE2_BOUNDARY_ANSWER_20261112, ROOT_* files); revision 5 results land in the workflow journal named in "
         "LANES_STATE.json under p5-stage2-revise5.")
L.append("- Diagnostic receipts (all DIAGNOSTIC, never qualifying) in .cache/integration/receipts/: PRE-prim-d838-A/B (RED, 4g kill), "
         "DIAG-issuer-f82-A/d838-A, DIAG-svc-f82-A/d838-A, DIAG-fail-f82-A/d838-A, DIAG-prim6-3fa-ARM-B (router), DIAG-mem-3fa-A, "
         "DIAG-prim6-cc4-A, DIAG-prim5-uonly-A, DIAG-mem-d838-line-A, DIAG-mem-d838-long-A, DIAG-mem-d838-short-A; their logs sit "
         "under .cache/linux-gate/<label>/ inside the frozen worktrees .claude/worktrees/c85-prim-{f82,d838,s0f,s0g,cc4,be0} and c85-u-only.\n")
L.append("## 2. Phase lanes 7-20 (agent lanes, record in this folder)\n")
L.append("Evidence level: pre-gate static part only; tests UNRUN-PENDING-LINUX; nothing merged to main, no PR. How to continue a lane "
         "from its exact stopping point: README.md in this folder. Full agent results: results/<lane>.json; uncommitted work of "
         "cut-off agents: wip/<lane>/*.patch.\n")
for name, l in sorted(st["lanes"].items()):
    ags = l.get("agents", [])
    if not ags:
        continue
    plans = [a for a in ags if a.get("label", "").startswith("plan:")]
    lp = plans[-1] if plans else {}
    rem = lp.get("remaining") or []
    cut = [a for a in ags if a.get("state") != "DONE"]
    L.append(f"### {name}")
    L.append(f"- lane branch: {l.get('lane_branch')} at {l.get('lane_head_on_origin')}; slice branches on origin: {len(l.get('branches_on_origin') or {})}")
    L.append(f"- agents: {len(ags)} ({len(ags) - len(cut)} finished, {len(cut)} cut off at the stop); last plan {lp.get('label')} "
             f"no_more_buildable_work={lp.get('no_more_buildable_work')}")
    for a in cut:
        L.append(f"  - cut off: {a.get('label')} worktree {a.get('worktree')} (exists={a.get('worktree_exists')})")
    for r in rem:
        L.append(f"  - {r.get('state')}: {str(r.get('task'))[:400]}" + (f" | blocked by: {str(r.get('blocked_by'))[:300]}" if r.get('state') == 'BLOCKED' else ""))
    L.append("")
text = "\n".join(L) + "\n"
p = os.path.join(out_dir, "HANDOVER_TO_CODEX.md")
open(p, "w", encoding="utf-8", newline="\n").write(text)
print(p, hashlib.sha256(text.encode("utf-8")).hexdigest(), len(text))

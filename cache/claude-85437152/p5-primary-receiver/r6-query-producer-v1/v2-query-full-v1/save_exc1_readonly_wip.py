"""Preserve interrupted read-only EXC1 trace; no source or rule edits."""
from pathlib import Path
import ast
import hashlib
import json

r = Path("C:/Users/NSDAA/CRYPTO")
w = r / ".claude/worktrees/wf_716d3a0b-6d1-1"
pe = r / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1"
e = Path("//?/" + str(pe).replace("\\", "/")) / "DIAG-MODELS-ARCH-65E-A/exc1-control-flow-preflight-v1"
e.mkdir(parents=True, exist_ok=True)
names = ["src/trader/execution/engine.py", "src/trader/execution/protection.py", "src/trader/execution/tools.py", "tests/architecture/rules/exec_static.py", "tests/architecture/test_exec_static.py", "tests/unit/execution/test_async_slice_lifecycle.py", "docs/spec/dev-error-protection.md"]
pins = {name: hashlib.sha256((w / name).read_bytes()).hexdigest() for name in names}
handlers = {}
for name in names[:2]:
    tree = ast.parse((w / name).read_text(encoding="utf-8"))
    handlers[name] = [{"line": node.lineno, "type": ast.unparse(node.type), "bound": node.name, "body": [type(part).__name__ for part in node.body]} for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler) and node.type is not None and any(isinstance(item, ast.Name) and item.id == "BaseException" for item in ast.walk(node.type))]
plan = r / ".cache/p5-design/PLAN.md"
data = {
    "owner": "/root/recovery_source", "status": "READONLY_WIP_INTERRUPTED_BY_ROOT_ACTUAL_E2_RED6_PRIORITY",
    "current_source_reported": "Root3f/e514; no Git read performed", "pins": pins,
    "plan": {"path": str(plan), "sha256": hashlib.sha256(plan.read_bytes()).hexdigest(), "clauses": "P5 PLAN454/1022 strict BaseException+bare except ban;1034 is mutation list, NOT a superseding grant"},
    "actual_handlers": handlers,
    "actual_rule": "exec_static._exception_findings lines236-248 unconditionally flags bare/BaseException incl aliases. No EXC1 rethrow/cancellation grant in this rule; SourceService orchestration outside EXECUTION_ROOTS is a scope boundary, not permission to relocate core handlers to evade scan.",
    "actual_selector": "tests/architecture/test_exec_static.py::test_current_phase5_packages_use_only_allowed_controls",
    "fixture_guard": "test_a_crash_cannot_be_swallowed includes bare/BaseException/aliased tuples; production predicate scans every execution root/L0 module",
    "control_flow": {
        "engine._schedule": "Outer catches Exception+CancelledError only, attempts exactly one end_async for AsyncSliceAdmission; cleanup BaseException is added as note/cause while original remains primary; outer finally always removes local reservation map. SystemExit/custom BaseException from run bypass END (process death/restarter contract), still propagate. Do not narrow cleanup catch or use gather/newTask to lose real owner retention. Actual native END custody not established by SIM AsyncLedger tests.",
        "ProtectionDesk._checkpoint": "Any checkpoint observer failure latches shared _checkpoint_failed=True then bare raises same error; no clear/retry or physical release. owner=None simulation path returns, prefailed state refuses.",
        "ProtectionDesk._checkpoint_adjustment": "Same latch+bare rethrow includes missing adjustment port and failed await; may already have persisted preparation, never grants replacement effect.",
    },
    "bounded_legal_options_NOT_IMPLEMENTED": "For protection wrappers, local completed flag + finally that only sets shared sticky failure when original owned act did not return can preserve all BaseException propagation without a catch; never clear/reinitialize shared failure latch or narrow to Exception. Engine requires exact original primary+cleanup cause/note and delegated END retention; a finally-based rethrow needs exact active cleanup exception accounting, not generic success or async task detachment. Detailed final recommendation remains unfinished; Root stopped expansion before claim/source/rule mutation.",
    "read_preparation_limitations": ["Initial broad rg included missing tests/arch and truncated output; exact rules/test paths then selected and read.", "Guessed native_paper_order_records/paper_slice glob paths absent; corrected to actual scoped rg result. No empty inventory/authority claim.", "One independent search used canonical checkout for initial protocol names; final actual handlers/pins/rules above read from current W. No stale source verdict."],
    "next": "ROOT priority E2 actualRED6 readonly firstfault diagnosis; resume EXC1 only on Root steering after current measured failure.",
    "source_changes": False, "rule_changes": False, "Git_operations": False, "imports_tests_runtime": False,
}
p = e / "SOURCE_TRACE_WIP.json"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}))

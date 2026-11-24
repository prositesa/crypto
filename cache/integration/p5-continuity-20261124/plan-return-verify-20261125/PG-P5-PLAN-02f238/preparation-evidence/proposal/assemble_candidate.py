"""CACHE-only observer proposal assembly; never imports or executes product code."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-workers/core")
OUT = ROOT / ".cache/fill-protection-20261124/observer-next-ec2d3c"
NAME = "tests/unit/service/test_native_paper_fill_protection.py"
original = (OUT / "inputs/test_native_paper_fill_protection.py").read_text(encoding="utf-8")
helper = (OUT / "plan_return_helper.py").read_text(encoding="utf-8")
tree = ast.parse(helper)
lines = helper.splitlines(keepends=True)
imports = []
body = []
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        if not isinstance(node, ast.ImportFrom) or node.module != "__future__":
            imports.append("".join(lines[node.lineno - 1 : node.end_lineno]))
    elif not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Constant) or not isinstance(node.value.value, str):
        body.append("".join(lines[node.lineno - 1 : node.end_lineno]))

text = original


def change(before, after):
    global text
    if text.count(before) != 1:
        raise RuntimeError("Expected one exact CACHE assembly anchor: " + before[:100])
    text = text.replace(before, after, 1)


change("from typing import TYPE_CHECKING, Any\n", "from typing import TYPE_CHECKING, Any, cast\n")
change("from trader.store.repos import paper as paper_repository_module\n", "from trader.store.repos import paper as paper_repository_module\nfrom trader.store.repos import paper_risk as risk_repository_module\n")
change("from trader.store.repos.paper_risk import PaperRiskRepository\n", "from trader.store.repos.paper_risk import PaperRiskEvent, PaperRiskRepository\n")
change("from trader.sys.service import paper_protection_records as records_module\n", "from trader.sys.service import paper_plans as plans_module\nfrom trader.sys.service import paper_protection_records as records_module\n")
change("    from collections.abc import Callable, Iterable, Iterator\n", "    from collections.abc import Callable, Iterable, Iterator\n    from types import MethodType\n")
change("    from trader.store.repos.paper_risk import PaperRiskEvent\n", "    from trader.store.repos.paper_risk import PaperRiskPublication, _PaperMachineState\n")
change("from __future__ import annotations\n", "from __future__ import annotations\n\n" + "".join(imports))
change("def _error(error: BaseException)", "\n\n".join(body) + "\n\ndef _error(error: BaseException)")
change('        "diagnostic_overhead": "NOT_ISOLATED",\n', '        "diagnostic_overhead": "NOT_ISOLATED",\n        "verify_sample_caps": {"journal_verify": 16, "each_direct_child": 64},\n        "verify_sample_drops": {\n            name: 0\n            for name in (\n                "journal_verify",\n                "journal_verify.from_bytes",\n                "journal_verify.economic",\n                "journal_verify.next_machine",\n                "journal_verify.advance_risk",\n            )\n        },\n')
change('                "prepare_native_paper_system",\n', '                "prepare_native_paper_system",\n                "journal_verify",\n                "journal_verify.from_bytes",\n                "journal_verify.economic",\n                "journal_verify.next_machine",\n                "journal_verify.advance_risk",\n')
change('        "spans": {name: span.copy() for name, span in cost["spans"].items()},\n', '        "spans": {name: span.copy() for name, span in cost["spans"].items()},\n        "verify_sample_drops": cost["verify_sample_drops"].copy(),\n')
change("    runtime_observe = NativePaperRuntime._observe\n", '    runtime_observe = NativePaperRuntime._observe\n    journal_verify = PaperRiskRepository.verify\n    # Preserve cls and data when timing the original classmethod.\n    event_decode = cast("MethodType", PaperRiskEvent.from_bytes).__func__\n    verify_economic = PaperRiskRepository._economic\n    next_machine = risk_repository_module._next_machine\n    advance_risk = PaperRiskRepository._advance_risk\n')
change("    job_slots_used = job_overflow_total = 0\n", '    job_slots_used = job_overflow_total = 0\n    plan_returns = _PlanReturnProbe(\n        (\n            (plans_module.NativePaperPlans.inputs.__code__, "plans.inputs", ("now_mono", "deadline_ns")),\n            (plans_module._build_planned.__code__, "plans.build", ("before", "end", "deadline_ns", "cap")),\n            (plans_module._prices.__code__, "plans.prices", ("mono_ns", "now", "mark_at", "top_at", "top_age")),\n        )\n    )\n')
change("            initial_runtime, initial_key = runtime, captured.record.key\n", "            initial_runtime, initial_key = runtime, captured.record.key\n            plan_returns.repository = captured.repository\n")
change('            previous_depth = getattr(cost_scope, "sync_depth", 0)\n', '            previous_depth = getattr(cost_scope, "sync_depth", 0)\n            previous_verify_depth = getattr(cost_scope, "verify_depth", 0)\n')
change("            cost_scope.current, cost_scope.sync_depth = context, 0\n", "            cost_scope.current, cost_scope.sync_depth, cost_scope.verify_depth = context, 0, 0\n")
change("                cost_scope.current, cost_scope.sync_depth = previous, previous_depth\n", "                cost_scope.current, cost_scope.sync_depth, cost_scope.verify_depth = previous, previous_depth, previous_verify_depth\n")
change("    def observed_seconds(job: Any, deadline_ns: int) -> float:\n", (OUT / "verify_cost_fragment.py.txt").read_text(encoding="utf-8") + "\n    def observed_seconds(job: Any, deadline_ns: int) -> float:\n")
change('    try:\n        yield rows\n', '    monkeypatch.setattr(PaperRiskRepository, "verify", observed_verify)\n    monkeypatch.setattr(PaperRiskEvent, "from_bytes", classmethod(observed_event_decode))\n    monkeypatch.setattr(PaperRiskRepository, "_economic", observed_verify_economic)\n    monkeypatch.setattr(risk_repository_module, "_next_machine", observed_next_machine)\n    monkeypatch.setattr(PaperRiskRepository, "_advance_risk", observed_advance_risk)\n    plan_returns.start()\n    try:\n        yield rows\n')
change("    finally:\n        if watchdog is not None:\n", "    finally:\n        plan_returns.stop()\n        if watchdog is not None:\n")
change('                    "events": report,\n', '                    "events": report,\n                    "plan_return_probe": plan_returns.report(),\n')
ast.parse(text)
(OUT / "candidate_test.py").write_text(text, encoding="utf-8")
(OUT / "observer.patch").write_text("".join(difflib.unified_diff(original.splitlines(keepends=True), text.splitlines(keepends=True), fromfile="a/" + NAME, tofile="b/" + NAME)), encoding="utf-8")
status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, check=True).stdout
assert status == b""
print(json.dumps({"scope": "CACHE_ONLY_NOT_SOURCE_AUTHORIZED", "candidate_sha256": hashlib.sha256(text.encode()).hexdigest(), "tracked_tree_clean": True}))

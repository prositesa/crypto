"""CACHE-only construction: never imports product code or edits tracked files."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected one edit anchor: {old[:100]!r}")
    return text.replace(old, new, 1)


def main() -> None:
    base = (ROOT / "base_test.py").read_text(encoding="utf-8")
    text = once(base, "import traceback\n", "import traceback\nfrom contextvars import ContextVar\n")
    text = once(text, "from trader.risk.memory_store import InvalidCommit\n",
                "from trader.risk import native_paper as native_module\n"
                "from trader.risk import replay_scope as replay_scope_module\n"
                "from trader.risk.memory_store import InvalidCommit\n")
    text = once(text, "from trader.sys.service import paper_plans as plans_module\n",
                "from trader.sys.service import paper_financial_source as financial_source_module\n"
                "from trader.sys.service import paper_plans as plans_module\n"
                "from trader.sys.service import paper_protection as protection_service_module\n")
    text = once(text, "from trader_domain import exec_plan as plan_module\n",
                "from trader_domain import exec_plan as plan_module\n"
                "from trader_domain import risk_replay as risk_replay_module\n")
    text = once(text, "from trader_domain.venue_models import AlgoRequest, OrderRequest\n",
                "from trader_domain.user_events import OrderEvent\n"
                "from trader_domain.venue_models import AlgoRequest, OrderRequest\n")
    helper = (ROOT / "decode_samples.py").read_text(encoding="utf-8")
    helper = helper[helper.index("_DECODE_LABELS ="):].replace("sha256(", "hashlib.sha256(")
    helper = helper.replace("    def add(\n", "    def add(  # noqa: PLR0913 -- Retain the three original anchors without constructing/reencoding DATA.\n")
    helper = helper.replace("Missing anchor fields remain UNKNOWN; matching missing values prove no anchor equality.",
                            "Missing anchors remain UNKNOWN; missing values prove no anchor equality.")
    helper = helper.replace("Nested wall/thread CPU spans are nonadditive, including across the three labels.",
                            "Nested wall/thread CPU spans are nonadditive across the three labels.")
    helper = helper.replace("Repeated full-decode label counts show calls, not cache authority or business success.",
                            "Full-decode counts show calls, not cache authority or business success.")
    text = once(text, "from typing import TYPE_CHECKING, Any, cast\n",
                "from typing import TYPE_CHECKING, Any, NamedTuple, cast\n")
    text = once(text, "def _failure_budget_facts(", helper + "\n\ndef _failure_budget_facts(")
    fragment = (ROOT / "prelude_fragment.py").read_text(encoding="utf-8")
    fragment = fragment.replace("    def retirement_snapshot() -> list[dict[str, Any]]:\n",
                                "    def retirement_snapshot() -> list[dict[str, Any]]:  # noqa: C901 -- Three owned Tasks, six scalar frames each, only after horizon.\n")
    fragment = fragment.replace("context_decode_full(data, expected_context_hash)",
                                "context_decode_full(data, expected_context_hash=expected_context_hash)")
    fragment = fragment.replace("def observed_context_decode_full(data: bytes, expected_context_hash: str)",
                                "def observed_context_decode_full(data: bytes, *, expected_context_hash: str)")
    fragment = fragment.replace('if name != "performance"',
                                'if name != "performance" and not name.startswith("_")')
    fragment = fragment.replace('"scope_serial": 0,',
                                '"scope_serial": 0,\n        "decoder_sample_drops": dict.fromkeys(("replay_scope._job_decode", "domain.decode_decision_context", "domain._decode_decision_context_full"), 0),')
    fragment = fragment.replace('    def measure_decode[T](', '    sampled_decodes = 0\n\n    def measure_decode[T](')
    fragment = fragment.replace('        context = getattr(cost_scope, "current", None)\n        if context is None or not context[0].get("_prelude"):\n            return original()\n        started, cpu',
        '        nonlocal sampled_decodes\n        context = getattr(cost_scope, "current", None)\n        if context is None or not context[0].get("_prelude"):\n            return original()\n        if sampled_decodes == 32:\n            prelude["decoder_sample_drops"][label] += 1\n            return original()\n        sampled_decodes += 1\n        started, cpu')
    text = once(text, '    def append(row: dict[str, Any]) -> None:\n', fragment + '\n\n    def append(row: dict[str, Any]) -> None:\n')
    # No new watchdog/timer: same existing after-horizon callback, small scalar report.
    text = once(text, '        snapshot["total_job_overflow"] = job_overflow_total\n',
                '        snapshot["total_job_overflow"] = job_overflow_total\n'
                '        if reason == "first_place_functional_watchdog":\n'
                '            snapshot["protection_prelude"] = prelude_snapshot()\n')
    anchor = '        captured = getattr(getattr(work, "_capture", None), "system", None)\n'
    replacement = '''        if prelude_scope.get() and runtime is initial_runtime:
            previous_budget = (budget_target, budget_place, budget_thread, budget_writer, budget_repository)
            budget_target, budget_place, budget_thread = runtime._job, prelude_budget, threading.get_ident()
            budget_writer, budget_repository = runtime._writer, runtime._paper
            prelude_budget["_budget_target"] = budget_target
            prelude_budget["observation_phase"] = "runtime_observe_entered"
            try:
                return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
            finally:
                prelude_budget["observation_phase"] = "runtime_observe_left"
                budget_target, budget_place, budget_thread, budget_writer, budget_repository = previous_budget
        captured = getattr(getattr(work, "_capture", None), "system", None)
'''
    text = once(text, anchor, replacement)
    text = once(text, "    async def observed_observe(\n",
                "    async def observed_observe(  # noqa: PLR0912, PLR0915 -- Retain existing settings forwarding and share the original four-slot job cap.\n")
    text = once(text, '                    "performance": _new_cost_aggregates(),\n',
                '                    "performance": _new_cost_aggregates(),\n'
                '                    "_prelude": place_row is prelude_budget,\n'
                '                    "scope_id": job_slots_used,\n')
    text = once(text, '                    "plan_return_probe": plan_returns.report(),\n',
                '                    "plan_return_probe": plan_returns.report(),\n'
                '                    "protection_prelude": prelude_snapshot(final=True),\n')
    # Helper hashing is deferred report-only; never run in append/business flow.
    text = once(text, "import dis\n", "import dis\nimport hashlib\n")
    target = ROOT / "candidate_test.py"
    target.write_text(text, encoding="utf-8", newline="\n")
    before, after = ast.parse(base), ast.parse(text)
    permanent = ("_wrong_money_request", "_assert_durable_reducing_bindings", "_assert_normal_cover", "test_delayed_fill_reaches_durable_cover_or_flat")
    def defs(tree: ast.Module) -> dict[str, ast.AST]:
        return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
    old_defs, new_defs = defs(before), defs(after)
    held = {name: ast.dump(old_defs[name], include_attributes=False) == ast.dump(new_defs[name], include_attributes=False) for name in permanent}
    def calls(tree: ast.AST) -> dict[str, int]:
        names = ("create_task", "call_later", "sleep", "monotonic_ns", "utc_ns")
        return {name: sum(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == name for node in ast.walk(tree)) for name in names}
    proof = {"base_head": "ca81e128c7c1bef6424b0896d84cce84eaa309b0", "base_sha256": hashlib.sha256(base.encode()).hexdigest(),
             "candidate_sha256": hashlib.sha256(text.encode()).hexdigest(), "permanent_asts_held": held,
             "control_and_task_calls_before": calls(before), "control_and_task_calls_after": calls(after),
             "status": "CACHE_ONLY_NOT_SOURCE_AUTHORIZED", "runtime": "UNRUN"}
    (ROOT / "candidate-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    if not all(held.values()) or calls(before) != calls(after):
        raise ValueError("Permanent/control AST changed")


if __name__ == "__main__":
    main()

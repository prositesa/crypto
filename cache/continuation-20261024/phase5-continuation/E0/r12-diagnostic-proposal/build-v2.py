"""Prepare one-file diagnostic patch as text/AST only; never execute candidate code."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
OUT = CACHE / "phase5-continuation/E0/r12-diagnostic-proposal/v2"
RELATIVE = "tests/unit/ctl/test_risk_command.py"
BASE = CACHE / "linux-archives/P5-E0-INTEGRATED/source" / RELATIVE
original = BASE.read_bytes()
source = original.decode("utf-8")
tree = ast.parse(source)
lines = source.splitlines(keepends=True)
paper = "test_r12_check_computes_a_preview_on_one_native_public_graph"
book = "test_r12_check_native_calculation_reads_every_position_of_the_explicit_book"
targets = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {paper, book}}
assert set(targets) == {paper, book}
edits = []
for name, function in targets.items():
    assignment = next(node for node in function.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "run_risk_check")
    last = assignment
    if name == book:
        last = next(node for node in function.body if isinstance(node, ast.Assign) and any(isinstance(item, ast.Name) and item.id == "account" for item in node.targets))
    assert last.end_lineno is not None
    body = "".join("    " + line if line.strip() else line for line in lines[assignment.lineno - 1:last.end_lineno])
    edits.append((assignment.lineno - 1, last.end_lineno, "    with _r12_failure_evidence() as evidence:\n" + body))
for first, last, replacement in sorted(edits, reverse=True):
    lines[first:last] = [replacement]
candidate = "".join(lines)
assert candidate.count("assert code == EXIT_OK, (stdout, stderr, wiring.results)") == 1
candidate = candidate.replace("assert code == EXIT_OK, (stdout, stderr, wiring.results)", "assert code == EXIT_OK, (stdout, stderr, wiring.results, evidence.payload())", 1)
book_function = next(node for node in ast.parse(candidate).body if isinstance(node, ast.FunctionDef) and node.name == book)
assert book_function.end_lineno is not None
candidate_lines = candidate.splitlines(keepends=True)
assert_line = next(node for node in book_function.body if isinstance(node, ast.Assert) and ast.unparse(node.test) == "account is not None")
candidate_lines[assert_line.lineno - 1] = candidate_lines[assert_line.lineno - 1].rstrip("\n") + ", evidence.payload()\n"
candidate = "".join(candidate_lines)
candidate = candidate.replace("from collections.abc import Callable, Mapping, Sequence\n", "from collections.abc import Callable, Iterator, Mapping, Sequence\nfrom contextlib import contextmanager\n", 1)
candidate = candidate.replace("from types import MappingProxyType\n", "from types import FrameType, MappingProxyType\n", 1)
candidate = candidate.replace("from typing import Any, Final, cast\n", "from typing import Any, Final, Literal, cast\n", 1)
helper = '''

@dataclass
class _R12FailureEvidence:
    """Bounded native observations, rendered only by an existing failed assertion."""

    gate: Any = None
    failed_requires: list[dict[str, object]] = field(default_factory=list)
    account_none: list[dict[str, object]] = field(default_factory=list)

    def payload(self) -> dict[str, object]:
        result: dict[str, object] = {
            "failed_requires": self.failed_requires,
            "account_none": self.account_none,
            "timing_qualification": "Profile observer may affect timing; no original cause inferred.",
        }
        if self.gate is None:
            return result
        gate = self.gate
        inputs, policy = gate.inputs, gate.policy
        market = gate.market
        liquidity = None if market is None else market.liquidity
        volume = None if liquidity is None else liquidity.volume
        top = None if liquidity is None else liquidity.top
        depth = None if liquidity is None else liquidity.depth
        result["actual_gate_operands"] = {
            "book": inputs.book.value,
            "now_utc_ns": inputs.now_utc_ns,
            "codes": tuple(code.value for code in gate.codes),
            "policy_gate_codes": tuple(code.value for code in policy.gate_codes),
            "spec_present": gate.spec is not None,
            "onboard_ms": None if gate.spec is None else gate.spec.onboard_ms,
            "market_present": market is not None,
            "source": None if liquidity is None else liquidity.source.value,
            "volume_at": None if volume is None else volume.as_of_utc_ns,
            "volume_value": None if volume is None else str(volume.quote_volume_24h),
            "min_volume": str(gate.limits.min_quote_volume_24h),
            "top_at": None if top is None else top.as_of_utc_ns,
            "depth_at": None if depth is None else depth.as_of_utc_ns,
            "depth_band": None if depth is None else str(depth.band_fraction),
            "max_price_age_ns": policy.book_terms.max_price_age_ns,
            "max_depth_age_ns": gate.settings.depth_snapshot_max_age_ns,
            "max_account_age_ns": policy.book_terms.max_account_age_ns,
            "operating_at": inputs.operating.as_of_utc_ns,
            "max_operating_age_ns": gate.settings.operating_max_age_ns,
            "accounts": tuple(
                (row.venue_id.value, row.as_of_utc_ns, row.reconciled, len(row.positions))
                for row in inputs.accounts
            ),
        }
        return result


@contextmanager
def _r12_failure_evidence() -> Iterator[_R12FailureEvidence]:
    """Observe original code returns; no method replacement, clock read or reprojection.

    Same held-code profile pattern as test_paper_guard_wiring._on_return. Only the two
    diagnostic test contexts install it; finally restores the caller's original profiler.
    """
    from trader.risk import virtual_account as virtual  # noqa: PLC0415
    from trader_domain import risk_evaluate as evaluated  # noqa: PLC0415

    evidence = _R12FailureEvidence()
    gate_run = evaluated._GateRun.run.__code__
    gate_require = evaluated._GateRun.require.__code__
    account_code = virtual.VirtualAccount.account.__code__
    project_code = virtual._project.__code__
    projects: dict[int, Any] = {}
    previous = sys.getprofile()

    def observe(
        frame: FrameType,
        event: Literal["call", "return", "c_call", "c_return", "c_exception"],
        argument: Any,
    ) -> None:
        if event == "return" and (
            frame.f_code is gate_run
            or frame.f_code is gate_require
            or frame.f_code is project_code
            or frame.f_code is account_code
        ):
            local = frame.f_locals
            if frame.f_code is gate_run:
                evidence.gate = local["self"]
            elif frame.f_code is gate_require and (
                local.get("condition") is False or local.get("condition") is None
            ):
                caller = frame.f_back
                evidence.failed_requires.append({
                    "function": None if caller is None else caller.f_code.co_name,
                    "line": None if caller is None else caller.f_lineno,
                    "code": local["code"].value,
                })
                del evidence.failed_requires[:-64]
            elif frame.f_code is project_code:
                caller = frame.f_back
                for _ in range(8):
                    if caller is None or caller.f_code is account_code:
                        break
                    caller = caller.f_back
                if caller is not None and caller.f_code is account_code:
                    projects[id(caller)] = local.get("observed")
            elif frame.f_code is account_code:
                observed = projects.pop(id(frame), None)
                if argument is None:
                    owner = local["self"]
                    caught = sys.exception()
                    caught_label = None
                    if type(caught) is virtual.VirtualGenesisUnavailable:
                        # Native messages are fixed literals, not arbitrary exception payloads.
                        allowed = {
                            "creation clock bracket is reversed",
                            "no stable original corrected observation",
                            "virtual time needs its actual Binance clock",
                            "no selected original offset",
                        }
                        caught_label = str(caught) if str(caught) in allowed else "UNLISTED_NATIVE_MESSAGE"
                    evidence.account_none.append({
                        "function": frame.f_code.co_name,
                        "line": frame.f_lineno,
                        "configured_book": owner._book.value,
                        "requested_book": local["book"].value,
                        "requested_venue": local["venue"].value,
                        "virtual_type": type(local.get("virtual")).__name__,
                        "now_local": local.get("now"),
                        "genesis_at": None if "genesis" not in local else local["genesis"].as_of_utc_ns,
                        "native_exception": caught_label,
                        "project": None if observed is None else {
                            "selected": observed.selected_sample_index,
                            "selection_stable": observed.selection_stable,
                            "state_reasons_stable": observed.state_reasons_stable,
                            "before_usable": observed.before.estimate.usable_for_signing,
                            "after_usable": observed.after.estimate.usable_for_signing,
                        },
                    })
                    del evidence.account_none[:-16]
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield evidence
    finally:
        sys.setprofile(previous)
'''
candidate += helper
new_tree = ast.parse(candidate)
compile(candidate, RELATIVE, "exec")
old_functions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_functions = {node.name: node for node in new_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
unchanged = []
for name, function in old_functions.items():
    if name not in targets:
        assert ast.dump(function) == ast.dump(new_functions[name])
        unchanged.append(name)
    old_asserts = [ast.dump(node.test) for node in sorted((item for item in ast.walk(function) if isinstance(item, ast.Assert)), key=lambda item: item.lineno)]
    new_asserts = [ast.dump(node.test) for node in sorted((item for item in ast.walk(new_functions[name]) if isinstance(item, ast.Assert)), key=lambda item: item.lineno)]
    assert old_asserts == new_asserts
assert {name for name in old_functions if name.startswith("test_")} == {name for name in new_functions if name.startswith("test_")}
OUT.mkdir(parents=True, exist_ok=True)
artifacts = {"before-test_risk_command.py": original, "candidate-test_risk_command.py": candidate.encode(), "diagnostic-only.patch": "".join(difflib.unified_diff(source.splitlines(keepends=True), candidate.splitlines(keepends=True), fromfile="a/" + RELATIVE, tofile="b/" + RELATIVE)).encode()}
for name, data in artifacts.items():
    target = OUT / name
    assert not target.exists()
    target.write_bytes(data)
proposal = {
    "status": "CACHE_ONLY_ONE_FILE_PROPOSAL_READY_FOR_ROOT_REVIEW_CLAIM_REQUIRED",
    "tracked_paths_requested": [RELATIVE],
    "risk_support_change_required": False,
    "base_head": "1b1de34cb33b1271c7e53dedfa0841cb99e93599",
    "before_sha256": hashlib.sha256(original).hexdigest(),
    "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
    "changed_existing_functions_only": sorted(targets),
    "all_other_existing_function_ASTs_exact": unchanged,
    "all_existing_assertion_predicate_ASTs_exact": True,
    "all_original_test_function_names_exact": True,
    "mechanism": "One bounded sys.setprofile observer, following existing held-code _on_return precedent. Native function code/dispatch identities unchanged. Observe exact return line and already-computed immutable gate/bracket objects. No native clock/time/read/reprojection call or generic object dump. Restore previous profiler in finally.",
    "fields": "Only failed gate caller/line/reason; actual book/evaluation timestamp and allowlisted age/source/presence/volume/band thresholds; account presence/reconciled/position count; actual account None-return line/configured vs requested book/venue/virtual type/local now/genesis; already-computed bracket selected/stability/usability; whitelisted native exception literals if Python exposes active handler context.",
    "failure_only_output": "Only append payload to existing code==EXIT_OK and account is notNone assertion messages. No stdout/stderr/config/header/auth/body/wholepacket dumps. No assertions on diagnostic presence and no new test nodes.",
    "limits": ["Profiler observation overhead can affect timing. Native outcomes may identify observed branch, but never establish the original uninstrumented root cause or host load/clock hypothesis automatically.", "Original deadlines/budgets/limits/clock/freshness/retry policies and native identity fences remain byte-identical; no preconfigured donor snapshots/clock or monkeypatch replacement.", "Return-line and active exception visibility are source forecasts until ROOT claims/applies/static-checks/checkpoints and runs only the existing two failed nodes once.", "No candidate imports/runtime/pytest/native/Git/source/docs modifications performed; AST parse/compile is not a functional pass."],
    "native_selection_proposal": ["tests/unit/ctl/test_risk_command.py::" + paper + "[PAPER]", "tests/unit/ctl/test_risk_command.py::" + book],
    "artifacts": {name: {"path": str(OUT / name), "sha256": hashlib.sha256(data).hexdigest()} for name, data in artifacts.items()},
    "actual_runtime_tests": 0,
    "tracked_edits": 0,
    "v1_preserved": "Parent v1 proposal retained; v2 filters original code identities BEFORE f_locals so unrelated frames are not inspected and overhead is bounded to four native targets. Profile event annotation exactly follows existing _on_return precedent.",
}
(OUT / "proposal.json").write_text(json.dumps(proposal, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"proposal": str(OUT / "proposal.json"), "sha256": hashlib.sha256((OUT / "proposal.json").read_bytes()).hexdigest(), "candidate_lines_added": len(candidate.splitlines()) - len(source.splitlines()), "other_functions_unchanged": len(unchanged), "test_nodes_added": 0}))

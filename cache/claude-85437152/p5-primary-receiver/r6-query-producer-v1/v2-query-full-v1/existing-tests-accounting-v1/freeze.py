"""Exact two-function inverse, independent expectation proof, immutable cache freeze."""
from pathlib import Path
from collections import Counter
import ast
import difflib
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
claim = json.loads((e / "AUTHOR_CLAIM.json").read_text(encoding="utf-8"))
typed = json.loads((e / "MYPY1_RESULT.json").read_text(encoding="utf-8"))
assert typed["exit"] == 0 and typed["identity_qualified"] and typed["all_live_context_unchanged"]
assert all(row["exit"] == 0 for row in json.loads((e / "STATIC2.json").read_text(encoding="utf-8")))
specs = {
    "tests/unit/service/test_native_paper_query_lifecycle.py": "test_genuine_query_failure_uses_actual_rollback_or_committed_receipt",
    "tests/unit/service/test_native_paper_receiver_reads.py": "test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget",
}
omitted_oracles = {
    "assert len(after[1]) == len(before[1]) + 1",
    "assert await actual.records.pending_primary_effects(deadline_ns=deadline) == debts",
    "assert terminal.remaining == debts",
}
omitted_ast = {dump(ast.parse(text).body[0]) for text in omitted_oracles}
proof, patch, pins = {}, [], {}
for name, subject in specs.items():
    raw = (e / "original" / name).read_bytes()
    candidate = (e / "candidate" / name).read_bytes()
    assert sha(raw) == claim["originals"][name]
    assert (w / name).read_bytes() == raw
    assert sha(candidate) == typed["before"][name]
    old, new = raw.decode("utf-8"), candidate.decode("utf-8")
    a, b = ast.parse(old), ast.parse(new)
    compile(b, name, "exec")
    old_fn = next(node for node in a.body if isinstance(node, ast.FunctionDef) and node.name == subject)
    new_fn = next(node for node in b.body if isinstance(node, ast.FunctionDef) and node.name == subject)
    assert old_fn.end_lineno is not None and new_fn.end_lineno is not None
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    assert old_lines[:old_fn.lineno-1] == new_lines[:new_fn.lineno-1]
    assert old_lines[old_fn.end_lineno:] == new_lines[new_fn.end_lineno:]
    restored = "".join(new_lines[:new_fn.lineno-1] + old_lines[old_fn.lineno-1:old_fn.end_lineno] + new_lines[new_fn.end_lineno:]).encode("utf-8")
    assert restored == raw
    old_outside = ast.Module(body=[node for node in a.body if node is not old_fn], type_ignores=[])
    new_outside = ast.Module(body=[node for node in b.body if node is not new_fn], type_ignores=[])
    assert dump(old_outside) == dump(new_outside)
    old_asserts = Counter(dump(node) for node in ast.walk(old_fn) if isinstance(node, ast.Assert) and dump(node) not in omitted_ast)
    new_asserts = Counter(dump(node) for node in ast.walk(new_fn) if isinstance(node, ast.Assert))
    assert not (old_asserts-new_asserts), list(old_asserts-new_asserts)
    expected = next(node for node in ast.walk(new_fn) if isinstance(node, ast.FunctionDef) and node.name == "expected_completions")
    consumed_names = {node.id for node in ast.walk(expected) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}
    assert "pre_rows" in consumed_names and "derive_primary_effect_completion_v2" in consumed_names
    assert not consumed_names & {"observed", "added", "completed", "expected_pending", "_effect_index"}
    assert not any(isinstance(node, ast.Attribute) and node.attr in {"primary_effects_pending", "_primary_effect_completions"} for node in ast.walk(expected))
    for node in new_fn.decorator_list:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            assert "request" not in ast.literal_eval(node.args[0]).split(",")
    pins[name] = sha(candidate)
    proof[name] = {
        "original": sha(raw), "candidate": sha(candidate), "leased_function": subject,
        "outside_function_RAW_bytes_exact": True, "outside_function_module_AST_exact": True,
        "whole_module_byte_inverse": sha(restored),
        "old_assertions_preserved_except_explicit_obsolete_three": sum(old_asserts.values()),
        "expected_map_inputs": "Captured BEFORE rows (actual pending debt + same original OutboxEvent), same-key closed supported E2/H1 kinds, original derive_v2 ownSTEP, original authentic committed/replayed Q; empty own-Q effects and ACKED state asserted.",
        "expected_map_excludes": "No actual completion count/payload/index or after-pending value feeds ExpectedIDs. Actual typed V2 payload map is compared only AFTER independent expected map.",
        "cash": "Same encoded original financial cut before and after read-only Q; original order/fill census unchanged where previously asserted.",
        "runtime": "UNRUN_PENDING_LINUX",
    }
    patch.extend(difflib.unified_diff(old_lines, new_lines, fromfile="a/"+name, tofile="b/"+name, n=8))
delivery = e / "delivery"
assert not delivery.exists()
for name in specs:
    path = delivery / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((e / "candidate" / name).read_bytes())
    assert sha(path.read_bytes()) == pins[name]
(e / "EXISTING_TESTS_ACCOUNTING.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
(e / "OUTSIDE_FUNCTIONS_INVERSE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
artifacts = ["AUTHOR_CLAIM.json", "STATIC1.json", "STATIC2.json", "MYPY1_RESULT.json", "MYPY1_START.json", "OUTSIDE_FUNCTIONS_INVERSE_PROOF.json", "EXISTING_TESTS_ACCOUNTING.patch"]
manifest = {
    "status": "EXACT_TWO_TESTS_STATIC_FROZEN_INDEPENDENT_REVIEW_PENDING_RUNTIME_UNRUN",
    "owner": "/root/recovery_source", "Root_claim": "W24b7ec9195/main604b748a50",
    "delivery": str(delivery), "pins": pins, "originals": claim["originals"],
    "artifacts": {name: sha((e / name).read_bytes()) for name in artifacts},
    "paired5_unchanged": {name: value for name, value in typed["before"].items() if name not in pins},
    "Source_reuse": "E2 R2 freeze90bd24d5 + final9dca Source CLOSED3 OPEN0; no source or Native counterpart changes.",
    "checks": "Ruff/format STATIC2 PASS2; paired MYPY1 PASS7+identity/full live2089 unchanged; stdlib AST/inverse only.",
    "preparation_failure": "STATIC1 finite statement/local import style failures preserved; no payload/oracle weakening. Exact two-function lease keeps lexical accounting helpers local; scoped PLC0415/PLR0915 on leased genuine lifecycle bodies, no config/threshold change.",
    "required_original_oracles": ["actual rollback/full census", "exact firstcause and bodyerror", "COMMITTED/RECEIPT", "same original order/fill and financial cash cut", "one genuine loan/read and Writer budget", "S0b actual committed rows and original mandatory replay", "Saved/Q13/boot", "physical retirement", "unsupported debt retained", "terminal HELD on original UNKNOWN reservation"],
    "selectors": [
        "tests/unit/service/test_native_paper_query_lifecycle.py::test_genuine_query_failure_uses_actual_rollback_or_committed_receipt[in_body]",
        "tests/unit/service/test_native_paper_query_lifecycle.py::test_genuine_query_failure_uses_actual_rollback_or_committed_receipt[post_commit]",
        "tests/unit/service/test_native_paper_receiver_reads.py::test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget",
    ],
    "physical_changes": False, "runtime": "UNRUN_PENDING_LINUX", "phase5_complete": False,
}
(e / "SOURCE_FREEZE.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"freeze": sha((e / "SOURCE_FREEZE.json").read_bytes()), "pins": pins, "patch": manifest["artifacts"]["EXISTING_TESTS_ACCOUNTING.patch"], "inverse": manifest["artifacts"]["OUTSIDE_FUNCTIONS_INVERSE_PROOF.json"]}))

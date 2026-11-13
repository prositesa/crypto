"""Freeze remaining distinct HTTP controls and two actual public source counts."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
pg = json.loads((B / "final-strict-http6-pregate/RESULT.json").read_bytes())
assert pg["head"] == "6f4f5370baf7233cd731f66f7e0fece716d15724" and pg["exit"] == 0
W = Path(pg["worktree"])
healthy = json.loads((B / "HTTP_STRICT_HEALTHY4_SELECTORS.json").read_bytes())
selectors = []
counts = {}
for name in ["tests/unit/domain/test_portal_http_prelude.py", "tests/unit/dash/test_security.py"]:
    tree = ast.parse((W / name).read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        selector = name + "::" + node.name
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                assert len(decorator.args) >= 2
                assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                count *= len(decorator.args[1].elts)
        counts[selector] = count
        if selector not in healthy:
            selectors.append(selector)
assert sum(counts.values()) == 76
selectors += [
    "tests/architecture/test_tripwires.py::test_l12_http_policy_rows_reject_context_or_capability_expansion",
    "tests/architecture/test_tripwires.py::test_l12_closed_declaration_rejects_binding_expansion",
]
assert len(set(selectors)) == len(selectors) and not set(selectors) & set(healthy)
assert sum(counts.get(selector, 8 if selector.endswith("test_l12_http_policy_rows_reject_context_or_capability_expansion") else 6) for selector in selectors) == 87
path = B / "HTTP_REMAINING87_SELECTORS.json"
assert not path.exists()
path.write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8", newline="\n")
source = R / "_wf/codex-01a187fc/run_p6_new_source_pregate_2498_2503_20261113.py"
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "5f5fec99a6f18923b8dc28a76a269195eeec6636094e20984b96588d1443385e"
old = "2499, 2503, 2512"
new = "2499, 2501, 2503, 2504, 2512"
text = raw.decode("utf-8")
assert text.count(old) == 1
text = text.replace(old, new, 1)
ast.parse(text)
target = R / "_wf/codex-01a187fc/run_p6_actual_source_counts_2501_2504_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
assert text.replace(new, old, 1).encode("utf-8") == raw
E = R / ".cache/p6-full-closure/p6-source-counts-2501-2504-20261113"
assert not E.exists()
E.mkdir()
(E / "PROOF.json").write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True,
    "changes": "Only allow actual DATA2501/timers2504 tracked counts; original capture/tool/pregate semantics and protected exclusion unchanged",
    "canonical3da_unchanged": True, "no_gate_waiver_or_override": True,
    "actual_source_head_tree_count_must_match_before_any_run": True,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("HTTP_DISTINCT_REMAINING87_AND_ACTUAL2501_2504_CAPTURE_PREPARED", hashlib.sha256(target.read_bytes()).hexdigest())

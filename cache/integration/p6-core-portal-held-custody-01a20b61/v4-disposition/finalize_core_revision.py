"""Publish the revised CACHE core metadata; no runtime or filesystem effects."""

import ast
import hashlib
import json
from pathlib import Path

A = Path(__file__).parent
old_area = A / "initial-core-delivery"
expected_old = {"native_prefix_retirement.py": "adf93f58a4650ce2ad239542b57d061da94839d031ffe72472932e980c844a5b",
                "core_selfcheck.py": "b0a72ee001f3292c2ae70ef0e39f86f89b2451090db48b14ed66ebb4c253354a",
                "CORE_DELIVERY.json": "8decb362a689cc0669ae1d5d9146187f87d1ff70cacf005a58d25a9f233cf8e9",
                "CORE_STATIC.json": "0697432ad00dfec6fee6a34f3297275d1a164db7693b034d25ee4706b37dff1f"}
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert all(sha((old_area / name).read_bytes()) == digest for name, digest in expected_old.items())
old_tree = ast.parse((old_area / "core_selfcheck.py").read_bytes())
new_tree = ast.parse((A / "core_selfcheck.py").read_bytes())
tests = lambda tree: {n.name: n for cls in tree.body if isinstance(cls, ast.ClassDef) for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
old_tests, new_tests = tests(old_tree), tests(new_tree)
assert len(old_tests) == 16 and len(new_tests) == 19 and set(old_tests) <= set(new_tests)
def assertions(node):
    return [ast.dump(call, include_attributes=False) for call in ast.walk(node) if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "self" and call.func.attr.startswith("assert")]
assert all(assertions(node) == assertions(new_tests[name]) for name, node in old_tests.items())
static_raw = (A / "CORE_STATIC.json").read_bytes()
static = json.loads(static_raw)
assert static["status"] == "GREEN" and static["source2_held"]
assert all(sha((A / name).read_bytes()) == digest for name, digest in static["files"].items())
report = json.loads((old_area / "CORE_DELIVERY.json").read_bytes())
report["status"] = "REVISED_CACHE_CORE_FINAL_FOR_COMBINED_LINUX_AND_SAME_REVIEW"
report["files"] = static["files"]
report["static_report_sha256"] = sha(static_raw)
report["api"] = "FixedResources(held_parents, initial_public_facts, *, guard, active)"
report["guard_boundary"] = "Required full guard at native phase/prefix boundaries; required cheap active(timer/held-FD checks) in Prefix construction/check, per-entry preflight, ancestor capture/recheck, retire loops, legacy inventory and DATA restoration. No full global census per file."
report["ancestor_revision"] = "ParentLease keeps every ancestor FD and parent/name/child identity until each actual unlink/rmdir boundary. Rechecking all edges after the cheap active callback refuses a renamed ancestor; no removal follows its old FD outside the held path."
report["mechanics"]["declared"] = 19
report["mechanics"]["original_16_names_and_every_original_assert_call_AST_held"] = True
report["mechanics"]["added"] = sorted(set(new_tests) - set(old_tests))
report["mechanics"]["runtime"] = "UNRUN; same courier owns ONE combined original frozen Linux run"
report["native_active_contract"] = "Coordinator supplies native timer+caller-held Root/run/DATA FD checks, without calling core methods recursively. It admits only the legitimate restoration transition 0:0/0755 -> 0:0/0750 -> original1000:1000/0750; final identity/legacy/metadata verification remains strict. Low-level ordinary mechanics defaults confer no native authority; FixedResources and Prefix require active explicitly."
report["initial_core_preserved"] = {"directory": str(old_area), "files": expected_old}
report["writer"] = "REVISED FINAL RETURNED TO COURIER; no further core/test edits until an actual Linux failure or SAME review finding"
raw = (json.dumps(report, indent=2) + "\n").encode()
(A / "CORE_DELIVERY.json").write_bytes(raw)
print(json.dumps({"delivery_sha256": sha(raw), "core": static["files"], "static_sha256": sha(static_raw), "controls": len(new_tests), "old_16_asserts_exact": True}))

"""AST/byte inverse and frozen source preparation only. Never import product."""
from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
import sys
from types import CodeType

e = Path(__file__).parent
suffix = sys.argv[1] if len(sys.argv) > 1 else ""
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
names = [
    "src/trader/store/repos/paper.py", "src/trader/store/repos/paper_risk.py",
    "src/trader/sys/service/paper_primary_effects.py",
    "tests/unit/store/test_paper_primary_effect_completion_v2_full.py",
]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
defs = lambda tree: {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
methods = lambda node: {part.name: part for part in node.body if isinstance(part, (ast.FunctionDef, ast.AsyncFunctionDef))}
proof = {"status": "SOURCE_PROJECTION_ONLY_RUNTIME_UNRUN", "owner": "/root/recovery_source", "files": {}, "old_nodes": {}, "runtime": "UNRUN_PENDING_LINUX"}
patch = []
trees = {}
for name in names:
    base = e / ("original245c" if name.endswith("/paper.py") else "original") / name
    old = base.read_bytes() if base.exists() else b""
    candidate = (e / "candidate" / name).read_bytes()
    assert not old or (w / name).read_bytes() == old, name
    assert old or not (w / name).exists(), name
    a, b = old.decode("utf-8"), candidate.decode("utf-8")
    before, after = a.splitlines(keepends=True), b.splitlines(keepends=True)
    # Check every unchanged and changed hunk when restoring original bytes.
    chunks = difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes()
    restored = list(after)
    for tag, i, j, k, n in reversed(chunks):
        assert restored[k:n] == after[k:n]
        restored[k:n] = before[i:j]
    assert "".join(restored).encode("utf-8") == old
    tree = ast.parse(b)
    trees[name] = tree
    compile(tree, name, "exec")
    old_defs, new_defs = defs(ast.parse(a)), defs(tree)
    changed = [key for key, value in old_defs.items() if dump(value) != dump(new_defs[key])]
    proof["files"][name] = {"before": sha(old), "after": sha(candidate), "inverse_exact_bytes": True, "changed_old_defs": changed}
    proof["old_nodes"][name] = {"old_count": len(old_defs), "unchanged_count": len(old_defs)-len(changed)}
    if name.endswith("/paper.py"):
        assert changed == ["PaperRepository"]
        om, nm = methods(old_defs["PaperRepository"]), methods(new_defs["PaperRepository"])
        assert [key for key in om if dump(om[key]) != dump(nm[key])] == ["_consume"]
        proof["paper_original_method_AST_exact"] = len(om)-1
    elif name.endswith("/paper_risk.py"):
        assert changed == ["PaperRiskRepository"]
        om, nm = methods(old_defs["PaperRiskRepository"]), methods(new_defs["PaperRiskRepository"])
        assert set(key for key in om if dump(om[key]) != dump(nm[key])) == {
            "_effect_completion_entry", "_finish_effect_event", "primary_effects_pending", "_primary_effect_completions"
        }
        assert set(nm)-set(om) == {"_complete_primary_effects_with_query_pending", "_completion_head", "_completion_queries", "_query_completion_data"}
        # ALL defining V1 and pure V2 functions/classes (48 originals) remain exact.
        proof["risk_original_module_defs_AST_exact"] = len(old_defs)-1
        assert all(ast.get_source_segment(a, value) == ast.get_source_segment(b, new_defs[key]) for key, value in old_defs.items() if key != "PaperRiskRepository")
        proof["risk_original_module_defs_RAW_TEXT_exact"] = len(old_defs)-1
    elif name.endswith("paper_primary_effects.py"):
        assert changed == ["PaperPrimaryEffectReceipt", "complete_primary_effects_pending"]
    patch.extend(difflib.unified_diff(before, after, fromfile="a/"+name, tofile="b/"+name, n=8))

paper_tree = trees[names[0]]
old_tree = ast.parse((e / "original245c" / names[0]).read_text(encoding="utf-8"))
old_publisher = methods(defs(old_tree)["PaperRepository"])["_publish_native_primary_query"]
builder = defs(paper_tree)["_build_primary_query_publish_native_primary_query"]
implementation = next(node for node in builder.body if isinstance(node, ast.ClassDef))
publisher = copy.deepcopy(methods(implementation)["_publish_native_primary_query"])
publisher.decorator_list = []
publisher.args.args[0].annotation = None
assert isinstance(publisher.body[1], ast.If)
assert isinstance(publisher.body[2], ast.Expr) and isinstance(publisher.body[3], ast.Expr)
assert isinstance(publisher.body[4], ast.If)
del publisher.body[1:5]  # Exact additional retained Work/canonical/own-slot gate.

class PublisherProjection(ast.NodeTransformer):
    planned = delivery = boundary = 0
    def visit_Assign(self, node):
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "planned":
                self.planned += 1
                return None
            if node.targets[0].id == "delivery":
                assert isinstance(node.value, ast.Constant) and node.value.value is None
                self.delivery += 1
                return None
        return self.generic_visit(node)
    def visit_Try(self, node):
        if node.finalbody and any(isinstance(part, ast.Call) and isinstance(part.func, ast.Name) and part.func.id == "release" for stmt in node.finalbody for part in ast.walk(stmt)):
            self.boundary += 1
            assert not node.handlers and not node.orelse
            return None
        return self.generic_visit(node)

projection = PublisherProjection()
projected = projection.visit(publisher)
assert (projection.planned, projection.delivery, projection.boundary) == (1, 1, 1)
assert dump(projected) == dump(old_publisher), "original publisher bookkeeping/markers/T0F0/accounting changed"
proof["publisher_projection"] = {"original245c_AST_exact": True, "removed": "new first retained gate + own-method shadow gate; one preFULL identity plan; one actual postappend issue/consume/finally-release block", "original_algorithm_horizons_fingerprints_receipts_error_accounting_math_unchanged": True}

# Actual compiled closures are nonempty; exact role defaults remain explicit.
code = compile(paper_tree, names[0], "exec")
def walk_code(item):
    yield item
    for value in item.co_consts:
        if type(value) is CodeType:
            yield from walk_code(value)
codes = list(walk_code(code))
roles = {}
for name in ("_publish_native_primary_query", "_complete_primary_effects_with_query", "_native_query_completion_inputs", "original"):
    # New published method is the one nested in the private builder; old original
    # class method remains untouched as the inverse witness only.
    matches = [item for item in codes if item.co_name == name and "_build_primary_query" in item.co_qualname]
    if name == "original":
        matches = [item for item in codes if item.co_name == name and "_make_primary_query_completion_family" in item.co_qualname]
    assert len(matches) == 1 and matches[0].co_freevars
    roles[name] = {"qualname": matches[0].co_qualname, "freevars": list(matches[0].co_freevars), "nonempty_original_closure": True}
proof["closed_roles"] = roles

test_tree = trees[names[3]]
selectors = []
for node in test_tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
        selectors.append(names[3] + "::" + node.name)
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                values = ast.literal_eval(decorator.args[0])
                assert "request" not in [value.strip() for value in values.split(",")]
proof["literal_selectors"] = selectors
proof["budget_order"] = {
    "actual_precedent": "Original Risk complete_primary_effect_pending reads/rederives then AuditLog.append_pending/outbox_pending inside caller FULL; no nested transaction.",
    "new": "Same captured original deadline_ns on all read scopes. read_check built once per original publisher/one-use consumer from same captured.deadline_ns; no deadline advance, clock default or renewal. Budget exit checks after pure derivation AND canonical serialization, before DML; same FULL retained; next scope checks actual appended rows/audit/identity.",
    "T0F0": "Original publisher before/trusted fingerprint, same-Writer+unchanged-data_version trust extension and original _sync are exactly retained by publisher projection. Scope exit/re-entry never rewrites those locals. No Q/index trust advance before original replay.",
    "bound": "All debt/SQL/codec/census loops remain under original absolute horizon; per-row SQL checks and original scope-exit check limit cumulative elapsed time. No widening threshold or unbounded off-budget derivation.",
    "Writer_read_budget": "READ_ONLY665; actual audit/outbox DML outside read_budget, within SAME original Writer FULL only.",
}
proof["honest_debt"] = ["All new runtime controls UNRUN_PENDING_LINUX", "PROTECT_FILL typed executor unavailable; original checkpoint/hook outside this slice", "UNKNOWN reservation remains HELD; no ACTIVE/READY grant", "Observed allH1 emitted V1 only; same-publication valid V1+V2 pair impossible by original pureV2 OBSERVED_V1_REQUIRED", "Other whole Phase5 acceptance/gates/release/merge remain Root owned"]
proof["physical_changes"] = False
(e / ("E2_STORE4" + suffix + ".patch")).write_text("".join(patch), encoding="utf-8", newline="\n")
proof["patch_sha256"] = sha((e / ("E2_STORE4" + suffix + ".patch")).read_bytes())
(e / ("E2_SOURCE_PROOF" + suffix + ".json")).write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"proof_sha256": sha((e / ("E2_SOURCE_PROOF" + suffix + ".json")).read_bytes()), "pins": proof["files"], "selectors": selectors}))

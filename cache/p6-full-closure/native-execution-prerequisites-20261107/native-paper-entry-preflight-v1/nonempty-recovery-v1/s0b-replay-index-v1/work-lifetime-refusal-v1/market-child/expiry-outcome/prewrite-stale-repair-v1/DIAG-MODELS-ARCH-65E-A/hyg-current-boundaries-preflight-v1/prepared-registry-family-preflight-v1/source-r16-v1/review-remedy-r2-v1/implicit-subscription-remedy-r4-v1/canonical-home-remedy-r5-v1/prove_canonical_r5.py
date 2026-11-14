from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
import types

R = Path("C:/Users/NSDAA/CRYPTO")
Q = Path("\\\\?\\" + str(R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/prepared-registry-family-preflight-v1/source-r16-v1/review-remedy-r2-v1/implicit-subscription-remedy-r4-v1"))
T = Path(__file__).parent
F = json.loads((Q / "SOURCE_FREEZE_R4_PRETYPE.json").read_text(encoding="utf-8"))
digest = lambda data: hashlib.sha256(data).hexdigest()
new_names = {"_prepared_model_parent_role", "_prepared_model_foreign_home", "_PreparedHomeDict", "test_paper_prepared_original_canonical_home_precedes_candidate_alias_metadata"}

def guarded(node):
    return isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp) and any(isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.target.id == "native_type" for n in ast.walk(node.test))

def old_guard(value):
    return isinstance(value, ast.Compare) and isinstance(value.comparators[0], ast.Subscript) and isinstance(value.comparators[0].value, ast.Name) and value.comparators[0].value.id in {"verifier_shape", "verifier_role", "check_record"}

def tail(test):
    index = next((i for i, n in enumerate(test.values) if old_guard(n)), None)
    return None if index is None else ast.dump(ast.BoolOp(op=ast.Or(), values=test.values[index:]), include_attributes=False)

def collect(tree):
    result = {}
    class Walker(ast.NodeVisitor):
        def __init__(self): self.path = []
        def visit_FunctionDef(self, node):
            self.path.append(node.name)
            self.generic_visit(node)
            self.path.pop()
        visit_AsyncFunctionDef = visit_FunctionDef
        def visit_If(self, node):
            if guarded(node): result.setdefault(tuple(self.path), []).append(node.test)
            self.generic_visit(node)
    Walker().visit(tree)
    return result

class Inverse(ast.NodeTransformer):
    def __init__(self, logical, guards):
        self.logical = logical
        self.guards = guards
        self.path = []
        self.used = {}
    def visit_FunctionDef(self, node):
        if node.name in new_names: return None
        self.path.append(node.name)
        node = self.generic_visit(node)
        if node.name in {"_prepared_engine_carrier", "_prepared_engine_carrier_current", "_prepared_function_current"}:
            node = HelperInverse().visit(node)
        self.path.pop()
        return node
    visit_AsyncFunctionDef = visit_FunctionDef
    def visit_ClassDef(self, node):
        return None if node.name in new_names else self.generic_visit(node)
    def visit_If(self, node):
        if guarded(node):
            path = tuple(self.path)
            index = self.used.get(path, 0)
            original = self.guards[path][index]
            assert tail(original) == tail(node.test), ("all original callee guards retained", path, index)
            self.used[path] = index + 1
            node.test = copy.deepcopy(original)
        return self.generic_visit(node)
    def visit_Import(self, node):
        if self.logical.endswith("/engine.py"):
            node.names = [n for n in node.names if n.name != "sys"]
            if not node.names: return None
        return node
    def visit_ImportFrom(self, node):
        if node.module == "types" and self.logical.endswith(("/engine.py", "test_native_paper_prepared_entry.py")):
            node.names = [n for n in node.names if n.name != "ModuleType"]
        return node
    def visit_AnnAssign(self, node):
        if "test_paper_engine_original_surface_carrier_refuses_matching_model_replacements" in self.path and isinstance(node.target, ast.Name) and node.target.id == "donor":
            return None
        return self.generic_visit(node)
    def visit_Assert(self, node):
        if "test_paper_engine_original_surface_carrier_refuses_matching_model_replacements" in self.path and any(isinstance(n, ast.Name) and n.id == "donor" for n in ast.walk(node)):
            return None
        return self.generic_visit(node)
    def visit_Name(self, node):
        if "test_paper_engine_original_surface_carrier_refuses_matching_model_replacements" in self.path and node.id == "donor":
            return ast.copy_location(ast.Name(id="_prepared_verifier_code_donor", ctx=node.ctx), node)
        return node

class HelperInverse(ast.NodeTransformer):
    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name):
            if node.target.id == "kind":
                return ast.copy_location(ast.Assign(targets=[node.target], value=node.value), node)
            if node.target.id == "native_tuple":
                return None
        return self.generic_visit(node)
    def visit_Name(self, node):
        if node.id == "native_tuple" and isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.parse("().__class__", mode="eval").body, node)
        return node
    def visit_If(self, node):
        if isinstance(node.test, ast.BoolOp):
            added = ast.dump(ast.parse("kind(records[0][0].__dict__) is not {}.__class__", mode="eval").body, include_attributes=False)
            node.test.values = [value for value in node.test.values if ast.dump(value, include_attributes=False) != added]
        if isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Constant) and node.test.left.value == "_prepared_original_carrier":
            return None
        if isinstance(node.test, ast.BoolOp) and any(isinstance(n, ast.Constant) and n.value == "__wrapped__" for n in ast.walk(node.test)) and not any(isinstance(n, ast.Name) and n.id == "records" for n in ast.walk(node.test)):
            return None
        return self.generic_visit(node)
    def visit_Assign(self, node):
        name = node.targets[0].id if isinstance(node.targets[0], ast.Name) else None
        if name == "inner" and isinstance(node.value, ast.Subscript):
            node.value = ast.parse('public.__dict__.get("__wrapped__")', mode="eval").body
        if name == "carrier" and isinstance(node.value, ast.Subscript):
            node.value = ast.parse('retained.get("_prepared_original_carrier")', mode="eval").body
        return self.generic_visit(node)
    def visit_Compare(self, node):
        if isinstance(node.left, ast.Call) and isinstance(node.left.func, ast.Name) and node.left.func.id == "kind" and len(node.left.args) == 1 and isinstance(node.left.args[0], ast.Attribute) and node.left.args[0].attr == "cls":
            node.comparators = [ast.Name(id="kind", ctx=ast.Load())]
        return self.generic_visit(node)

rows = []
patches = []
guard_count = 0
for row in F["files"]:
    logical = row["logical"]
    before = Path(row["immutable_path"]).read_bytes()
    after = (T / "candidate" / logical).read_bytes()
    assert digest(before) == row["sha256"]
    base_tree = ast.parse(before.decode("utf-8"))
    tree = ast.parse(after.decode("utf-8"))
    guards = collect(base_tree)
    actual = collect(tree)
    assert {p: len(v) for p, v in guards.items()} == {p: len(v) for p, v in actual.items()}
    for path, tests in actual.items():
        for test in tests:
            text = ast.unparse(test)
            assert "defining_home := (lambda: None).__globals__" in text
            assert "preparation_home := canonical_source.__dict__" in text
            assert 'module_cache.get("trader.risk.paper_prepared")' in text or "module_cache.get('trader.risk.paper_prepared')" in text
            assert "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" in text
            assert "canonical_parent" in text and "canonical_native" in text
            assert not any(isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.target.id == "preparation_home" and not (isinstance(n.value, ast.Attribute) and isinstance(n.value.value, ast.Name) and n.value.value.id == "canonical_source") for n in ast.walk(test))
            assert not any(isinstance(n, ast.Call) and (isinstance(n.func, ast.Name) and n.func.id == "sys_frame" or isinstance(n.func, ast.Attribute) and n.func.attr == "_getframe") for n in ast.walk(test))
            callbacks = [i for i, value in enumerate(test.values) if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Subscript) and any(isinstance(c, ast.Name) and c.id == "parent_metadata" for c in ast.walk(n.func)) for n in ast.walk(value))]
            joins = [i for i, value in enumerate(test.values) if "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" in ast.unparse(value)]
            assert callbacks and joins and max(joins) < min(callbacks)
            guard_count += 1
    inverse = Inverse(logical, guards)
    restored = ast.fix_missing_locations(inverse.visit(copy.deepcopy(tree)))
    assert ast.dump(restored, include_attributes=False) == ast.dump(base_tree, include_attributes=False), logical
    nd = list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True)))
    assert "".join(difflib.restore(nd, 1)).encode("utf-8") == before
    assert "".join(difflib.restore(nd, 2)).encode("utf-8") == after
    patches.extend(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="r4/" + logical, tofile="r5/" + logical))
    rows.append({"logical": logical, "before_sha256": digest(before), "after_sha256": digest(after), "bytes": len(after), "whole_AST_inverse": True, "whole_RAW_patch_inverse": True})
assert guard_count == 11, guard_count
# Interpreter builtin metadata only; no product imports/entry execution.
assert type.__mro__[0] is type and tuple.__mro__[0] is tuple
assert (lambda: None).__class__.__mro__[0] is types.FunctionType
patch = "".join(patches).encode("utf-8")
with (T / "R5_CANONICAL_HOME_ONLY.patch").open("xb") as h: h.write(patch)
selectors = []
count = 0
for row in F["files"]:
    if not row["logical"].startswith("tests/"): continue
    for node in ast.parse((T / "candidate" / row["logical"]).read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"): continue
        cases = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                names = ast.literal_eval(decorator.args[0])
                names = [s.strip() for s in names.split(",")] if isinstance(names, str) else names
                assert "request" not in names
                cases *= len(ast.literal_eval(decorator.args[1]))
        count += cases
        selectors.append({"selector": row["logical"] + "::" + node.name, "literal_cases": cases})
assert count == 58, count
selection = {"status": "LITERAL_AST_ONLY", "all_cases": count, "R5_new_cases": 3, "R4_new_cases": 10, "prior_R2_new_cases": 21, "reserved_request": [], "selectors": selectors, "runtime": "UNRUN_PENDING_LINUX"}
data = (json.dumps(selection, indent=2) + "\n").encode("utf-8")
with (T / "SELECTORS_R5.json").open("xb") as h: h.write(data)
proof = {"status": "PASS_SOURCE_ONLY", "rows": rows, "all_11_native_prefixes_canonical_before_first_parent_callback": True, "all_original_R4_tail_guards_exact": True, "candidate_home_not_a_source": True, "no_getframe_invocation": True, "intrinsic_same_objects": ["type.__mro__[0] IS type", "tuple.__mro__[0] IS tuple", "fresh literal FunctionType.__mro__[0] IS FunctionType"], "Source_ABI_reused_R4": "Surface4/row3/weakpair2/origin2/EngineMetadata2/Native9-10-4-8 unchanged", "specific_exceptions": ["Replace only unsafe candidate-home native prefix with fresh defining namespace, actual sys builtin-self metadata, canonical module dictionaries and earlier Native parent-metadata counterpart identity BEFORE callbacks", "Existing Source helper local kind annotation changes only typing; native tuple local alias is same actual native tuple class", "Two missing-key guards preserve same error before actual fn/carrier dictionary [] value to avoid Optional typing, plus exact native function dict check before new __wrapped__ lookup; no getter callback", "New Engine imports sys+ModuleType only, no architecture backedge", "One test donor checked object binding before actual FunctionType record, same object/oracles", "New hostile MODEL3 alias/mapping controls appended; all original55 test oracles retained"], "patch_sha256": digest(patch), "selectors_sha256": digest(data), "R4_scope_proof_reused": "8cf0a94487e45b4831db2d779c8daa687784677da4b75755f38f5904901f026d", "R4_review_retained_OPEN": "69d981abb267577f92a52583d0f79cea472bfbd606bebf5ce1aefe22649516fa", "runtime": "UNRUN_PENDING_LINUX", "mypy": "UNRUN_R5"}
proof_data = (json.dumps(proof, indent=2) + "\n").encode("utf-8")
with (T / "R5_CANONICAL_SCOPE_PROOF.json").open("xb") as h: h.write(proof_data)
print(json.dumps({"status": "PASS_SOURCE_ONLY", "proof_sha256": digest(proof_data), "patch_sha256": digest(patch), "selectors_sha256": digest(data), "all_cases": count}))

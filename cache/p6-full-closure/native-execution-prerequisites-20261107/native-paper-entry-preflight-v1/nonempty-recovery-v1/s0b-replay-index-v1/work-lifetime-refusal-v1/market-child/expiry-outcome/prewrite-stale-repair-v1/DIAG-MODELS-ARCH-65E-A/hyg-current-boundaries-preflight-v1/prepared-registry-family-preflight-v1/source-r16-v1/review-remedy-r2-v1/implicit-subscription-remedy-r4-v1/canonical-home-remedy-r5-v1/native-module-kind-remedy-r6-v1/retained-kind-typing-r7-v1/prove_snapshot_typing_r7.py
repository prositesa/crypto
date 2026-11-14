from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
U = Path("\\\\?\\" + str(R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/prepared-registry-family-preflight-v1/source-r16-v1/review-remedy-r2-v1/implicit-subscription-remedy-r4-v1/canonical-home-remedy-r5-v1/native-module-kind-remedy-r6-v1"))
V = Path(__file__).parent
F = json.loads((U / "SOURCE_FREEZE_R6_PRETYPE.json").read_text(encoding="utf-8"))
digest = lambda data: hashlib.sha256(data).hexdigest()
classifiers = {"_prepared_is_tuple", "_prepared_is_function", "_prepared_is_method", "_prepared_is_function_record"}
new_tests = {"_prepared_late_module_kind", "test_paper_prepared_module_kind_snapshot_is_same_subject_after_original_check"}

def guard(n):
    return isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp) and any(isinstance(v, ast.NamedExpr) and isinstance(v.target, ast.Name) and v.target.id == "native_type" for v in ast.walk(n.test))

def guarded_tail(n):
    vals = n.values
    index = next((i for i, v in enumerate(vals) if isinstance(v, ast.Compare) and isinstance(v.comparators[0], ast.Subscript) and isinstance(v.comparators[0].value, ast.Name) and v.comparators[0].value.id in {"verifier_shape", "verifier_role", "check_record"}), None)
    return None if index is None else ast.dump(ast.BoolOp(op=ast.Or(), values=vals[index:]), include_attributes=False)

def collect(tree):
    result = {}
    class Walker(ast.NodeVisitor):
        def __init__(self): self.path = []
        def visit_FunctionDef(self, node):
            self.path.append(node.name);self.generic_visit(node);self.path.pop()
        visit_AsyncFunctionDef = visit_FunctionDef
        def visit_If(self, node):
            if guard(node): result.setdefault(tuple(self.path), []).append(node.test)
            self.generic_visit(node)
    Walker().visit(tree)
    return result

class Inverse(ast.NodeTransformer):
    def __init__(self, logical, original, guards):
        self.logical = logical
        self.original = original
        self.guards = guards
        self.path = []
        self.count = {}
    def visit_FunctionDef(self, node):
        if node.name in classifiers | new_tests: return None
        if node.name == "_prepared_engine_carrier_current":
            return copy.deepcopy(self.original[node.name])
        self.path.append(node.name)
        node = self.generic_visit(node)
        self.path.pop()
        return node
    visit_AsyncFunctionDef = visit_FunctionDef
    def visit_If(self, node):
        if guard(node):
            path = tuple(self.path)
            index = self.count.get(path, 0)
            old = self.guards[path][index]
            assert guarded_tail(old) == guarded_tail(node.test), ("all old callee guards held", path, index)
            self.count[path] = index + 1
            node.test = copy.deepcopy(old)
        return self.generic_visit(node)
    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.target.id in {"_PREPARED_NATIVE_TYPE", "_PREPARED_NATIVE_TUPLE"}: return None
        if isinstance(node.target, ast.Name) and node.target.id == "result" and "_PreparedSysProxy" not in self.path and "__getattribute__" in self.path:
            return node
        return self.generic_visit(node)
    def visit_ImportFrom(self, node):
        if node.module == "typing":
            node.names = [name for name in node.names if name.name != "TypeIs"]
            if not node.names: return None
        if self.logical.endswith("/engine.py") and node.module == "collections.abc":
            node.names = [name for name in node.names if not (name.name == "Callable" and name.asname is None)]
            if not node.names: return None
        if self.logical.endswith("/engine.py") and node.module == "contextlib" and any(name.name == "AbstractAsyncContextManager" for name in node.names):
            # Restore the original TYPE_CHECKING Callable import immediately before
            # the pre-existing contextlib import, without moving runtime declarations.
            return [ast.ImportFrom(module="collections.abc", names=[ast.alias(name="Callable")], level=0), node]
        return node
    def visit_Import(self, node):
        if self.logical.startswith("tests/"):
            node.names = [name for name in node.names if name.name != "dis"]
            if not node.names: return None
        return node
    def visit_Assign(self, node):
        if self.logical.endswith("native_paper.py") and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "names" and isinstance(node.value, ast.Tuple):
            node.value.elts = [v for v in node.value.elts if not isinstance(v, ast.Constant) or v.value not in classifiers]
        return self.generic_visit(node)
    def visit_ClassDef(self, node):
        if node.name == "_PreparedSysProxy":
            # Sole precise typed result local is erased to the old same native read.
            for function in node.body:
                if isinstance(function, ast.FunctionDef) and function.name == "__getattribute__":
                    assert isinstance(function.body[-2], ast.AnnAssign) and function.body[-2].target.id == "result"
                    assert isinstance(function.body[-1], ast.Return) and function.body[-1].value.id == "result"
                    function.body[-2:] = [ast.Return(value=function.body[-2].value)]
            return node
        return self.generic_visit(node)

rows = []
patches = []
all_guards = 0
for row in F["files"]:
    logical = row["logical"]
    before = Path(row["immutable_path"]).read_bytes()
    after = (V / "candidate" / logical).read_bytes()
    assert digest(before) == row["sha256"]
    base = ast.parse(before.decode("utf-8"))
    current = ast.parse(after.decode("utf-8"))
    old_guards = collect(base)
    new_guards = collect(current)
    assert {k:len(v) for k,v in old_guards.items()} == {k:len(v) for k,v in new_guards.items()}
    for path, guards in new_guards.items():
        for test in guards:
            values = test.values
            first = ast.unparse(values[0])
            second = ast.unparse(values[1])
            assert "_PREPARED_NATIVE_TYPE" in first and "is not ().__class__.__class__" in first
            assert "_PREPARED_NATIVE_TUPLE" in second and "is not ().__class__" in second
            assignments = [n for n in ast.walk(test) if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.target.id == "module_kind"]
            assert len(assignments) == 1 and isinstance(assignments[0].value, ast.Name) and assignments[0].value.id == "ModuleType"
            globals_after_snapshot = [n for n in ast.walk(test) if isinstance(n, ast.Name) and n.id == "ModuleType"]
            assert len(globals_after_snapshot) == 1, path
            assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "sys_frame" for n in ast.walk(test))
            text = ast.unparse(test)
            assert "canonical_source.__dict__" in text and "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" in text
            all_guards += 1
    defs = {n.name:n for n in base.body if isinstance(n, ast.FunctionDef)}
    restored = Inverse(logical, defs, old_guards).visit(copy.deepcopy(current))
    assert ast.dump(base, include_attributes=False) == ast.dump(restored, include_attributes=False), logical
    nd = list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True)))
    assert "".join(difflib.restore(nd, 1)).encode("utf-8") == before
    assert "".join(difflib.restore(nd, 2)).encode("utf-8") == after
    patches.extend(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="r6/" + logical, tofile="r7/" + logical))
    rows.append({"logical":logical,"before_sha256":digest(before),"after_sha256":digest(after),"bytes":len(after),"whole_AST_inverse":True,"whole_RAW_patch_inverse":True})
assert all_guards == 11
prepared = ast.parse((V / "candidate/src/trader/risk/paper_prepared.py").read_text(encoding="utf-8"))
defined = {n.name for n in prepared.body if isinstance(n, ast.FunctionDef)}
assert classifiers <= defined
native = ast.parse((V / "candidate/src/trader/risk/native_paper.py").read_text(encoding="utf-8"))
collector = next(n for n in native.body if isinstance(n, ast.FunctionDef) and n.name == "_operating_preparation_data")
names = next(n.value for n in collector.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "names")
assert classifiers <= set(ast.literal_eval(names))
# Classifiers consume no map/registry/issuer. Method/tuple/function classification
# is exact native kind only; record classification compares all seven actual fields.
classifier_text = "\n".join(ast.unparse(n) for n in prepared.body if isinstance(n, ast.FunctionDef) and n.name in classifiers)
assert not any(word in classifier_text for word in ("issued", "loans", "leases", "current_task", "getframe"))
patch = "".join(patches).encode("utf-8")
with (V / "R7_SNAPSHOT_AND_TYPING_ONLY.patch").open("xb") as h: h.write(patch)
selections = []
count = 0
for row in F["files"]:
    if not row["logical"].startswith("tests/"):continue
    for n in ast.parse((V / "candidate" / row["logical"]).read_text(encoding="utf-8")).body:
        if not isinstance(n, ast.FunctionDef) or not n.name.startswith("test_"):continue
        cases=1
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
                names=ast.literal_eval(d.args[0]);names=[v.strip() for v in names.split(",")] if isinstance(names,str) else names
                assert "request" not in names
                cases*=len(ast.literal_eval(d.args[1]))
        count+=cases;selections.append({"selector":row["logical"]+"::"+n.name,"literal_cases":cases})
assert count==62,count
sel={"status":"LITERAL_AST_ONLY","all_cases":count,"R7_new_cases":2,"reserved_request":[],"selectors":selections,"runtime":"UNRUN_PENDING_LINUX"}
sel_data=(json.dumps(sel,indent=2)+"\n").encode("utf-8")
with (V/"SELECTORS_R7.json").open("xb") as h:h.write(sel_data)
proof={"status":"PASS_SOURCE_ONLY","rows":rows,"all11_module_kind_snapshot_only_one_global_read":True,"native_type_tuple_values_literal_identity_before_first_use":True,"truthful_TypeIs_after_originalNative_and_enrolled_all4":True,"original_callee_guard_tails_exact":True,"canonical_module_and_CPython_kind_guards_held":True,"specific_exceptions":["Used immutable type/tuple scalar aliases are held and compared IS fresh native literals before use, no caller helper nomination","None/key-presence guards refine exact native namespace reads and preserve same refusal; no predicate/error/debt removal","ModuleType subject loaded exactly once; flags/name/MRO/kind checks use the same checked local","Only new carrier DATA validator is factored into truthful pure structural TypeIs helpers, all included in existing earlier Native census before call; no issuer/registry/grant","Precise dict[str,object] carrier slots and same-native MODEL return local; runtime Callable import needed in Engine instead of TYPE_CHECKING, no old business body/API changes","Two actual late LINE-injection subject controls appended, donor0+restoration; prior60oracles held"],"ABI":"Surface4/row3/EngineMetadata2/callback-free issuedweakpair2/origin2/Native9-10-4-8 unchanged","R6_scope_reused":"0e40fd02e3fa7515c2281c659e9c849d689e2f9de1f92906e9449a2c1801f3a4","retained_R6_actual_type_RED321":"57c691e4a23c62255082960922eab986340dd081a83ca546ff53ffd076b0cbec","patch_sha256":digest(patch),"selectors_sha256":digest(sel_data),"runtime":"UNRUN_PENDING_LINUX","typing":"UNRUN_R7"}
data=(json.dumps(proof,indent=2)+"\n").encode("utf-8")
with (V/"R7_SNAPSHOT_TYPING_SCOPE_PROOF.json").open("xb") as h:h.write(data)
print(json.dumps({"status":"PASS_SOURCE_ONLY","proof_sha256":digest(data),"patch_sha256":digest(patch),"selectors_sha256":digest(sel_data),"all_cases":count}))

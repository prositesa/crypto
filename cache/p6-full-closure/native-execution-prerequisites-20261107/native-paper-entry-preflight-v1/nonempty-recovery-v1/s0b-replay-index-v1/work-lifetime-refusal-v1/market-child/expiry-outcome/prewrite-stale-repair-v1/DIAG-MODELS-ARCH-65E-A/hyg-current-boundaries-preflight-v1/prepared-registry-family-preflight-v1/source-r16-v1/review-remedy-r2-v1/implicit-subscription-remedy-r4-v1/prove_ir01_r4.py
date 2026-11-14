from pathlib import Path
import ast
import copy
import difflib
import dis
import hashlib
import json
import types

R = Path("C:/Users/NSDAA/CRYPTO")
D = Path("\\\\?\\" + str(R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/prepared-registry-family-preflight-v1/source-r16-v1/review-remedy-r2-v1"))
Q = Path(__file__).parent
F = json.loads((D / "SOURCE_FREEZE_PRETYPE_R2.json").read_text(encoding="utf-8"))
digest = lambda data: hashlib.sha256(data).hexdigest()
old_nodes = {}
for row in F["files"]:
    tree = ast.parse(Path(row["immutable_path"]).read_text(encoding="utf-8"))
    old_nodes[row["logical"]] = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_helpers = {"_prepared_engine_carrier", "_prepared_engine_carrier_current", "_PreparedRoleProxy", "_prepared_model_function_record", "test_paper_prepared_role_shape_refuses_before_implicit_subscription", "test_paper_engine_role_shape_refuses_before_implicit_subscription", "test_paper_engine_original_surface_carrier_refuses_matching_model_replacements"}
new_roles = {"_ENGINE_METADATA_CHECK", "_engine_metadata_origin", "_prepared_engine_carrier", "_prepared_engine_carrier_current"}
aliases = {"admission_verifier", "retained_verifier"}

def original_guard(value):
    if not isinstance(value, ast.Compare) or len(value.comparators) != 1:
        return False
    right = value.comparators[0]
    return isinstance(right, ast.Subscript) and isinstance(right.value, ast.Name) and right.value.id in {"verifier_shape", "verifier_role", "check_record"} and (isinstance(value.left, ast.Name) and value.left.id in {"verifier", "check"} or isinstance(value.left, ast.NamedExpr) and value.left.target.id in aliases)

class Inverse(ast.NodeTransformer):
    def __init__(self, logical):
        self.logical = logical
        self.native_guards = 0
        self.source_origin_guard = 0
    def visit_FunctionDef(self, node):
        if node.name in new_helpers:
            return None
        if node.name == "_prepared_function_current":
            return copy.deepcopy(old_nodes[self.logical][node.name])
        return self.generic_visit(node)
    visit_AsyncFunctionDef = visit_FunctionDef
    def visit_ClassDef(self, node):
        if node.name in new_helpers:
            return None
        return self.generic_visit(node)
    def visit_ImportFrom(self, node):
        if node.module == "types" and self.logical.endswith(("paper_prepared.py", "test_native_paper_prepared_entry.py")):
            node.names = [n for n in node.names if n.name != "MethodType"]
        return node
    def visit_Name(self, node):
        if node.id in aliases:
            node.id = "verifier"
        return node
    def visit_NamedExpr(self, node):
        if isinstance(node.target, ast.Name) and node.target.id in aliases:
            return ast.copy_location(ast.Name(id="verifier", ctx=ast.Load()), node)
        return self.generic_visit(node)
    def visit_If(self, node):
        if isinstance(node.test, ast.BoolOp):
            values = node.test.values
            indexes = [i for i, value in enumerate(values) if original_guard(value)]
            if indexes and indexes[0] > 0:
                node.test.values = values[indexes[0]:]
                self.native_guards += 1
            elif not indexes and any(isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.target.id == "native_type" for n in ast.walk(node.test)):
                self.source_origin_guard += 1
                return None
        return self.generic_visit(node)
    def visit_Expr(self, node):
        value = node.value
        if isinstance(value, ast.Call):
            if isinstance(value.func, ast.Name) and value.func.id == "_prepared_engine_carrier_current":
                return None
            if isinstance(value.func, ast.Attribute) and value.func.attr == "__setattr__" and any(isinstance(n, ast.Constant) and n.value == "_prepared_original_carrier" for n in value.args):
                return None
        return self.generic_visit(node)
    def visit_Assign(self, node):
        if self.logical.endswith("native_paper.py"):
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "registry_names":
                node.value.elts = [x for x in node.value.elts if x.value != "MethodType"]
            if isinstance(target, ast.Name) and target.id == "names" and isinstance(node.value, ast.Tuple):
                node.value.elts = [x for x in node.value.elts if not isinstance(x, ast.Constant) or x.value not in new_roles]
        return self.generic_visit(node)
    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == "_surface" and len(node.args) == 2 and isinstance(node.args[1], ast.Tuple) and len(node.args[1].elts) == 1 and isinstance(node.args[1].elts[0], ast.Constant) and node.args[1].elts[0].value == "_prepared_original_carrier":
            node.args = node.args[:1]
        return self.generic_visit(node)
    def visit_comprehension(self, node):
        if self.logical.endswith("native_paper.py") and isinstance(node.target, ast.Tuple):
            node.ifs = [v for v in node.ifs if ast.dump(v, include_attributes=False) != ast.dump(ast.parse("type(kind) is type", mode="eval").body, include_attributes=False)]
        return self.generic_visit(node)

rows = []
patches = []
for row in F["files"]:
    logical = row["logical"]
    before = Path(row["immutable_path"]).read_bytes()
    assert digest(before) == row["sha256"]
    after = (Q / "candidate" / logical).read_bytes()
    base_tree = ast.parse(before.decode("utf-8"))
    tree = ast.parse(after.decode("utf-8"))
    inverse = Inverse(logical)
    restored_tree = ast.fix_missing_locations(inverse.visit(copy.deepcopy(tree)))
    assert ast.dump(restored_tree, include_attributes=False) == ast.dump(base_tree, include_attributes=False), logical
    # A whole raw patch is independently reversible with checked context.
    delta = list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True)))
    assert "".join(difflib.restore(delta, 1)).encode("utf-8") == before
    assert "".join(difflib.restore(delta, 2)).encode("utf-8") == after
    patches.extend(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="dc54/" + logical, tofile="r4/" + logical))
    compile(tree, logical, "exec")
    compile(restored_tree, logical, "exec")
    rows.append({"logical": logical, "before_sha256": digest(before), "after_sha256": digest(after), "bytes": len(after), "whole_AST_inverse": True, "whole_RAW_patch_inverse": True, "new_intrinsic_native_prefixes": inverse.native_guards, "origin_pre_read_native_prefix": inverse.source_origin_guard})
prepared = ast.parse((Q / "candidate/src/trader/risk/paper_prepared.py").read_text(encoding="utf-8"))
defs = {n.name: n for n in prepared.body if isinstance(n, ast.FunctionDef)}
surface_decl = defs["_declare_native_paper_entry_engine"]
calls = [n for n in ast.walk(surface_decl) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_surface"]
assert len(calls) == 1 and ast.literal_eval(calls[0].args[1]) == ("_prepared_original_carrier",)
# These OLD ABI bodies and fields remain raw AST exact on dc54.
base = ast.parse(Path(F["files"][0]["immutable_path"]).read_text(encoding="utf-8"))
base_classes = {n.name: n for n in base.body if isinstance(n, ast.ClassDef)}
classes = {n.name: n for n in prepared.body if isinstance(n, ast.ClassDef)}
assert ast.dump(classes["_Surface"], include_attributes=False) == ast.dump(base_classes["_Surface"], include_attributes=False)
completion = defs["_make_engine_completion"]
origin = next(n for n in completion.body if isinstance(n, ast.FunctionDef) and n.name == "origin")
complete = next(n for n in completion.body if isinstance(n, ast.FunctionDef) and n.name == "complete")
issued_assign = [n for n in ast.walk(complete) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "issued" for t in n.targets)]
assert len(issued_assign) == 1 and isinstance(issued_assign[0].value, ast.Tuple) and len(issued_assign[0].value.elts) == 2
assert all(isinstance(call, ast.Call) and len(call.args) == 1 for call in issued_assign[0].value.elts)
# New pure comparison helper calls only fresh literal-derived native type/tuple len.
predicate_code = compile(ast.Module(body=[defs["_prepared_function_current"]], type_ignores=[]), "<predicate>", "exec")
code = next(c for c in predicate_code.co_consts if isinstance(c, types.CodeType) and c.co_name == "_prepared_function_current")
instructions = list(dis.get_instructions(code))
assert not code.co_freevars
assert not [i for i in instructions if i.opname in {"LOAD_GLOBAL", "LOAD_NAME"}]
new_selectors = []
all_count = new_count = 0
reserved = []
for row in F["files"]:
    if not row["logical"].startswith("tests/"):
        continue
    tree = ast.parse((Q / "candidate" / row["logical"]).read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                names = ast.literal_eval(decorator.args[0])
                names = [n.strip() for n in names.split(",")] if isinstance(names, str) else names
                if "request" in names: reserved.append(node.name)
                count *= len(ast.literal_eval(decorator.args[1]))
        all_count += count
        if node.name not in old_nodes[row["logical"]]:
            new_count += count
        new_selectors.append({"selector": row["logical"] + "::" + node.name, "literal_cases": count, "new_R4": node.name in new_helpers})
assert not reserved
assert all_count == 55 and new_count == 10, (all_count, new_count)
patch = "".join(patches).encode("utf-8")
with (Q / "IR01_REPAIR_ONLY.patch").open("xb") as h: h.write(patch)
selectors = {"status": "AST_LITERAL_ONLY_NO_COLLECTION", "selectors": new_selectors, "all_cases": all_count, "new_R4_cases": new_count, "prior_R2_new_cases": 21, "reserved_request": reserved, "runtime": "UNRUN_PENDING_LINUX"}
selector_bytes = (json.dumps(selectors, indent=2) + "\n").encode("utf-8")
with (Q / "SELECTORS_R4.json").open("xb") as h: h.write(selector_bytes)
proof = {"status": "PASS_SOURCE_ONLY", "baseline": "dc54ab06ed208a65fc9ea04b67c817fde28f1a3c3cf55a8ac4f836f5f38c2036", "original_body_proof_reused": "42f6e06a84e420b7e6c53c05842101f7a358bd43987a84e3e50994589a0d1577", "rows": rows, "ABI": {"Surface_fields": 4, "Surface_functions_row": 3, "issued_weak_pair": 2, "origin_return": 2, "EngineMetadata_fields": 2, "Native_DATA": 9, "issued_with_original_token": 10, "operations": 4, "named_roles": 8}, "old_Surface_whole_AST_exact": True, "issued_weakrefs_callback_free": True, "carrier_capture": "Existing optional _surface fields explicitly includes original carrier before metadata issue. Existing private issued Surface weakref retains original slot pointer; actual class attr pointer checked before readonly MethodType payload/full Fn7.", "native_before_foreign": "Literal-derived native kind/tuple shape before subscriptions. Existing parent metadata/issued require, original Native check+require+preparation_current run before new verifier/current. Engine then calls original Native-censed Source origin before checker/ctor.", "new_predicate": {"freevars": list(code.co_freevars), "global_name_loads": [], "CALL_count": sum(i.opname == "CALL" for i in instructions), "BINARY_subscription_count": sum(i.opname in {"BINARY_SUBSCR", "BINARY_OP"} and (i.opname == "BINARY_SUBSCR" or i.argrepr == "[]") for i in instructions), "claim": "Prior zero-CALL was insufficient historical proof; fresh literal-derived native type calls plus exact tuple/arity checks protect implicit subscription."}, "scope_exceptions": ["Native alias/class census additions only", "Existing Source declaration optionalfields adds carrier name", "New intrinsic parent/Native prefix before old guards and origin metadata read", "New-only Source readonly carrier construction/validation helpers after Native auth", "Postawait sameobject aliases preserve every None/default guard", "Native class comprehension exact-type narrowing after preexisting full type refusal", "New hostileMODEL controls appended, MethodType import only"], "cycle": "Class -> carrier -> Fn7 functions -> module metadata -> Surface -> class is a metadata cycle. Existing private issued map has only weak keys+weak pair values, no global strong owner; no Runtime/Task/intent/financial debt retained by carrier payload. Callback-free weakref behavior preserved.", "patch_sha256": digest(patch), "selectors_sha256": digest(selector_bytes), "runtime": "UNRUN_PENDING_LINUX", "mypy": "UNRUN_FINAL_SOURCE_REPAIR", "independent_review": "b163 IR01 remains historical OPEN until new exact delta review"}
data = (json.dumps(proof, indent=2) + "\n").encode("utf-8")
with (Q / "IR01_SCOPE_AND_INTRINSIC_PROOF.json").open("xb") as h: h.write(data)
print(json.dumps({"status": proof["status"], "proof_sha256": digest(data), "patch_sha256": digest(patch), "selectors_sha256": digest(selector_bytes), "all_cases": all_count, "new_cases": new_count}))

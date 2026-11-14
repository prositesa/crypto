from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
import types

R = Path("C:/Users/NSDAA/CRYPTO")
T = Path("\\\\?\\" + str(R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/prepared-registry-family-preflight-v1/source-r16-v1/review-remedy-r2-v1/implicit-subscription-remedy-r4-v1/canonical-home-remedy-r5-v1"))
U = Path(__file__).parent
F = json.loads((T / "SOURCE_FREEZE_R5_PRETYPE.json").read_text(encoding="utf-8"))
digest = lambda data: hashlib.sha256(data).hexdigest()
guard = ast.parse('(native_type(ModuleType) is not ().__class__.__class__.__mro__[0] or not ModuleType.__flags__ & (1 << 8) or ModuleType.__flags__ & (1 << 9) or ModuleType.__name__ != "module" or ModuleType.__mro__.__len__() != ("module", "object").__len__() or ModuleType.__mro__[1] is not ().__class__.__base__)', mode="eval").body.values
guard_dump = [ast.dump(v, include_attributes=False) for v in guard]
new_names = {"_PreparedSysProxy", "test_paper_prepared_builtin_module_kind_precedes_nominated_sys_getter"}
class Inverse(ast.NodeTransformer):
    def __init__(self): self.count = 0
    def visit_ClassDef(self, node):
        return None if node.name in new_names else self.generic_visit(node)
    def visit_FunctionDef(self, node):
        return None if node.name in new_names else self.generic_visit(node)
    def visit_If(self, node):
        if isinstance(node.test, ast.BoolOp):
            values = node.test.values
            start = next((i for i, value in enumerate(values) if ast.dump(value, include_attributes=False) == guard_dump[0]), None)
            if start is not None:
                assert [ast.dump(v, include_attributes=False) for v in values[start:start + len(guard)]] == guard_dump
                next_value = values[start + len(guard)]
                assert any(isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.target.id == "sys_module" for n in ast.walk(next_value))
                self.count += 1
                node.test.values = values[:start] + values[start + len(guard):]
        return self.generic_visit(node)
rows = []
patches = []
total = 0
for row in F["files"]:
    logical = row["logical"]
    before = Path(row["immutable_path"]).read_bytes()
    after = (U / "candidate" / logical).read_bytes()
    assert digest(before) == row["sha256"]
    original = ast.parse(before.decode("utf-8"))
    current = ast.parse(after.decode("utf-8"))
    inverse = Inverse()
    restored = inverse.visit(copy.deepcopy(current))
    assert ast.dump(original, include_attributes=False) == ast.dump(restored, include_attributes=False), logical
    total += inverse.count
    nd = list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True)))
    assert "".join(difflib.restore(nd, 1)).encode("utf-8") == before
    assert "".join(difflib.restore(nd, 2)).encode("utf-8") == after
    patches.extend(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="r5/" + logical, tofile="r6/" + logical))
    rows.append({"logical": logical, "before_sha256": digest(before), "after_sha256": digest(after), "bytes": len(after), "whole_AST_inverse": True, "whole_RAW_patch_inverse": True, "new_guard_sites": inverse.count})
assert total == 11, total
# Pure standard interpreter metadata only, no product import/callback execution.
assert type(types.ModuleType) is type
assert types.ModuleType.__flags__ & (1 << 8)
assert not types.ModuleType.__flags__ & (1 << 9)
assert types.ModuleType.__name__ == "module"
assert types.ModuleType.__mro__ == (types.ModuleType, object)
patch = "".join(patches).encode("utf-8")
with (U / "R6_NATIVE_MODULE_KIND_ONLY.patch").open("xb") as h: h.write(patch)
selectors = []
count = 0
for row in F["files"]:
    if not row["logical"].startswith("tests/"): continue
    for node in ast.parse((U / "candidate" / row["logical"]).read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"): continue
        cases = 1
        for d in node.decorator_list:
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "parametrize":
                names = ast.literal_eval(d.args[0])
                names = [v.strip() for v in names.split(",")] if isinstance(names, str) else names
                assert "request" not in names
                cases *= len(ast.literal_eval(d.args[1]))
        count += cases
        selectors.append({"selector": row["logical"] + "::" + node.name, "literal_cases": cases})
assert count == 60, count
select = {"status": "LITERAL_AST_ONLY", "all_cases": count, "R6_new_cases": 2, "R5_new_cases": 3, "R4_new_cases": 10, "R2_new_cases": 21, "reserved_request": [], "selectors": selectors, "runtime": "UNRUN_PENDING_LINUX"}
select_bytes = (json.dumps(select, indent=2) + "\n").encode("utf-8")
with (U / "SELECTORS_R6.json").open("xb") as h: h.write(select_bytes)
proof = {"status": "PASS_SOURCE_ONLY", "rows": rows, "exact_11_prefixes_before_sys_nominee_type_and_dict": True, "metaclass_guard_before_type_data": True, "immutable_nonheap_guard_before_name_mro_or_nominated_instance_getter": True, "no_user_type_authority": "A pure Python heap class cannot satisfy the read-only native static immutable type flags; exact native metaclass prevents overriding flags/name access through a hostile metaclass. This authenticates the existing CPython builtin module class only, not generic DI inputs.", "native_metadata_basis": "OFFICIAL_NATIVE_MODULE_KIND_BASIS.json retained official CPython3.14 sources; product execution remains UNRUN. Native extensions capable of forging interpreter static builtin types/arbitrary native memory are outside this same-process Python metadata guard boundary.", "ABI": "All R5/R4 original Surface4/row3/weakpair2/origin2/EngineMetadata2/Native9-10-4-8 unchanged", "R5_proof_reused": "cb8bc9ba749e1c1e26323d46f44270a069305a44f2d22c2cba4b2e7243294b23", "patch_sha256": digest(patch), "selectors_sha256": digest(select_bytes), "runtime": "UNRUN_PENDING_LINUX", "typing": "UNRUN_R6", "review": "Prior f595 OPEN1 retained; finite exact R6 correction pending independent review"}
data = (json.dumps(proof, indent=2) + "\n").encode("utf-8")
with (U / "R6_NATIVE_KIND_SCOPE_PROOF.json").open("xb") as h: h.write(data)
print(json.dumps({"status": "PASS_SOURCE_ONLY", "proof_sha256": digest(data), "patch_sha256": digest(patch), "selectors_sha256": digest(select_bytes), "all_cases": count}))

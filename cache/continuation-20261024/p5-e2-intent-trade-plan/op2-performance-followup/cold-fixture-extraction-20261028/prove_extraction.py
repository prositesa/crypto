"""Offline source inverse/binding proof. No test/product imports or native execution."""
from pathlib import Path
import ast
import builtins
import hashlib
import json
import subprocess
import symtable
C = Path("C:/Users/NSDAA/CRYPTO")
W = Path("C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO")
E = Path(__file__).resolve().parent
BASE = "8c270d9d915cd977da535b68a5ceccba68dc2934"
PREFIX = "tests/unit/execution/"
sha = lambda data: hashlib.sha256(data).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
parse = ast.parse
claim = json.loads((E / "claim.json").read_text(encoding="utf-8"))
owned = set(claim["owned_paths"])
metadata = json.loads((E / "extraction-map.json").read_text(encoding="utf-8"))
target = {"test_order_table.py": "oms_normal_inputs.py", "test_algo_table.py": "oms_algo_inputs.py", "test_trade_table.py": "oms_property_inputs.py"}
def original(name):
    return subprocess.check_output(["git", "show", BASE + ":" + PREFIX + name], cwd=W).decode("utf-8")
def functions(text):
    return {n.name: n for n in parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
def assigned_name(node):
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    return None
def constants(text):
    return {assigned_name(n): n for n in parse(text).body if assigned_name(n)}
def imports(text):
    found = {}
    for node in parse(text).body:
        if isinstance(node, ast.Import):
            found.update({a.asname or a.name.split(".")[0]: a.name for a in node.names})
        elif isinstance(node, ast.ImportFrom):
            found.update({a.asname or a.name: node.module + "." + a.name for a in node.names})
    return found
old = {n: original(n) for n in ["test_order_table.py", "test_algo_table.py", "test_trade_table.py", "test_oms_properties.py", "oms_property_inputs.py", "test_user_events.py"]}
new = {n: (W / PREFIX / n).read_text(encoding="utf-8") for n in [*old, "oms_normal_inputs.py", "oms_algo_inputs.py"]}
moved, bindings = [], []
for source, info in metadata["moved"].items():
    dest = target[source]
    of, nf, oc, nc = functions(old[source]), functions(new[dest]), constants(old[source]), constants(new[dest])
    module = parse(new[source])
    exports = next(ast.literal_eval(n.value) for n in module.body if assigned_name(n) == "__all__")
    assert set(exports) == set(info["constants"] + info["functions"])
    reexports = {a.asname or a.name: (n.module, a.name) for n in module.body if isinstance(n, ast.ImportFrom) and n.module == "tests.unit.execution." + dest.removesuffix(".py") for a in n.names}
    assert set(reexports) == set(exports)
    for name in info["functions"]:
        assert dump(of[name]) == dump(nf[name]), (source, name, "AST")
        text = ast.get_source_segment(old[source], of[name])
        assert text == ast.get_source_segment(new[dest], nf[name]), (source, name, "bytes")
        moved.append({"from": source, "to": dest, "function": name, "AST_sha256": sha(dump(of[name]).encode()), "function_source_sha256": sha(text.encode()), "byte_exact": True})
    original_imports, new_imports = imports(old[source]), imports(new[dest])
    for name in info["constants"]:
        assert dump(oc[name]) == dump(nc[name]), (source, name, "constant")
        for dependency in ast.walk(oc[name]):
            if isinstance(dependency, ast.Name) and isinstance(dependency.ctx, ast.Load) and dependency.id not in info["constants"]:
                assert original_imports.get(dependency.id) == new_imports.get(dependency.id), (source, name, dependency.id)
    symbols = symtable.symtable(old[source], source, "exec")
    for name in info["functions"]:
        table = next(t for t in symbols.get_children() if t.get_name() == name)
        for symbol in table.get_symbols():
            global_name = symbol.get_name()
            if not (symbol.is_global() and symbol.is_referenced()) or global_name in dir(builtins):
                continue
            if global_name in info["constants"] or global_name in info["functions"]:
                reason = "same byte-exact constant/function source block"
            elif source == "test_trade_table.py" and global_name in {"normal", "algo"}:
                reason = "retargeted module alias exposes identical explicit factory reexports"
            elif source == "test_algo_table.py" and global_name == "algo_values":
                reason = "authorized byte-exact closed copy from unchanged test_user_events"
            else:
                assert original_imports.get(global_name) == new_imports.get(global_name) and global_name in original_imports, (source, name, global_name)
                reason = "same native import " + original_imports[global_name]
            bindings.append({"function": name, "global": global_name, "binding": reason})
    remaining = iter([n for n in module.body if not isinstance(n, (ast.Import, ast.ImportFrom)) and assigned_name(n) != "__all__"])
    inverse = []
    for node in parse(old[source]).body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.FunctionDef) and node.name in info["functions"]:
            inverse.append(nf[node.name])
        elif assigned_name(node) in info["constants"]:
            inverse.append(nc[assigned_name(node)])
        else:
            inverse.append(next(remaining))
    assert next(remaining, None) is None
    assert [dump(n) for n in inverse] == [dump(n) for n in parse(old[source]).body if not isinstance(n, (ast.Import, ast.ImportFrom))], source
# Unchanged original tests, all decorators/assertions/payloads, and all unmoved helpers.
test_count = helper_count = 0
for name, text in old.items():
    current = functions(new[name])
    for fn, node in functions(text).items():
        if fn in metadata["moved"].get(name, {}).get("functions", []):
            continue
        assert fn in current and dump(node) == dump(current[fn]), (name, fn)
        if fn.startswith("test_"):
            test_count += 1
        else:
            helper_count += 1
for name in ["stamp", "algo_values"]:
    of, nf = functions(old["test_user_events.py"])[name], functions(new["oms_algo_inputs.py"])[name]
    assert dump(of) == dump(nf)
    assert ast.get_source_segment(old["test_user_events.py"], of) == ast.get_source_segment(new["oms_algo_inputs.py"], nf)
    table = next(t for t in symtable.symtable(old["test_user_events.py"], "old_events", "exec").get_children() if t.get_name() == name)
    for symbol in table.get_symbols():
        dep = symbol.get_name()
        if symbol.is_global() and symbol.is_referenced() and dep not in dir(builtins) and dep not in {"stamp", "D"}:
            assert imports(old["test_user_events.py"]).get(dep) == imports(new["oms_algo_inputs.py"]).get(dep), (name, dep)
assert (W / PREFIX / "test_user_events.py").read_bytes() == old["test_user_events.py"].encode("utf-8")
inverse = new["test_oms_properties.py"].replace("from tests.unit.execution import oms_normal_inputs as _op1_cases", "from tests.unit.execution import test_order_table as _op1_cases").replace("from tests.unit.execution import oms_property_inputs as _trade_cases", "from tests.unit.execution import test_trade_table as _trade_cases")
assert inverse == old["test_oms_properties.py"], "Pfile only two import byte changes"
extra = metadata["moved"]["test_trade_table.py"]
filtered = [n for n in parse(new["oms_property_inputs.py"]).body if not isinstance(n, (ast.Import, ast.ImportFrom)) and not (isinstance(n, ast.FunctionDef) and n.name in extra["functions"]) and assigned_name(n) not in extra["constants"]]
assert [dump(n) for n in filtered] == [dump(n) for n in parse(old["oms_property_inputs.py"]).body if not isinstance(n, (ast.Import, ast.ImportFrom))]
for name, value in imports(old["oms_property_inputs.py"]).items():
    assert imports(new["oms_property_inputs.py"]).get(name) == value, (name, value)
for name in ["oms_normal_inputs.py", "oms_algo_inputs.py", "oms_property_inputs.py"]:
    assert not any("tests.unit.execution.test_" in value for value in imports(new[name]).values()), name
held, products = {}, {}
for entry in subprocess.check_output(["git", "ls-tree", "-r", "--format=%(objectname) %(path)", BASE], cwd=W, text=True).splitlines():
    oid, name = entry.split(" ", 1)
    if name in owned or name == "docs/HANDOFF.md":
        continue
    data = (W / name).read_bytes()
    assert hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == oid, name
    held[name] = sha(data)
    if name.startswith("src/"):
        products[name] = sha(data)
assert set(subprocess.check_output(["git", "diff", "--name-only"], cwd=W, text=True).splitlines()) <= owned
for name in owned:
    for fn in ast.walk(parse((W / name).read_text(encoding="utf-8"))):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in fn.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            arg = dec.args[0] if dec.args else next((x.value for x in dec.keywords if x.arg == "argnames"), None)
            names = [x.strip() for x in arg.value.split(",")] if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else [x.value for x in arg.elts if isinstance(x, ast.Constant)] if isinstance(arg, (ast.Tuple, ast.List)) else []
            assert "request" not in names
proof = {"status": "FULL_SOURCE_INVERSE_FUNCTION_BYTES_AND_BINDINGS_PASS_STATIC_GREEN", "base": BASE,
         "owned_pins": {n: sha((W / n).read_bytes()) for n in sorted(owned)}, "all_other_tracked_files_exact": len(held), "held_files": held,
         "all_product_blobs_exact": len(products), "product_pins": products, "moved_function_bytes": moved, "global_binding_proof": bindings,
         "original_test_functions_AST_exact": test_count, "original_unmoved_helper_functions_AST_exact": helper_count,
         "original_test_decorators_assertions_payloads_AST_exact": True, "unit_nonimport_whole_inverse_exact": True,
         "existing_OP2_helper_whole_nonimport_inverse_exact": True, "Pfile_whole_bytes_inverse_exact_only2imports": True,
         "test_user_events_entire_bytes_exact": True, "copied_event_functions_bytes_exact": ["stamp", "algo_values"],
         "new_helper_closed_import_graph_no_unit_test_modules": True, "reserved_request_absent": True,
         "proof_helper_sha256": sha(Path(__file__).read_bytes()), "native_runs": 0, "timing_acceptance": False,
         "limits": "Native factory alias/type/payload/freshness equality remains required; Python helper __module__ changes intentionally, no product ABI is changed."}
(E / "source-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({k: proof[k] for k in ["status", "all_other_tracked_files_exact", "all_product_blobs_exact", "original_test_functions_AST_exact", "original_unmoved_helper_functions_AST_exact", "proof_helper_sha256"]}))
print("SOURCE_PROOF_SHA256", sha((E / "source-proof.json").read_bytes()))

"""Bounded full-module inverse AST proof for the frozen downward-wiring five."""

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
GRANT = HERE / "root-cache-scope.json"
EXPECTED = {
    "src/trader/admin/ctl/market_source.py": "e7014c4dffbab170e8f3daad178fd9633badc8910779ec10ade43e08841771db",
    "src/trader/marketdata/publisher.py": "c71dae3eaee5c3ab659758811c28467aa222652f0851576279f919590fab8369",
    "src/trader/risk/market_source.py": "1efbf77070e2b1d80aacd2375ced8061f153ba3b6cb6336428628a90ee7272ef",
    "src/trader_domain/market_source.py": "347589cf82e35a2c18e75064168a4afdb95fc3d571329e1966d0963376111c6b",
    "tests/unit/ctl/test_native_quality_producer.py": "c353af9b16c821da7531561b9c05db3f7f805ea89fd62734fe98a198d00d711c",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def find(body, name):
    return next(node for node in body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


def replace(body, name, value):
    index = next(i for i, node in enumerate(body) if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
    body[index] = deepcopy(value)


def nonimports(tree):
    return ast.Module(body=[node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))], type_ignores=tree.type_ignores)


def import_bindings(tree):
    result = Counter()
    for node in tree.body:
        if isinstance(node, ast.Import):
            result.update(("import", name.name, name.asname) for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            result.update((node.module, name.name, name.asname) for name in node.names)
    return result


def remove_typechecking_import(tree, module):
    for node in list(tree.body):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            selected = [item for item in node.body if isinstance(item, ast.ImportFrom) and item.module == module]
            assert len(selected) == 1
            node.body.remove(selected[0])
            if not node.body:
                assert not node.orelse
                tree.body.remove(node)
            return
    raise AssertionError(module)


assert sha(GRANT) == "97dd6e0581ad70d6503620c274135c18a780a0fef528cdcc780fd1a3a2c42c51"
grant = json.loads(GRANT.read_text(encoding="utf-8"))
old = {}
candidate = {}
for path, expected in EXPECTED.items():
    assert sha(ROOT / path) == grant["preimage_pins"][path]
    assert sha(HERE / "candidate6" / path) == expected
    old[path] = ast.parse((ROOT / path).read_bytes())
    candidate[path] = ast.parse((HERE / "candidate6" / path).read_bytes())

proof = {}
admin_path = "src/trader/admin/ctl/market_source.py"
o, c = deepcopy(old[admin_path]), deepcopy(candidate[admin_path])
old_bind = find(find(o.body, "BinanceMarketSource").body, "bind")
new_bind = find(find(c.body, "BinanceMarketSource").body, "bind")
first = new_bind.body.pop(1)
assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
assert isinstance(first.value.func, ast.Name) and first.value.func.id == "_BIND_NATIVE_QUALITY_OPERATIONS"
assert len(first.value.args) == 4 and not first.value.keywords
assert dump(new_bind) == dump(old_bind)
old_alias = next(node for node in o.body if isinstance(node, ast.TypeAlias) and node.name.id == "_NativeOperationLease")
o.body.remove(old_alias)
assert dump(nonimports(o)) == dump(nonimports(c))
admin_added = {("trader_domain.market_source", n, None) for n in ("_BIND_NATIVE_QUALITY_OPERATIONS", "_NativeOperationLease", "_NativeQualityRun", "_NativeQualityValidate", "_NativeQualityLease")}
assert import_bindings(c) == import_bindings(o) + Counter({key: 1 for key in admin_added})
proof[admin_path] = {"whole_module_inverse_AST_exact": True, "only_function_delta": "Original bind first executable metadata installation only; rest of bind whole AST exact.", "first_binding_statement": ast.unparse(first), "old_lease_alias_removed_for_exact_L0_move": True}

publisher_path = "src/trader/marketdata/publisher.py"
o, c = deepcopy(old[publisher_path]), deepcopy(candidate[publisher_path])
remove_typechecking_import(o, "trader.admin.ctl.market_source")
old_publisher, new_publisher = find(o.body, "VerdictPublisher"), find(c.body, "VerdictPublisher")
replace(new_publisher.body, "_produce_native_quality", find(old_publisher.body, "_produce_native_quality"))
frozen_old, frozen_new = find(o.body, "_NativeFrozenPorts"), find(c.body, "_NativeFrozenPorts")
doc_names = ["__init__", "admission", "links", "tracked_since_mono_ns", "activity_rate", "proofs", "link_of", "facts", "repaired", "resume_pending", "pending_proof"]
docs = {}
for name in doc_names:
    a, b = find(frozen_old.body, name), find(frozen_new.body, name)
    assert ast.get_docstring(a) is None and ast.get_docstring(b)
    docs[name] = ast.get_docstring(b)
    b.body.pop(0)
    assert dump(a) == dump(b)
assert dump(nonimports(o)) == dump(nonimports(c))
expected_imports = import_bindings(o)
expected_imports[("typing", "TYPE_CHECKING", None)] -= 1
expected_imports += Counter({("trader_domain.market_source", "_READ_NATIVE_QUALITY_OPERATIONS", None): 1})
assert import_bindings(c) == +expected_imports
proof[publisher_path] = {"whole_module_inverse_AST_exact": True, "native_entry_edge_manual_review": "Reader outside CAS; run_native typed alias retains the same held RUN before raw-vars identity narrowing. Exact source kind and raw vars method identities before invoking that alias; no upward admin import.", "public11_docstrings_only_math_and_body_exact": docs}

risk_path = "src/trader/risk/market_source.py"
o, c = deepcopy(old[risk_path]), deepcopy(candidate[risk_path])
remove_typechecking_import(o, "trader.admin.ctl.market_source")
old_controller, new_controller = find(o.body, "OwnedMarketController"), find(c.body, "OwnedMarketController")
replace(new_controller.body, "_publish_native", find(old_controller.body, "_publish_native"))
for name in ("_native_completion_lease", "_discard_native_attempt"):
    replace(c.body, name, find(o.body, name))
assert dump(nonimports(o)) == dump(nonimports(c))
risk_added = {("trader_domain.market_source", name, None) for name in ("_NATIVE_QUALITY_LEASE_DISCARD", "_READ_NATIVE_QUALITY_OPERATIONS", "_NativeOperationLease", "_NativeQualityOperations")}
assert import_bindings(c) == import_bindings(o) + Counter({key: 1 for key in risk_added})
exact_controller = ["__init__", "_bind", "_capture", "_close", "_publish"]
assert all(dump(find(old_controller.body, name)) == dump(find(new_controller.body, name)) for name in exact_controller)
assert dump(find(old[risk_path].body, "_store_native_candidate")) == dump(find(candidate[risk_path].body, "_store_native_candidate"))
proof[risk_path] = {"whole_module_inverse_AST_exact": True, "explicit_native_wiring_functions": ["OwnedMarketController._publish_native", "_native_completion_lease", "_discard_native_attempt"], "controller_init_bind_capture_close_legacy_publish_store_candidate_exact": True, "native_initial_predicate_and_full_root_store": "Original initial lease[1] stays selected; _store_native_candidate is whole AST exact. One off-lock metadata read, reused for second lease validation; original lease[4] discard invoked off-lock."}

domain_path = "src/trader_domain/market_source.py"
o, c = deepcopy(old[domain_path]), deepcopy(candidate[domain_path])
remove_typechecking_import(o, "collections.abc")
old_body = nonimports(o).body
new_body = nonimports(c).body
assert [dump(node) for node in new_body[:len(old_body)]] == [dump(node) for node in old_body]
tail = new_body[len(old_body):]
assert len(tail) == 9
assert [node.name.id for node in tail[:5]] == ["_NativeOperationLease", "_NativeQualityRun", "_NativeQualityValidate", "_NativeQualityLease", "_NativeQualityOperations"]
assert all(isinstance(node, ast.TypeAlias) for node in tail[:5])
assert dump(tail[0]) == dump(old_alias)
assert isinstance(tail[5], ast.AnnAssign) and tail[5].target.id == "_NATIVE_QUALITY_LEASE_DISCARD" and tail[5].value.value == 4
assert isinstance(tail[6], ast.Expr) and isinstance(tail[6].value, ast.Constant) and isinstance(tail[6].value.value, str)
assert isinstance(tail[7], ast.FunctionDef) and tail[7].name == "_make_native_quality_operation_binding"
assert isinstance(tail[8], ast.Assign) and [node.id for node in tail[8].targets[0].elts] == ["_BIND_NATIVE_QUALITY_OPERATIONS", "_READ_NATIVE_QUALITY_OPERATIONS"]
assert dump(find(old[domain_path].body, "_SourceOperations")) == dump(find(candidate[domain_path].body, "_SourceOperations"))
proof[domain_path] = {"whole_old_nonimport_module_prefix_AST_exact": True, "SourceOperations_whole_class_AST_exact": True, "moved_lease_alias_whole_AST_exact": True, "appended_closed9_nodes": [dump(node) for node in tail], "metadata_boundary": "Private empty cell/Lock, exact native class/functions, exact-identity idempotence; conflict before callbacks, no source data/history/readiness/authority or generic registry."}

test_path = "tests/unit/ctl/test_native_quality_producer.py"
o, c = deepcopy(old[test_path]), deepcopy(candidate[test_path])
name = "test_cleanup_exception_after_cas_keeps_atomic_winner_and_history"
f_old, f_new = find(o.body, name), find(c.body, name)
with_old = next(node for node in f_old.body if isinstance(node, ast.With))
with_new = next(node for node in f_new.body if isinstance(node, ast.With))
assert isinstance(with_new.body[0], ast.If)
assert ast.unparse(with_new.body[0].test) == "stage == 'discard'"
assert [node.name for node in with_new.body[0].body if isinstance(node, ast.FunctionDef)] == ["action"]
assert ast.unparse(with_new.body[0].body[-1]) == "patch.setattr(bridge, '_nq_discard_action', action)"
assert ast.unparse(with_new.body[0].orelse[0]) == "patch.setattr(bridge, '_NQ_END', fail)"
with_new.body[0] = deepcopy(with_old.body[0])
assert dump(nonimports(o)) == dump(nonimports(c))
assert import_bindings(c) == import_bindings(o) + Counter({("collections.abc", "Callable", None): 1})
assert Counter(dump(node) for node in ast.walk(old[test_path]) if isinstance(node, ast.Assert)) == Counter(dump(node) for node in ast.walk(candidate[test_path]) if isinstance(node, ast.Assert))
proof[test_path] = {"whole_module_inverse_AST_exact": True, "all_assertions_decorators_parameters_exact": True, "fixture_only_delta": "Discard fault now replaces closure factory; original fail assertions/counter/history/candidate checks untouched. End fault original _NQ_END path unchanged."}

for label in (publisher_path, risk_path, domain_path):
    for node in ast.walk(candidate[label]):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("trader.admin"), label
        if isinstance(node, ast.Import):
            assert not any(alias.name.startswith("trader.admin") for alias in node.names), label
result = {"status": "INDEPENDENT_SOURCE5_WHOLE_INVERSE_AST_EXACT_WITH_CLOSED_DECLARED_WIRING_DOC_FIXTURE_EXCEPTIONS_ONLY", "grant_sha256": sha(GRANT), "candidate5_pins": EXPECTED, "original_preimage_pins": grant["preimage_pins"], "proof": proof, "test6_review_pending": True, "statics_runtime_actual_acceptance": False, "reviewer": "/root/r11_feasibility", "auditor_sha256": sha(Path(__file__))}
out = HERE / "source5-independent-inverse-AST-final-typed-r11-v2.json"
assert not out.exists()
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": out.relative_to(ROOT).as_posix(), "sha256": sha(out), "status": result["status"]}))

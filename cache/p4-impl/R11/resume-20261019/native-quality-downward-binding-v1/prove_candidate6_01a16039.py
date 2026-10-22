"""Source-only inverse proof and byte pins; never import candidate/runtime."""

import ast
import collections
import copy
import difflib
import hashlib
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
source = here / "candidate6"
preimages = here / "preimages"
grant = json.loads((here / "root-cache-scope.json").read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def functions(tree: ast.AST) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    result = {}

    def visit(node: ast.AST, prefix: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                key = prefix + child.name
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[key] = child
                visit(child, key + ".")
            else:
                visit(child, prefix)

    visit(tree)
    return result


class NonImports(ast.NodeTransformer):
    def visit_Import(self, node: ast.Import) -> None:
        return None

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        return None

    def visit_If(self, node: ast.If) -> ast.If | None:
        self.generic_visit(node)
        if isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            assert not node.body and not node.orelse
            return None
        return node


def nonimports(tree: ast.AST) -> str:
    return dump(NonImports().visit(copy.deepcopy(tree)))


def imports(tree: ast.AST) -> collections.Counter:
    result = collections.Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for item in node.names:
                result[(node.module, item.name, item.asname, node.level)] += 1
        elif isinstance(node, ast.Import):
            for item in node.names:
                result[(None, item.name, item.asname, 0)] += 1
    return result


def replace_function(tree: ast.AST, key: str, old: ast.AST) -> None:
    selected = functions(tree)[key]
    for parent in ast.walk(tree):
        for _name, value in ast.iter_fields(parent):
            if isinstance(value, list) and selected in value:
                value[value.index(selected)] = copy.deepcopy(old)
                return
    raise AssertionError(key)


old = {}
new = {}
pins = {}
proof_root = here if len(sys.argv) == 1 else here / sys.argv[1]
proof_root.mkdir(exist_ok=True)
diff_dir = proof_root / "diff6"
diff_dir.mkdir(exist_ok=True)
diffs = {}
for relative in grant["paths6"]:
    raw = (source / relative).read_bytes()
    pins[relative] = sha(raw)
    new[relative] = ast.parse(raw, filename=relative)
    if relative in grant["preimage_pins"]:
        before = (preimages / relative).read_bytes()
        assert sha(before) == grant["preimage_pins"][relative]
        old[relative] = ast.parse(before, filename=relative)
    else:
        before = b""
    patch = "".join(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True),
                                        raw.decode("utf-8").splitlines(keepends=True),
                                        fromfile="preimages/" + relative,
                                        tofile="candidate6/" + relative)).encode("utf-8")
    target = diff_dir / (relative.replace("/", "__") + ".diff")
    assert not target.exists()
    target.write_bytes(patch)
    diffs[target.relative_to(here).as_posix()] = sha(patch)

admin, publisher, risk, domain, oldtest, newtest = grant["paths6"]
changed = {admin: {"BinanceMarketSource.bind"},
           publisher: {"VerdictPublisher._produce_native_quality"},
           risk: {"OwnedMarketController._publish_native", "_native_completion_lease", "_discard_native_attempt"},
           domain: set()}
docs = json.loads((here / "docstring-additions.json").read_bytes())
unchanged = []
for relative, allowed in changed.items():
    for key, before in functions(old[relative]).items():
        after = copy.deepcopy(functions(new[relative])[key])
        if relative == publisher and key.startswith("_NativeFrozenPorts."):
            name = key.split(".")[-1]
            assert name in docs and ast.get_docstring(before) is None
            assert ast.get_docstring(after) == docs[name]
            after.body = after.body[1:]
        if key not in allowed:
            assert dump(before) == dump(after), (relative, key)
            unchanged.append([relative, key, sha(dump(before).encode("utf-8"))])
assert len(unchanged) == 224

# Whole module inversion also protects module-level constants and class slots.
inverse = {relative: copy.deepcopy(tree) for relative, tree in new.items()}
old_admin = copy.deepcopy(old[admin])
lease_before = next(n for n in old_admin.body if isinstance(n, ast.TypeAlias)
                    and n.name.id == "_NativeOperationLease")
old_admin.body.remove(lease_before)
bind = functions(inverse[admin])["BinanceMarketSource.bind"]
expected_first = ast.parse('''_BIND_NATIVE_QUALITY_OPERATIONS(
    BinanceMarketSource, cast("_NativeQualityRun", _NQ_RUN),
    cast("_NativeQualityValidate", _NQ_VALIDATE), cast("_NativeQualityLease", _NQ_LEASE))''').body[0]
assert dump(bind.body[1]) == dump(expected_first)
del bind.body[1]
assert nonimports(old_admin) == nonimports(inverse[admin])

for key in changed[publisher]:
    replace_function(inverse[publisher], key, functions(old[publisher])[key])
for key, method in functions(inverse[publisher]).items():
    if key.startswith("_NativeFrozenPorts."):
        method.body = method.body[1:]
assert nonimports(old[publisher]) == nonimports(inverse[publisher])
for key in changed[risk]:
    replace_function(inverse[risk], key, functions(old[risk])[key])
assert nonimports(old[risk]) == nonimports(inverse[risk])
start = next(i for i, n in enumerate(inverse[domain].body) if isinstance(n, ast.TypeAlias)
             and n.name.id == "_NativeOperationLease")
tail = inverse[domain].body[start:]
assert dump(tail[0]) == dump(lease_before)
tail_names = [n.name.id for n in tail if isinstance(n, ast.TypeAlias)]
assert tail_names == ["_NativeOperationLease", "_NativeQualityRun", "_NativeQualityValidate", "_NativeQualityLease", "_NativeQualityOperations"]
assert [n.name for n in tail if isinstance(n, ast.FunctionDef)] == ["_make_native_quality_operation_binding"]
inverse[domain].body = inverse[domain].body[:start]
assert nonimports(old[domain]) == nonimports(inverse[domain])

# Existing cleanup test changes only the held-discard factory injection.
old_cleanup = functions(old[oldtest])["test_cleanup_exception_after_cas_keeps_atomic_winner_and_history"]
new_cleanup = functions(inverse[oldtest])[old_cleanup.name]
old_with = next(n for n in old_cleanup.body if isinstance(n, ast.With))
new_with = next(n for n in new_cleanup.body if isinstance(n, ast.With))
assert isinstance(new_with.body[0], ast.If)
new_with.body[0] = copy.deepcopy(old_with.body[0])
assert nonimports(old[oldtest]) == nonimports(inverse[oldtest])
assert [dump(n) for n in ast.walk(old[oldtest]) if isinstance(n, ast.Assert)] == [
    dump(n) for n in ast.walk(new[oldtest]) if isinstance(n, ast.Assert)]

# The source-reviewed NEW85f tests retain every assertion and all bodies except
# the separately authorized initial-kind parameter and typed module readers.
before85 = ast.parse((here / "test-epoch0003-before-strengthening/test_native_quality_operation_binding.py").read_bytes())
assert sha((here / "test-epoch0003-before-strengthening/test_native_quality_operation_binding.py").read_bytes()) == "85f76f706108e62270923cb76d3f64a3182ca9b00c280f84f6991b6631b160c4"
old85functions = functions(before85)
newfunctions = functions(new[newtest])
for key, before in old85functions.items():
    after = copy.deepcopy(newfunctions[key])
    assert [dump(n) for n in ast.walk(before) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(after) if isinstance(n, ast.Assert)], key
    if key == "test_nonfunction_metadata_refuses_without_call_protocol":
        assert ast.literal_eval(after.decorator_list[0].args[1]) == [0, 1, 2, 3]
        after.decorator_list = copy.deepcopy(before.decorator_list)
    if key == "test_original_registered_positive_reads_metadata_only_outside_cas":
        for name in ("original_publisher", "original_controller"):
            index = next(i for i, n in enumerate(after.body) if isinstance(n, ast.Assign)
                         and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name)
            original = next(n for n in before.body if isinstance(n, ast.Assign)
                            and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name)
            after.body[index] = copy.deepcopy(original)
    assert dump(before) == dump(after), key

import_deltas = {}
for relative in old:
    a, b = imports(old[relative]), imports(new[relative])
    import_deltas[relative] = {"removed": list((a-b).elements()), "added": list((b-a).elements())}
for relative in (publisher, risk):
    assert not any(isinstance(n, ast.ImportFrom) and (n.module or "").startswith("trader.admin")
                   for n in ast.walk(new[relative]))
    assert not any(isinstance(n, ast.Import) and any(a.name.startswith("trader.admin") for a in n.names)
                   for n in ast.walk(new[relative]))
assert sum(1 for relative in (publisher, risk) for n in ast.walk(old[relative])
           if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("trader.admin")) == 6

# Static forecast only. No collection, execution or runtime credit.
families = []
for function in new[newtest].body:
    if not isinstance(function, ast.FunctionDef) or not function.name.startswith("test_"):
        continue
    count = 1
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            count *= len(ast.literal_eval(decorator.args[1]))
    families.append({"name": function.name, "forecast_cases": count})
assert len(families) == 8 and sum(r["forecast_cases"] for r in families) == 16
result = {"status": "CACHE_SOURCE_INVERSE_AST_ONLY_NOT_RUNTIME_ACCEPTANCE", "source6_pins": pins,
          "preimage5_pins": grant["preimage_pins"], "diff_pins": diffs,
          "unchanged_old_functions": unchanged, "old_functions_exact_count": len(unchanged),
          "whole_modules_inverse_exact_except_declared_functions_imports_and_11_docs": True,
          "SourceOperations_and_store_native_candidate_whole_AST_exact": True,
          "moved_native_lease_alias_whole_AST_exact": True, "bind_first_statement_before_any_source_callback": True,
          "old_cleanup_all_assertions_and_inverse_whole_AST_exact": True,
          "NEW85f_assertions_retained_and_only_authorized_strengthening_and_type_alias_changes": True,
          "reverse_admin_import_statements_removed": 6, "imports_delta": import_deltas,
          "new_families_static_forecast": families, "new_cases_static_forecast": 16,
          "runtime_tests_or_collection_executed": 0,
          "limits": ["Metadata has no source/readiness authority.", "No arbitrary Python private-cell/global isolation.",
                     "Closed tuple/identity checks and guards precede calls; original CAS predicate and storage code unchanged."]}
target = proof_root / "candidate6-inverse-ast-proof-01a16039.json"
assert not target.exists()
target.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"proof": str(target), "sha256": sha(target.read_bytes()), "forecast": 16,
                  "old_functions_exact": len(unchanged), "source6_pins": pins}, sort_keys=True))

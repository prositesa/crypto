"""Root static comparison of actual final producer/state source; no product import or test."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def functions(raw):
    tree = ast.parse(raw)
    result = {}
    lines = raw.splitlines(keepends=True)
    def walk(body, prefix=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                if not isinstance(node, ast.ClassDef):
                    start = min([node.lineno, *(item.lineno for item in node.decorator_list)]) - 1
                    result[name] = (node, b"".join(lines[start:node.end_lineno]))
                walk(node.body, name + ".")
    walk(tree.body)
    return tree, result


allowed = {
    "publisher": {"VerdictPublisher.run_pass", "VerdictPublisher._context"},
    "state": {"MarketStateStore.__init__", "MarketStateStore.set_listing", "MarketStateStore._forget",
              "MarketStateStore.mark_connection_down", "MarketStateStore._drop_from",
              "MarketStateStore.invalidate_all", "MarketStateStore.publish_verdicts",
              "MarketStateStore.stored_verdict", "MarketStateStore.stored_global_verdict"},
}
results = {}
for stem, digest in (("publisher", "5d2520cf"), ("state", "8ae3c7ae")):
    before = (HERE / f"quality-publication-history/{stem}-before-{digest}.py").read_bytes()
    after = (ROOT / f"src/trader/marketdata/{stem}.py").read_bytes()
    old_tree, old = functions(before)
    new_tree, new = functions(after)
    assert set(old) <= set(new)
    changed = {name for name in old if old[name][1] != new[name][1]}
    assert changed == allowed[stem], (stem, changed)
    exact = sorted(set(old) - changed)
    assert all(ast.dump(old[name][0]) == ast.dump(new[name][0]) for name in exact)
    if stem == "state":
        first = next(node for node in old_tree.body if isinstance(node, ast.ClassDef) and node.name == "MarketViewImpl")
        second = next(node for node in new_tree.body if isinstance(node, ast.ClassDef) and node.name == "MarketViewImpl")
        assert ast.dump(first) == ast.dump(second)
        public = {node.name for node in second.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")}
        assert public == {"symbol", "symbols", "book", "verdict", "global_verdict"}
        writer = new["_QualityPassWriter.publish"][0]
        index = next(i for i, node in enumerate(writer.body) if isinstance(node, ast.If))
        assert not any(isinstance(node, ast.Call) for item in writer.body[index:] for node in ast.walk(item))
    results[stem] = {"sha256": hashlib.sha256(after).hexdigest(), "old_function_count": len(old),
                     "changed_functions": sorted(changed), "all_other_functions_byte_and_ast_exact": exact}
adoption = json.loads((HERE / "quality-publication-root-adoption.json").read_bytes())
old_test_pins = adoption["old7_test_modules_frozen_before_code"]
assert all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest for name, digest in old_test_pins.items())
domain_path = ROOT / "src/trader_domain/quality_publication.py"
domain_raw = domain_path.read_bytes()
domain = ast.parse(domain_raw)
record = next(node for node in domain.body if isinstance(node, ast.FunctionDef) and node.name == "_record")
validated_fields = {node.value for item in record.body if isinstance(item, ast.For)
                    and isinstance(item.iter, ast.Tuple) for node in item.iter.elts if isinstance(node, ast.Constant)}
validated_fields.add("venue")
contract = ast.parse((ROOT / "src/trader_domain/contract_family.py").read_bytes())
klass = next(node for node in contract.body if isinstance(node, ast.ClassDef) and node.name == "ContractRecord")
declared_fields = {node.target.id for node in klass.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
assert validated_fields == declared_fields and len(declared_fields) == 20
out = {"utc": datetime.now(UTC).isoformat(), "scope": "Root complete initial domain read plus all finite source deltas and unchanged-function/source-boundary proof; no runtime",
       "source": results, "domain_sha256": hashlib.sha256(domain_raw).hexdigest(),
       "all20_original_record_field_native_checks": sorted(validated_fields),
       "old7_test_pins_unchanged": old_test_pins,
       "MarketViewImpl_AST_and_five_public_methods_unchanged": True,
       "writer_after_final_predecessor_compare_has_no_calls": True,
       "manual_read": "Original split-floor clock sequence, all full rows, actual aggregate bindings, detached graphs, no-UTC property, final private control shells and no source/entry authority read completely",
       "phase_acceptance": False, "source_owner_or_entry_authority": False}
target = HERE / "quality-publication-root-source-review.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(out, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "unchanged_function_counts": {stem: len(row['all_other_functions_byte_and_ast_exact']) for stem,row in results.items()}}))

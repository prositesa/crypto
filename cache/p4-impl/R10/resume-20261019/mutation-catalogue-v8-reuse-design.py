"""Read-only provisional source proof; writes its two explicitly named cache notes only."""
import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
BASE = Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


def definitions(node, prefix=""):
    result = {}
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            key = prefix + item.name
            result[key] = item
            if isinstance(item, ast.ClassDef):
                result.update(definitions(item, key + "::"))
    return result


def main():
    bundle_path = BASE / "mutation-execution-bundles/bundle-0002/bundle.json"
    catalogue_path = BASE / "mutation-execution-bundles/bundle-0002/catalogue.json"
    results_path = BASE / "mutation-executions/run-0002/results.json"
    bundle, catalogue, results = map(load, (bundle_path, catalogue_path, results_path))
    reviews = [BASE / f"mutation-primary-review-{part}29.json" for part in ("first", "last")]
    accepted = {}
    for path in reviews:
        for row in load(path)["rows"]:
            disposition = row.get("manual_disposition")
            if row.get("accepted_kill_credit") == 1 or disposition in {
                "CONFIRMED_PRIMARY_BEHAVIORAL_KILL",
                "CONFIRMED_PUBLIC_NORMAL_FORM_KILL",
            }:
                assert row["id"] not in accepted
                accepted[row["id"]] = {
                    "path": path.relative_to(ROOT).as_posix(),
                    "sha256": sha(path.read_bytes()),
                    "disposition": disposition or "ROOT_ACCEPTED_PRIMARY_KILL",
                }
    assert len(accepted) == 53
    unresolved = ["R10-M33-V", "R10-M35-GLOBAL-E", "R10-M93-MONEY"]
    assert not set(unresolved) & accepted.keys()
    changes, unchanged = [], []
    for rel, old in bundle["canonical_sha256"].items():
        path = ROOT / rel
        assert path.is_file(), f"Missing known inventory file {rel}"
        current = sha(path.read_bytes())
        if current == old:
            unchanged.append(rel)
        else:
            changes.append({"path": rel, "old_sha256": old, "provisional_current_sha256": current})
    changed_tests = {row["path"] for row in changes if row["path"].startswith(("src/", "tests/"))}
    assert changed_tests == {
        "tests/unit/risk/test_verify_gates.py", "tests/unit/risk/test_engine_gates.py",
        "tests/unit/risk/test_records.py", "tests/unit/risk/test_r10_record_golden.py",
    }, changed_tests
    old_cache, ast_cache = {}, {}

    def old_bytes(rel):
        if rel not in old_cache:
            result = subprocess.run(
                ["git", "show", "12337caf:" + rel], cwd=ROOT, check=True, capture_output=True,
            )
            assert sha(result.stdout) == bundle["canonical_sha256"][rel], rel
            old_cache[rel] = result.stdout
        return old_cache[rel]

    def tree(rel, old=False):
        key = (rel, old)
        if key not in ast_cache:
            raw = old_bytes(rel) if old else (ROOT / rel).read_bytes()
            ast_cache[key] = ast.parse(raw, filename=rel)
        return ast_cache[key]

    module_proof = []
    for rel in sorted(changed_tests):
        old, new = tree(rel, True), tree(rel)
        before, after = definitions(old), definitions(new)
        changed_defs = sorted(key for key in before.keys() & after.keys() if dump(before[key]) != dump(after[key]))
        added, removed = sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys())
        changed_names = {key.split("::")[-1] for key in changed_defs + added}
        references = {}
        for key, value in before.items():
            if key not in after or dump(value) != dump(after[key]):
                continue
            loads = {item.id for item in ast.walk(value) if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)}
            if loads & changed_names:
                references[key] = sorted(loads & changed_names)
        assert not references, (rel, references)
        imports = lambda node: [dump(item) for item in node.body if isinstance(item, (ast.Import, ast.ImportFrom))]
        other = lambda node: [dump(item) for item in node.body if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        assert imports(old) == imports(new) and other(old) == other(new), rel
        module_proof.append({
            "path": rel, "old_sha256": sha(old_bytes(rel)),
            "provisional_current_sha256": sha((ROOT / rel).read_bytes()),
            "imports_ast_unchanged": True, "all_top_level_non_definition_ast_unchanged": True,
            "changed_existing_definitions": changed_defs, "added_definitions": added,
            "removed_definitions": removed, "unchanged_definitions_referencing_changed_or_added_names": references,
            "old_definition_count": len(before), "current_definition_count": len(after),
        })
    result_by_id = {row["id"]: row for row in results["results"]}
    rows = []
    for mutant in catalogue["mutants"]:
        if mutant["id"] not in accepted:
            continue
        result = result_by_id[mutant["id"]]
        baseline = results["baselines"][result["baseline"]]
        assert result["status"] == "killed" and result["runtime_proof_valid"] and result["byte_exact_restored"]
        assert baseline["status"] == "passed" and baseline["runtime_proof_valid"]
        assert baseline["failures"] == baseline["errors"] == baseline["skipped"] == 0
        assert sha((ROOT / mutant["path"]).read_bytes()) == mutant["base_source_sha256"]
        tests = []
        for selector in mutant["tests"]:
            chunks = selector.split("::")
            rel, qualified = chunks[0], "::".join(item.split("[")[0] for item in chunks[1:])
            assert qualified, selector
            before, after = definitions(tree(rel, True))[qualified], definitions(tree(rel))[qualified]
            assert dump(before) == dump(after), selector
            tests.append({
                "selector": selector, "definition_including_decorators_ast_sha256": sha(dump(before).encode()),
                "old_module_sha256": sha(old_bytes(rel)),
                "provisional_current_module_sha256": sha((ROOT / rel).read_bytes()),
                "definition_ast_unchanged": True,
            })
        rows.append({
            "id": mutant["id"], "provisional_reuse_eligible": True,
            "executed_at": "immutable run-0002 / bundle-0002 /12337caf",
            "not_executed_at_new_checkpoint": True,
            "source_path": mutant["path"], "scope": mutant["scope"],
            "unchanged_production_source_sha256": mutant["base_source_sha256"],
            "unchanged_mutant_source_sha256": mutant["mutant_source_sha256"], "selectors": tests,
            "baseline_id": result["baseline"], "baseline_cases": baseline["tests"],
            "mutant_cases": result["tests"], "mutant_case_inventory_sha256": result["case_inventory_sha256"],
            "mutant_collection_inventory_sha256": result["collection_inventory_sha256"],
            "primary_review": accepted[mutant["id"]],
            "historical_receipt_sha256": {
                key: sha((results_path.parent / result[key]).read_bytes())
                for key in ("junit", "log", "import_proof")
            },
        })
    assert len(rows) == 53
    proof = {
        "schema": "r10-v8-provisional-reuse-design-v1", "created_utc": datetime.now(timezone.utc).isoformat(),
        "owner": "/root/venues_review", "status": "PROVISIONAL_DESIGN_ONLY_WAIT_ROOT_FINAL_CHECKPOINT_AND_AUTHORIZATION",
        "canonical_writes": 0, "test_or_mutant_runs": 0, "catalogue_refreshed": False,
        "old_commit": "12337caf98c1a90d56bc77cd9563af0b4ca930b3",
        "snapshot_scope": "Known immutable896-file inventory only. Revalidate strict current inventory additions/deletions and all pins after root final authorization.",
        "pins": {path.relative_to(ROOT).as_posix(): sha(path.read_bytes()) for path in (bundle_path, catalogue_path, results_path, *reviews)},
        "image_id": bundle["image_id"], "historical_automatic_summary": results["summary"],
        "accepted_kills": {"total": 53, "primary_behavioral": 52, "public_retained_encoding_normal_form": 1},
        "unresolved_require_fresh_baselines_and_mutants": unresolved,
        "proved_equivalent_zero_kill_credit": ["R10-SESSION-NS-E", "R10-SESSION-NS-V"],
        "known_inventory": {"count": len(bundle["canonical_sha256"]), "unchanged_count": len(unchanged), "changed": changes, "missing": [], "all_production_source_and_unchanged_tests_fixtures_configs_exact": True},
        "changed_test_module_proof": module_proof, "reusable_rows": rows,
        "new_control_plan": {
            "R10-M33-V": {
                "add_selector": "tests/unit/risk/test_verify_gates.py::test_unjudged_depth_gate_age_is_independent_of_longer_economic_age",
                "expected_direct_baseline_cases": 3,
                "primary": "Original and judged10s-economic cases verify; same-depth unjudged raw5s gate refuses5s+1 only, equality passes. Mutant must contradict final explicitbool, not fail positive prerequisites/schema/seals.",
            },
            "R10-M35-GLOBAL-E": {
                "add_selector": "tests/unit/risk/test_engine_gates.py::test_new_global_ntc_is_not_masked_by_a_separately_judged_healthy_symbol",
                "expected_direct_baseline_cases": 1,
                "primary": "Healthy separately judged symbol has emptyNTCs; only currentglobal carries ABNORMAL_LATENCY. Rawgate/publicverdict must retain exactlythatreason and noapproval.",
            },
            "R10-M93-MONEY": {
                "add_selectors": [
                    "tests/unit/risk/test_records.py::test_a_decimal_is_written_as_its_canonical_text",
                    "tests/unit/risk/test_r10_record_golden.py::test_standalone_golden_reads_back_as_a_full_typed_intent_and_verdict",
                ], "expected_direct_baseline_cases": 9,
                "primary": "Highprecision financialDecimal preserves explicit literal in plain/canonicalJSON. Typed original golden reserialization preserves originalcoords/bodyhash/full4015bytes. Original evaluator golden prerequisite failure alone earns no primarycredit.",
            },
        },
        "finalization_requirements": [
            "Wait root final clean checkpoint and explicit refresh authorization before v8catalogue write.",
            "Rehash complete known plus current strict inventory to detect additions/deletions; no further relevant production/helper/fixture/config/runner/image changes.",
            "Revalidate53 perselector definition/decoratorAST and module imports/globals/helpers. Wholemodule selectors cannot inherit from unchangedfunctionname alone.",
            "Keep all58IDs/status classes/local old/new/scope mutation semantics. Update references and only3 affected selector/primarynotes.",
            "New3 green baselinegroups with complete case/collection and empty skipinventory before3targetedmutants; actual primaryreview mandatory.",
            "Keep bundle2/run2 XML/log/import hashes verbatim. Inherited evidence belongs to old checkpoint, never claimed as executedatnewcheckpoint.",
            "Independent v8/reuse readreview before root prepare/run. Final wholephasegate and acceptance remain root-owned.",
        ],
    }
    json_path = BASE / "mutation-catalogue-v8-reuse-design.json"
    json_path.write_text(json.dumps(proof, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path = BASE / "mutation-catalogue-v8-reuse-design.md"
    md_path.write_text("""# R10 v8 provisional reuse design

Status: design only. Root final checkpoint and explicit refresh authorization are pending. No catalogue, source, test, immutable bundle or run receipt was changed; no baseline or mutant ran.

Immutable run-0002 reports54 automatic kills,2survivors and2schema-proved equivalents. Root first29 plus reviewer last29 dispositions accept53 kills:52behavioral and1public retained-encoding normal-form control (BRAKE-TIE). M93-MONEY is excluded because its full-golden test failed a positive prerequisite before the literal oracle. M33-V and M35-GLOBAL-E survived. Equivalents retain zero kill credit.

The known896-file inventory has890 byte-identical files; only four assigned test modules and HANDOFF/readme-answers differ. Production sources, other tests/helpers/conftests, fixtures, configs and dependency locks match bundle-0002. Original compared test bytes come from git-show12337caf and are checked against bundle pins first. Current additions/deletions and final pins require revalidation after authorization.

All53 accepted rows retain exact production and mutant hashes. Every selected definition, including decorators and parameters, has identical AST. The four changed modules retain imports and all top-level non-definition AST; existing helpers are unchanged and no unchanged definition loads a changed or added test name. Added controls use literal pytest parametrization and do not alter existing exact selected collection. JSON binds per-row selected AST, historical baseline/case inventories, receipts and manual reviews. This is source-read reuse evidence; it does not claim execution at a new checkpoint.

The raw-depth control separates5s raw freshness from10s economics and covers passing equality. The global control faults only separate currentglobalNTC while symbol quality stays healthy. M93 adds an explicit long financialDecimal literal plus original-coordinates typed standalone-golden reconstruction/full-byte comparison. The old evaluator golden remains integration coverage, but prerequisite failure alone earns no primarycredit.

After authorization preserve all58 mutation semantics and refresh only current references plus3 selector/primary notes. Revalidate complete strict inventory and each source-read proof. Changes to relevant helpers/globals/decorators/hooks/transitive sources/fixtures/config/image/harness invalidate affected reuse. Preserve old immutable evidence; fresh green baselines and3targeted mutants are required for the unresolved3. Inspect actual primary failures and exact inventories. Root owns final phasegate/acceptance; R10 remains unaccepted here.
""", encoding="utf-8")
    print(json.dumps({"status": proof["status"], "accepted_rows": len(rows), "outputs": {path.name: sha(path.read_bytes()) for path in (json_path, md_path)}}, indent=2))


if __name__ == "__main__":
    main()

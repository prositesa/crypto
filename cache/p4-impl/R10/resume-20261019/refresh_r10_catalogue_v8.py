"""Authorized cache-only v8 refresh. No test, prepare, container or mutant execution."""
import ast
import copy
import hashlib
import importlib.util
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[3]
HEAD = "665bbc6ea8aa0af16ac066dd7462afd41881238c"
OLD_COMMIT = "12337caf98c1a90d56bc77cd9563af0b4ca930b3"
THREE = ["R10-M33-V", "R10-M35-GLOBAL-E", "R10-M93-MONEY"]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def canonical(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def qualified_nodes(tree, prefix=""):
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            result[name] = node
            result.update(qualified_nodes(node, name + "."))
    return result


def main():
    assert git("rev-parse", "HEAD").decode().strip() == HEAD
    assert not git("status", "--porcelain").strip(), "Canonical tree must be clean"
    common_path = BASE / "r10_mutation_exec_common.py"
    spec = importlib.util.spec_from_file_location("r10_v8_readonly_common", common_path)
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    bundle_path = BASE / "mutation-execution-bundles/bundle-0002/bundle.json"
    old_path = BASE / "r10-mutation-catalogue-design-v7.json"
    provisional_path = BASE / "mutation-catalogue-v8-reuse-design.json"
    bundle, old, provisional = map(load, (bundle_path, old_path, provisional_path))
    assert sha(old_path.read_bytes()) == bundle["catalogue_sha256"]
    before = common.inventory(ROOT)
    assert set(before) == set(bundle["canonical_sha256"]), "Added or missing canonical input requires review"
    changed = {path: {"old": digest, "current": before[path]} for path, digest in bundle["canonical_sha256"].items() if before[path] != digest}
    expected = {
        "docs/HANDOFF.md", "docs/spec/readme-answers.md", "tests/unit/risk/test_engine_gates.py",
        "tests/unit/risk/test_verify_gates.py", "tests/unit/risk/test_records.py",
        "tests/unit/risk/test_r10_record_golden.py",
    }
    assert set(changed) == expected, changed
    assert len(provisional["reusable_rows"]) == 53
    assert provisional["accepted_kills"] == {"total": 53, "primary_behavioral": 52, "public_retained_encoding_normal_form": 1}
    for pin, digest in provisional["pins"].items():
        assert sha((ROOT / pin).read_bytes()) == digest, pin
    for item in provisional["known_inventory"]["changed"]:
        assert before[item["path"]] == item["provisional_current_sha256"], item["path"]
    catalogue = copy.deepcopy(old)
    catalogue["schema"] = "r10-mutation-design-v8"
    catalogue["owner"] = "/root/venues_review, same canonical R10 claim; root owns execution/acceptance"
    catalogue["checkpoint"] = {"commit": HEAD, "clean_tree": True, "previous_executed_commit": OLD_COMMIT}
    catalogue["baseline_green_claim"] = False
    catalogue["mutant_execution_count"] = 0
    catalogue["status"] = "DESIGN_ONLY_NOT_EXECUTED"
    catalogue["current_execution_scope"] = {
        "only_unresolved_ids": THREE,
        "accepted_run0002_inherited_kills": 53,
        "inherited_behavioral_kills": 52,
        "inherited_public_normal_form_kills": 1,
        "schema_equivalent_no_credit": ["R10-SESSION-NS-E", "R10-SESSION-NS-V"],
        "fresh_affected_selector_baselines_required": True,
        "new_primary_kills_claimed": 0,
        "reuse_proof": ".cache/p4-impl/R10/resume-20261019/mutation-catalogue-v8-reuse-proof.json",
        "meaning": "Inherited evidence was actually executed at12337caf/run-0002, not re-executed at665bbc6e. The new3groups require green baselines then3mutants and actual manualprimaryreview.",
    }
    additions = {
        "R10-M33-V": ["tests/unit/risk/test_verify_gates.py::test_unjudged_depth_gate_age_is_independent_of_longer_economic_age"],
        "R10-M35-GLOBAL-E": ["tests/unit/risk/test_engine_gates.py::test_new_global_ntc_is_not_masked_by_a_separately_judged_healthy_symbol"],
        "R10-M93-MONEY": [
            "tests/unit/risk/test_records.py::test_a_decimal_is_written_as_its_canonical_text",
            "tests/unit/risk/test_r10_record_golden.py::test_standalone_golden_reads_back_as_a_full_typed_intent_and_verdict",
        ],
    }
    primary = {
        "R10-M33-V": "Retain old missing/old/future cases. New genuine baseline and judged same-depth cases verify under economic10s; unjudged raw5s cases verify at5s-1ns/equality and refuse5s+1ns. A primary kill requires the5s+1ns final explicitFalse assertion to fail because the mutant accepts economicallyfresh but rawgatestale depth after valid baseline/seals. Old10s-economic refusals or malformedseal/schema/positive-prerequisite failures alone give no primarycredit.",
        "R10-M35-GLOBAL-E": "Retain original symbol/global mixed-code control. New symbol quality and healthyglobal have emptyNTCs; independent currentglobal alone carries ABNORMAL_LATENCY. The exact rawgate codes and publicverdict reason must retain ABNORMAL_LATENCY with noapproval. Primary credit requires this unmasked currentglobal assertion to fail; duplicatedsymbol codes or unrelatedCALC_FAILURE are insufficient.",
        "R10-M93-MONEY": "Retain original full-evaluator golden as integration coverage. Direct canonical-text parametrization contains literal100000000.12345678901234567890123456789 and requires that exact text from plain/canonicalJSON. Typed standalonegolden rebuilds check_record from originalprev_hash/at_utc_ns, then checks literal bodyhash and all4015originalbytes. Primary credit requires an actual direct long-financialDecimal assertion and/or typed originalrecord reconstruction literal assertion; classify separately from original approved_case CALC_FAILURE before the full-evaluator oracle. Formatting-only shortDecimal failures alone do not establish highprecision financial preservation.",
    }
    inherited = {row["id"]: row for row in provisional["reusable_rows"]}
    old_by_id = {row["id"]: row for row in old["mutants"]}
    scope_proofs, test_reference_files = [], set()
    for row in catalogue["mutants"]:
        original = old_by_id[row["id"]]
        if row["id"] in additions:
            row["tests"] = [*original["tests"], *additions[row["id"]]]
            row["primary_oracle"] = primary[row["id"]]
            row["previous_run0002_disposition"] = "PRIMARY_NOT_REACHED_INDIRECT_POSITIVE_FAILURE" if row["id"] == "R10-M93-MONEY" else "SURVIVED"
            row["new_selector_baseline_and_primary_review_required"] = True
        if row["id"] in inherited:
            evidence = inherited[row["id"]]
            row["inherited_accepted_evidence"] = {
                "executed_commit": OLD_COMMIT, "run": "mutation-executions/run-0002",
                "baseline_id": evidence["baseline_id"], "source_read_reuse_proof": catalogue["current_execution_scope"]["reuse_proof"],
                "primary_review": evidence["primary_review"],
                "credit_scope": "PUBLIC_RETAINED_ENCODING_NORMAL_FORM_ONLY" if row["id"] == "R10-BRAKE-TIE" else "EXACT_PRIMARY_BEHAVIORAL_CONTRACT_ONLY",
                "executed_at_current_checkpoint": False,
            }
        raw = (ROOT / row["path"]).read_bytes()
        assert sha(raw) == original["base_source_sha256"]
        node = qualified_nodes(ast.parse(raw))[row["scope"]]
        row["scope_first_line"] = node.lineno
        row["scope_end_line"] = node.end_lineno
        row["scope_ast_sha256"] = sha(ast.dump(node, include_attributes=False).encode())
        mutant = common.mutated_bytes(raw, row)
        assert sha(mutant) == original["mutant_source_sha256"]
        compile(mutant, "<v8-design:" + row["id"] + ">", "exec", dont_inherit=True)
        immutable_keys = ("id", "path", "scope", "status", "missing_control", "local_old", "local_new", "old", "new", "base_source_sha256", "mutant_source_sha256", "equivalence_proof")
        assert all(row.get(key) == original.get(key) for key in immutable_keys), row["id"]
        if row["id"] not in THREE:
            assert row["tests"] == original["tests"] and row["primary_oracle"] == original["primary_oracle"]
        references = []
        for selector in row["tests"]:
            rel, name = selector.split("::")
            test_reference_files.add(rel)
            test_node = next(item for item in ast.parse((ROOT / rel).read_bytes()).body if isinstance(item, ast.FunctionDef) and item.name == name)
            references.append({"selector": selector, "path": rel, "function": name, "first_line": test_node.lineno, "end_line": test_node.end_lineno, "sha256": before[rel], "definition_including_decorators_ast_sha256": sha(ast.dump(test_node, include_attributes=False).encode())})
        row["selected_test_references"] = references
        scope_proofs.append({"id": row["id"], "same_original_source_bytes": True, "same_original_mutant_bytes": True, "scope_first_line": node.lineno, "scope_end_line": node.end_lineno})
    pin_paths = set(old["source_and_selected_test_sha256"]) | test_reference_files
    catalogue["source_and_selected_test_sha256"] = {rel: before[rel] for rel in sorted(pin_paths)}
    catalogue["execution_protocol"][0] = "Current clean checkpoint665bbc6e. Preserve immutable run0002/12337caf evidence and53accepted source-read-linked kills; run ONLY3unresolved IDs after each new unique selector set is green under fixed image/environment. No new kill or phaseacceptance is claimed by this catalogue."
    assert len(catalogue["mutants"]) == 58
    assert sum(row["status"] == common.READY for row in catalogue["mutants"]) == 56
    assert sum(row["status"] == common.EQUIVALENT for row in catalogue["mutants"]) == 2
    output = BASE / "r10-mutation-catalogue-design-v8.json"
    data = canonical(catalogue)
    common.validate_catalogue(data, sha(data), ROOT)
    if output.exists():
        assert output.read_bytes() == data, "Never overwrite differing v8 bytes"
    else:
        output.write_bytes(data)
    proof = copy.deepcopy(provisional)
    proof["schema"] = "r10-v8-accepted-run0002-source-read-reuse-v1"
    proof["status"] = "READ_REUSE_PROOF_AT_665BBC6E_NO_NEW_EXECUTION_OR_PHASE_ACCEPTANCE"
    proof["created_utc"] = datetime.now(timezone.utc).isoformat()
    proof["authorized_by_root"] = "Explicit v8 refresh at665bbc6e;53accepted inherited kills plus3targeted unresolved reruns only."
    proof["current_commit"] = HEAD
    proof["old_commit"] = OLD_COMMIT
    proof["catalogue_refreshed"] = True
    proof["canonical_inventory_before"] = before
    proof["canonical_inventory_after"] = common.inventory(ROOT)
    assert proof["canonical_inventory_after"] == before
    proof["strict_inventory_added"] = []
    proof["strict_inventory_removed"] = []
    proof["snapshot_scope"] = "Exact same strict896-file inventory as immutable bundle2;890identical, only4assigned testmodules+2docs differ. No src/helper/fixture/conftest/config/lock change."
    proof["new_catalogue_sha256"] = sha(data)
    proof["known_inventory"]["changed"] = changed
    proof["all58_exact_mutation_byte_proofs"] = scope_proofs
    proof["retained_bundle_harness_sha256"] = {
        rel: sha((bundle_path.parent / rel).read_bytes()) for rel in bundle["harness_sha256"]
    }
    assert proof["retained_bundle_harness_sha256"] == bundle["harness_sha256"]
    proof["current_loose_harness_sha256"] = {
        rel: sha((BASE / rel).read_bytes()) for rel in bundle["harness_sha256"]
        if rel not in {"catalogue.json", "r9_classifier.py"}
    }
    assert all(bundle["harness_sha256"][rel] == digest for rel, digest in proof["current_loose_harness_sha256"].items()), "Harness drift invalidates reuse"
    r9_path = ROOT / ".cache/p4-impl/R9/run_mutations.py"
    r9_raw = r9_path.read_bytes()
    assert sha(r9_raw) == bundle["classifier_provenance"]["r9_runner_sha256"]
    r9_lines = r9_raw.decode("utf-8").splitlines(keepends=True)
    r9_functions = {}
    for name in ("parse_junit", "classify"):
        nodes = [node for node in ast.parse(r9_raw).body if isinstance(node, ast.FunctionDef) and node.name == name]
        assert len(nodes) == 1
        node = nodes[0]
        r9_functions[name] = sha("".join(r9_lines[node.lineno - 1:node.end_lineno]).encode("utf-8"))
    assert r9_functions == bundle["classifier_provenance"]["exact_function_sha256"]
    proof["classifier_reuse_boundary"] = {
        "retained_exact_bundle_classifier_sha256": bundle["harness_sha256"]["r9_classifier.py"],
        "historical_classifier_provenance": bundle["classifier_provenance"],
        "provenance_source_path": r9_path.relative_to(ROOT).as_posix(),
        "provenance_source_is_ignored_cache_not_canonical_inventory": True,
        "separately_verified_current_runner_sha256": sha(r9_raw),
        "separately_verified_current_exact_function_sha256": r9_functions,
        "new_catalogue_intentionally_differs_from_old": True,
    }
    proof["image_id"] = bundle["image_id"]
    proof["runtime_environment_reuse_boundary"] = "Old executions retain actual pinnedimage/Python3.14.8/Linux/privateimport/bytecodeproof. No newruntimeclaim or image lookup. Rootmust use same immutableimage/profile for3newgroups."
    proof["source_read_limit"] = "AST ignores only comments/sourcecoordinates. Equality includes decorators/parameters/body/constants. Top-level imports+otherstatements and unchangedhelpers are compared separately; alltransitivefiles exact. No claimofnewexecution; historical XML/inventories/importhashes preserved."
    proof["finalization_requirements"] = ["Independent catalogue/reuseproof readreview before root-only prepare/execution.", "Rootmust select ONLY3unresolved IDs; same58catalogue remains for traceability, not a requesttorerun53.", "Run3new green selectorbaselines then3mutants under exactimage/profile and inspect actualunmasked primary failures; no automaticcredit.", "Finalwholegate and rootacceptance remain outstanding; noR10acceptance from53reuse or static58compile."]
    proof_path = BASE / "mutation-catalogue-v8-reuse-proof.json"
    if proof_path.exists():
        prior = proof_path.read_bytes()
        if sha(prior) == "3d99c2cea070cebdb0843e73ed5bb95825cb3607eb1d379430d4ef69241c7b33":
            history = BASE / "mutation-catalogue-v8-reuse-proof-initial-3d99c2ce.json"
            if history.exists():
                assert history.read_bytes() == prior
            else:
                history.write_bytes(prior)
    proof["evidence_precision_correction"] = {
        "preserved_initial_proof_sha256": "3d99c2cea070cebdb0843e73ed5bb95825cb3607eb1d379430d4ef69241c7b33",
        "meaning": "R9 classifier provenance is ignoredcache, not canonical896inventory; currentignoredrunner and exactparse/classifyfunctions separately checked against immutablebundle2. Catalogue/mutation/source semantics unchanged.",
    }
    proof_path.write_bytes(canonical(proof))
    md_path = BASE / "mutation-catalogue-v8-reuse-proof.md"
    md_path.write_text("""# R10 v8 source-read reuse proof

Authorized clean checkpoint665bbc6e; old executed bytes12337caf/run-0002 remain immutable. No prepare, tests, mutants, containers or product imports ran here. Static validation reconstructs/compiles all58 edits in memory only.

Strict current inventory matches the same896paths:890 byte-identical;4 assigned test modules plus HANDOFF/readme-answers changed. Every production source, transitive helper/conftest, fixture, config and lock remains byte-identical. The4changed modules retain imports and all non-definition AST; existing helpers and53selected definitions/decorators/parameters are unchanged. No unchanged definition references a changed/added test. Historical originals were read via git-show12337caf and checked against bundle2 SHA first. Per-row proof links original green baseline, complete case/collection inventories, actual XML/log/privateimport hashes and first29/last29 manual acceptance. All58 original/mutant source hashes and exact local edits remain unchanged.

Reuse53accepted kills:52behavioral plus BRAKE-TIE public retained-encoding normal-form only. Those53 were executed at the old checkpoint, never claimed re-executed here. Two schema-proved equivalents receive zero kill credit. Preserve historical automatic54kills: M93's old positive CALC_FAILURE did not reach its literal oracle and is not one of53accepted.

Only3rows add controls, retaining all old selectors: M33-V uses raw5s/economic10s same-depth passing baseline/equality and a direct refusal at5s+1ns; M35-GLOBAL-E faults only currentglobal while separately judged symbolNTCs stay empty; M93 retains old fullgolden and adds8literalDecimal cases plus typed standalonegolden reconstruction with originalcoords/full4015bytes. New baselines and3actualmutants are mandatory. A new automaticassertionkill alone earns no credit: inspect the unmasked primary. Decimal formatting-only or old fullgolden prerequisite failure is insufficient for the financialprecision claim.

The same reviewed harness bytes and pinned image are retained as historical evidence; no runtime/image lookup or new execution is claimed. Rootmust use identical profile/image for3newgroups. This source-read equivalence is deliberately narrower than a wholefile-hash equality for changedtestmodules; AST includes decorators/body/constants while independent comparisons cover imports/globals/helpers and exact transitive bytes. New collection/hooks/helper/source/fixture/config/image changes invalidate affected inheritance. Independent readreview and finalwholegate/rootacceptance remain required; R10 is not accepted by this proof.
""", encoding="utf-8")
    refresh = {
        "schema": "r10-mutation-catalogue-v8-refresh-v1", "created_utc": datetime.now(timezone.utc).isoformat(),
        "owner": "/root/venues_review", "checkpoint": HEAD, "status": "STATIC_REFRESH_READY_FOR_INDEPENDENT_READ_REVIEW",
        "old_catalogue_sha256": sha(old_path.read_bytes()), "new_catalogue_sha256": sha(data),
        "canonical_inventory_count": len(before), "canonical_inventory_equal_before_after": True,
        "canonical_write_operations": 0, "prepare_runs": 0, "baseline_runs": 0, "mutant_runs": 0,
        "entry_count": 58, "static_ready_count": 56, "proved_equivalent_zero_credit": 2,
        "exact_unchanged_source_and_local_mutant_count": 58, "in_memory_compile_and_exact_common_validation": 58,
        "inherited_accepted_kills": 53, "inherited_behavioral": 52, "inherited_public_normal_form": 1,
        "updated_selector_primary_rows": THREE, "fresh_execution_required_only": THREE,
        "reference_pin_count_before": len(old["source_and_selected_test_sha256"]), "reference_pin_count_after": len(pin_paths),
        "changed_current_reference_pins": {rel: {"old": old["source_and_selected_test_sha256"].get(rel), "current": before[rel]} for rel in sorted(pin_paths) if old["source_and_selected_test_sha256"].get(rel) != before[rel]},
        "changed_known_inventory": changed,
        "outputs_sha256": {path.name: sha(path.read_bytes()) for path in (output, proof_path, md_path)},
        "immutable_previous_inputs_sha256": {path.relative_to(ROOT).as_posix(): sha(path.read_bytes()) for path in (old_path, bundle_path, BASE / "mutation-executions/run-0002/results.json")},
        "scope_limit": "Metadata/selector/primary refresh and source-read inheritance only. Rootexecution/manualprimaryreview/finalwholegate remain outstanding.",
    }
    refresh_path = BASE / "mutation-catalogue-v8-refresh.json"
    if refresh_path.exists():
        prior = refresh_path.read_bytes()
        if sha(prior) == "d3705cde0fa657f4f27eeac0ec66a59d0c8db3287da1745818990a91611cae33":
            history = BASE / "mutation-catalogue-v8-refresh-initial-d3705cde.json"
            if history.exists():
                assert history.read_bytes() == prior
            else:
                history.write_bytes(prior)
    refresh_path.write_bytes(canonical(refresh))
    assert r9_path.read_bytes() == r9_raw
    assert git("rev-parse", "HEAD").decode().strip() == HEAD
    assert not git("status", "--porcelain").strip()
    print(json.dumps({"status": refresh["status"], "outputs_sha256": {**refresh["outputs_sha256"], refresh_path.name: sha(refresh_path.read_bytes())}}, indent=2))


if __name__ == "__main__":
    main()

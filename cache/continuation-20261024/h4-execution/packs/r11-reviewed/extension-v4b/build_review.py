"""Freeze exactly the assigned100 static reviews; never import project/pytest code."""

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024"
PARENT = BASE / "h4-execution/packs/r11-reviewed"
OUT = PARENT / "extension-v4b"
ARCHIVE = BASE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
HEAD = "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shabytes(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


selection_path = OUT / "selection.json"
selection = read(selection_path)
notes_path = OUT / "manual-notes.json"
notes = read(notes_path)
manifest_path = ARCHIVE / "manifest.json"
manifest = read(manifest_path)
assert manifest["head"] == HEAD and len(manifest["files"]) == 1257
assert selection["count"] == 100 and selection["indexes"] == list(range(167, 267))
assert selection["slice_start"] == 100 and selection["slice_end_exclusive"] == 200
assert all(sha(Path(path)) == pin for path, pin in selection["source_inputs_sha256"].items())
selected = selection["original_rows"]
assert len(selected) == len(notes) == 100
assert set(notes) == {row["origin"]["id"] for row in selected}

prior_files = {}
for folder in ("extension-v2", "extension-v3"):
    final = read(PARENT / folder / "pack-finalization.json")
    for name, pin in final["files_sha256"].items():
        path = PARENT / folder / name
        assert sha(path) == pin
        prior_files[str(path)] = pin
    path = PARENT / folder / "pack-finalization.json"
    prior_files[str(path)] = sha(path)
prior_v2 = read(PARENT / "extension-v2/catalogue.json")
prior_v3 = read(PARENT / "extension-v3/catalogue.json")
covered = {row["origin"]["id"] for row in prior_v3["mutations"]}
pending = sorted(
    (row for row in prior_v2["mutations"]
     if row.get("primary_causal_review", {}).get("status") == "PENDING_NOT_REVIEWED"
     and row["origin"]["id"] not in covered),
    key=lambda row: row["origin"]["row_index"],
)
assert len(pending) == 401 and pending[100:200] == selected
assert not ({r["origin"]["id"] for r in pending[:100]} & set(notes))
legacy = selected[0]["legacy_table"]
assert sha(Path(legacy["path"])) == legacy["sha256"]
prior_files[legacy["path"]] = legacy["sha256"]
cef_pack_path = BASE / "h4-execution/packs/r11-explicit-fail/catalogue.json"
assert sha(cef_pack_path) == "a133d10e44d2031dc88a465b936f868e869c259be7757645515ced6d9abe39cd"
cef_pack = read(cef_pack_path)
assert cef_pack["source_head"] == HEAD and cef_pack["source_manifest_sha256"] == sha(manifest_path)

text_cache = {}
tree_cache = {}
source_pins = {}


def text(path):
    if path not in text_cache:
        raw = (SOURCE / path).read_bytes()
        assert shabytes(raw) == manifest["files"][path], path
        source_pins[path] = shabytes(raw)
        text_cache[path] = raw.decode("utf-8")
        tree_cache[path] = ast.parse(text_cache[path], filename=path)
    return text_cache[path]


def definition(path, qualified):
    text(path)
    node = tree_cache[path]
    for part in qualified.split("."):
        found = [item for item in node.body
                 if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                 and item.name == part]
        if len(found) != 1:
            return None
        node = found[0]
    return node


def ref(path, qualified, selector=None):
    node = definition(path, qualified)
    assert node is not None, (path, qualified)
    contents = text(path)
    first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    segment = "".join(contents.splitlines(keepends=True)[first - 1:node.end_lineno])
    result = {
        "path": path, "qualified_name": qualified, "selector": selector,
        "file_sha256": source_pins[path], "first_line": first, "last_line": node.end_lineno,
        "definition_source_sha256": shabytes(segment.encode()),
        "definition_ast_sha256": shabytes(ast.dump(node, include_attributes=False).encode()),
        "decorators": [ast.get_source_segment(contents, d) for d in getattr(node, "decorator_list", [])],
        "assertions": [], "raises": [], "pytest_and_wait_calls": [],
    }
    for item in ast.walk(node):
        if isinstance(item, ast.Assert):
            result["assertions"].append({"line": item.lineno, "source": ast.get_source_segment(contents, item)})
        elif isinstance(item, ast.Raise):
            result["raises"].append({"line": item.lineno, "source": ast.get_source_segment(contents, item)})
        elif isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
            if (isinstance(item.func.value, ast.Name) and item.func.value.id == "pytest") or item.func.attr == "wait_for":
                result["pytest_and_wait_calls"].append({"line": item.lineno, "source": ast.get_source_segment(contents, item)})
    return result


CTL = "src/trader/admin/ctl/virtual_account.py"
INPUTS = "src/trader/risk/inputs.py"
ENGINE = "src/trader/risk/engine.py"
STORE = "src/trader/risk/memory_store.py"
WIRING = "tests/unit/ctl/test_risk_engine_wiring.py"
COLLECTOR = "tests/unit/risk/test_collector.py"
EVALUATE = "tests/unit/risk/test_engine_evaluate.py"
RECHECK = "tests/unit/risk/test_engine_recheck.py"
CONFIG = "tests/unit/config/test_risk_keys.py"
FAKES = "tests/unit/risk/fakes.py"
SHARED = {
    CTL: ["_risk_selection", "_configured_model", "_offline_limits", "build_risk_engine", "policy_terms_from_settings", "UnkeyedTerms", "risk_release_sha256"],
    INPUTS: ["PolicyTerms.policy", "VenueSources", "SyntheticBrackets", "RiskCollector.__init__", "RiskCollector.collect"],
    STORE: ["_model", "_record", "_receipt"],
    "src/trader_domain/risk_inputs.py": ["synthetic_paper_table"],
    "src/trader_domain/risk_records.py": ["ChainedRecord", "RiskCheckRecord"],
    WIRING: ["_runtime", "_settings", "runtime", "paper_runtime", "book_runtime", "defaults", "_unkeyed", "Rig", "_rig", "_engine", "_collector_of", "_packet", "_rig_free_unkeyed", "_policy_hash", "_term_values", "_another", "_with_value", "_copy_sources", "_oracle"],
    COLLECTOR: ["FixedStageA", "LoggedClock", "LoggedGuard", "LoggedLeverage", "_Forbidden", "_terms", "_stage_a", "_virtual", "_bounds", "_guards", "_collector", "_collect", "_referenced", "_repository", "_held_case", "_bybit_account", "_bybit", "_reduction", "_never", "_reducing_collector", "_listed", "_genesis", "_simulation", "_scoped"],
    EVALUATE: ["_NoClockProbe", "_ServerTime", "_clock_config", "World", "_world", "_simulation_world", "_close_world", "Source", "Rig", "_rig", "_committed", "_codes", "_same_record", "_cites", "_fence_charge", "_fence_budget", "StalledDepth", "RaisingGuard", "_tapped_repository", "_two_record_unit"],
    RECHECK: ["_approved", "_recheck", "_ledger", "_item", "_held", "_live", "_evaluation", "_successor", "_assert_replaced", "_queue", "_policy", "_guard_with", "_commit_state", "_state", "_at_valid_until", "_other_limit_set", "_gate_code", "_working_limits", "_kill_state", "_held_position", "_position_unknown"],
    CONFIG: ["_key_bindings", "_reads_in", "_production_trees", "_ReadLog", "_consumed_by_the_limit_set", "_calls_the_limit_set"],
    FAKES: ["FixedClock", "CountingReservationIds", "TapSpy"],
    "tests/unit/risk/test_memory_store.py": ["_case", "_unit"],
}
shared_refs = [ref(path, name) for path, names in SHARED.items() for name in names]
primary_refs = {}
lineages = []
rows = []
blockers = []
decisions = []
for original in selected:
    identity = original["origin"]["id"]
    manual = notes[identity]
    row = deepcopy(original)
    assert row["primary_causal_review"]["status"] == "PENDING_NOT_REVIEWED"
    contents = text(row["path"])
    assert source_pins[row["path"]] == row["base_sha256"]
    app = row["application"]
    scope = app["scope"]
    node = None if scope is None else definition(row["path"], scope)
    assert scope is None or node is not None
    lines = contents.splitlines(keepends=True)
    first, last = (1, len(lines)) if node is None else (node.lineno, node.end_lineno)
    body = "".join(lines[first - 1:last])
    count = body.count(app["old"])
    lineage = {
        "id": row["id"], "origin": row["origin"], "path": row["path"],
        "base_sha256": source_pins[row["path"]], "scope": scope,
        "first_line": first, "last_line": last,
        "physical_full_scope_sha256": shabytes(body.encode()),
        "original_old": app["old"], "original_new": app["new"],
        "exact_current_anchor_matches": count,
        "prior_static_edit_proof": row["current_static_edit_review"],
        "fresh_compile_or_execution": False,
    }
    if count == 1:
        changed_body = body.replace(app["old"], app["new"], 1)
        changed = "".join(lines[:first - 1]) + changed_body + "".join(lines[last:])
        actual = shabytes(changed.encode())
        assert actual == row["candidate_mutant_sha256"]
        assert row["current_static_edit_review"]["status"] == "EXACT_STATIC_EDIT_VALID_NOT_EXECUTED"
        lineage.update(mutated_full_scope_sha256=shabytes(changed_body.encode()),
                       candidate_complete_target_sha256=actual,
                       static_status="EXACT_CURRENT_BYTES_AND_PRIOR_COMPILE_PROOF_REUSED")
    else:
        assert identity in {"R11-DRYRUN-RESERVES", "C7-M09"} and count == 0
        assert manual["status"] == "BLOCKED"
        lineage.update(static_status="ORIGINAL_ANCHOR_ABSENT_NO_REANCHOR_INVENTED",
                       candidate_complete_target_sha256=None)
    lineages.append(lineage)
    refs = []
    for selector in row["primary_nodes"]:
        assert "::" in selector, selector
        path, name = selector.split("[", 1)[0].split("::", 1)
        if selector not in primary_refs:
            primary_refs[selector] = ref(path, name, selector)
        refs.append(primary_refs[selector])
    missing = []
    for selector in row["tests"]:
        assert "::" in selector
        path, name = selector.split("[", 1)[0].split("::", 1)
        if definition(path, name) is None:
            missing.append(selector)
    if missing:
        assert identity == "C5-M06" and manual["status"] == "BLOCKED"
    row["status"] = manual["status"]
    row["primary_causal_review"] = {
        "status": "READ_ONLY_CURRENT_CEF_SOURCE_NAMED_ORACLE_REVIEW",
        "oracle_kind": manual["oracle_kind"], "expected_behavior": manual["reason"],
        "references": refs, "shared_helpers": "reviewed-functions.json",
        "complete_mutant_lineage": "lineages.json",
        "assertion_policy": "READY eligibility uses current reviewed driver call AssertionError/exact pytest.fail.Exception with designated named primary, same-source green baseline, zero import/collection/setup errors, native source origins/settings and exact restoration. This driver restriction is not the product specification. PLAN339-347 requires a named causal failing test; exact raw semantic exception holds can be reviewed later through a per-row expected-semantic registry and bounded native controls. No arbitrary exception credit or test rewrite.",
        "fresh_kill_credit": 0,
    }
    row["prior_review_trace"] = {
        "catalogue": str(PARENT / "extension-v2/catalogue.json"),
        "catalogue_sha256": sha(PARENT / "extension-v2/catalogue.json"),
        "prior_status": "BLOCKED", "prior_oracle_review": "PENDING_NOT_REVIEWED",
        "selection_position_in_frozen401": row["origin"]["row_index"] - 67,
    }
    row["current_source_head"] = HEAD
    row["disposition"] = ("Eligibility only; no current runtime claim. " if row["status"] == "READY"
                          else "BLOCKED under current review/driver; no permanent product-gate exclusion. ") + manual["reason"]
    row["original_tests_primaries_and_mutation_preserved"] = True
    assert all(row[key] == original[key] for key in ("id", "origin", "legacy_table", "path", "application", "tests", "primary_nodes", "base_sha256", "current_static_edit_review"))
    rows.append(row)
    decision = {"id": row["id"], "origin_id": identity,
                "original_row_index": row["origin"]["row_index"],
                "pending401_position": row["origin"]["row_index"] - 67,
                **manual, "primary_nodes": row["primary_nodes"]}
    decisions.append(decision)
    if row["status"] == "BLOCKED":
        blockers.append({**decision, "missing_original_selector_definitions": missing,
                         "current_native_execution_claimed": False,
                         "not_an_import_or_infrastructure_classification": manual["oracle_kind"] == "SEMANTIC_EXCEPTION_REVIEW"})

assert len(rows) == 100 and Counter(r["status"] for r in rows) == Counter(READY=89, BLOCKED=11)
assert [r["origin"]["row_index"] for r in rows] == list(range(167, 267))

SEMANTICS = {
    "C6-M34": ("ValueError", "the runtime was built from other settings", [ref(CTL, "_risk_selection"), ref(CTL, "_offline_limits"), ref(CTL, "_configured_model")], "Valid same-row native runtime built independently with risk_per_trade0.004; mutated engine offline set uses0.005, then exact content-hash guard refuses before positive assertions."),
    "C6-M12": ("ValueError", "the runtime was built from other settings", [ref(CTL, "_risk_selection"), ref(CTL, "_offline_limits"), ref(CTL, "_configured_model")], "Native USER_SET and mutated engine REGISTRY_DEFAULT disagree only at matched status, on valid identical HUMAN rows."),
    "C6-M20": ("TypeError", "an InstrumentSource names each instrument's family", [ref(CTL, "build_risk_engine"), ref(INPUTS, "SyntheticBrackets.__init__")], "Valid default composition intentionally omits instruments; mutated owned=None reaches required SyntheticBrackets constructor before direct port assertions."),
    "C6-M22": ("FileNotFoundError", "[Errno 2] .../src/trader/risk/notes.txt", [ref(WIRING, "_copy_sources"), ref(WIRING, "test_the_release_identity_follows_every_risk_source_byte_and_nothing_else")], "One retained primary has an independent release hash assertion; another copies folders using the mutated source-pattern tuple and then writes a file into the omitted folder. Preserve this exact mixed fixture/source lineage; do not choose an alternate selector here."),
    "C5-M23": ("NativeStageAUnavailable", "the fixture producer is unavailable", [ref(COLLECTOR, "FixedStageA.__call__"), ref(INPUTS, "RiskCollector._stage_a_of"), ref(INPUTS, "RiskCollector.collect")], "A valid own-clock fallback case deliberately marks StageA unavailable and expects stage_a=None plus one pin; rethrow escapes the actual collect call before packet assertions."),
    "C7-M06": ("builtins.TimeoutError", "", [ref(EVALUATE, "StalledDepth"), ref(EVALUATE, "test_a_reduction_completes_while_an_entry_stalls_under_the_lock_and_the_guard_raises"), ref(ENGINE, "RiskEngine.evaluate")], "The entry is genuinely stalled under admission; only the reduction's added lock blocks the existing asyncio.wait_for(...,timeout=10). This is the test's semantic deadlock witness, not host/per-test/pack resource timeout; current limits unchanged."),
    "C7-M15": ("OSError", "disk full", [ref(EVALUATE, "test_a_raising_tap_aborts_the_swap_and_raises_an_audit_write_error"), ref(STORE, "MemoryRiskRepository._write_tap"), ref(FAKES, "TapSpy.append")], "The valid original other parameter raises OSError at the second tap append; missing AuditWriteError wrapping escapes the expected-type context before atomic-root assertions."),
}
for blocked in blockers:
    identity = blocked["origin_id"]
    if identity in SEMANTICS:
        kind, message, trace, fixture = SEMANTICS[identity]
        blocked["semantic_exception_review"] = {
            "label": "SEMANTIC_EXCEPTION_REVIEW", "expected_potential_class": kind,
            "expected_potential_message": message, "producer_trace": trace,
            "valid_baseline_fixture_and_call": fixture,
            "actual_exception_observed_here": False,
            "promotion_requires": "Root-reviewed per-row expected semantic registry, fresh same-source green baseline, named call-phase causal audit, zero import/collection/setup errors and full native pins/restoration; no automatic credit.",
        }

acceptance_path = BASE / "h4-execution/acceptance/first302.json"
acceptance = read(acceptance_path)
assert acceptance["status"] == "ROOT_ACCEPTED_BOUNDED_H4_FIRST302" and acceptance["total_accepted"] == 302
accepted_c3 = [r for r in acceptance["kill_table"] if r["id"] in {"H4-R11-C3-M1", "H4-R11-C3-M22"}]
assert len(accepted_c3) == 2
totals = {
    "inventory": {"original_rows": 468, "historical_exclusion_metadata_only": 41, "all_inventory_rows": 509},
    "prior67_reviewed": {"accepted_C3_reused": 2, "eligible_unexecuted": 57, "review_holds": 8},
    "this100_delta": {"eligible_unexecuted": 89, "review_holds": 11, "fresh_kill_credit": 0},
    "prior67_plus_this100_only": {"original_reviewed": 167, "accepted_C3_reused": 2,
                                   "eligible_unexecuted": 146, "review_holds": 19,
                                   "original_unreviewed": 301, "historical_exclusions": 41},
    "parallel_first100": {"owner": "kr4_review", "pending401_positions": [0, 100],
                           "original_row_indexes": [67, 166],
                           "not_counted_until_separate_frozen_authority": True},
    "all_previous_decisions_preserved": True,
    "302_root_acceptance_receipt_referenced_not_reaudited_or_reexecuted": {"path": str(acceptance_path), "sha256": sha(acceptance_path)},
}
assert sum((2, 146, 19, 301, 41)) == 509

pack = {
    "schema": "h4-pack-v1", "pack_id": "r11-reviewed-extension-v4b-cef",
    "status": "FROZEN_ASSIGNED100_DELTA_89_ELIGIBLE_11_HOLDS_NATIVE_PENDING",
    "source_head": HEAD, "source_file_count": 1257,
    "source_manifest_sha256": sha(manifest_path),
    "source_archive_sha256": cef_pack["source_archive_sha256"],
    "mutations": rows, "delta_only_not_full509_catalogue": True,
    "exact_original_row_indexes": list(range(167, 267)),
    "frozen401_selection_slice": [100, 200],
    "fresh_kill_credit": 0, "acceptance_complete": False,
}
write("catalogue.json", pack)
write("lineages.json", {"schema": "h4-complete-scoped-lineages-v1", "source_head": HEAD,
                        "source_manifest_sha256": sha(manifest_path), "rows": lineages,
                        "new_compile_or_mutant_executions": 0})
write("reviewed-functions.json", {"schema": "h4-current-cef-named-oracle-index-v1",
                                  "source_head": HEAD, "primary_selectors": list(primary_refs.values()),
                                  "shared_helpers_and_fixtures": shared_refs,
                                  "fixture_constants_read": {
                                      WIRING: ["ROW_CHANGES", "METHOD_NAMES", "OTHER_SETTINGS", "INEXACT"],
                                      RECHECK: ["MOVES"],
                                      "tests/unit/risk/test_guard_selection.py": ["_M1_NAMES", "_HIS"],
                                  },
                                  "native_collection_performed": False})
write("blockers.json", {"schema": "h4-r11-v4b-exact-holds-v1", "source_head": HEAD,
                        "rows": blockers, "count": 11,
                        "raw_semantic_exception_policies_are_driver_not_product_spec": True,
                        "root_plan_instruction": "PLAN339-347 requires named causal failing tests, not AssertionError-only; semantic holds are temporary review debt pending per-row provenance/native controls. No arbitrary exception credit, original-test rewrite or financial guard relaxation.",
                        "native_outcomes_claimed": 0})
review = {
    "schema": "h4-r11-extension-v4b-current-cef-review-v1",
    "status": "FROZEN100_NEW_SOURCE_ORACLE_DECISIONS_NO_NATIVE_CREDIT",
    "source_head": HEAD, "source_files": 1257,
    "source_manifest_sha256": sha(manifest_path),
    "source_archive_sha256_reused": cef_pack["source_archive_sha256"],
    "catalogue_sha256": sha(OUT / "catalogue.json"),
    "exact_selected_original_indexes": list(range(167, 267)),
    "selection": "Original401 PENDING_NOT_REVIEWED rows after frozen v3, sorted original row_index; exactly positions[100:200]. kr4_review owns the disjoint first100. No earlier67 oracle re-review.",
    "board_read": "Current canonical HANDOFF latest Now plus H4 ROOT work-board claim read before work; no source ownership conflict. This writer owns only extension-v4b cache files.",
    "new_reviewed_originals": 100, "new_READY_eligibility_only": 89, "new_BLOCKED": 11,
    "decisions": decisions, "totals": totals,
    "source_and_test_pins": source_pins,
    "prior_v2_v3_and_original_legacy_pins_unchanged": prior_files,
    "exact_original_tests_primaries_and_mutation_payloads_preserved": True,
    "native_producer_fixtures_reviewed_not_transplanted": True,
    "static_candidate_proofs": "Exact current base/scoped bytes and full target candidate hashes verified; unchanged prior static compile proofs reused, not recompiled. Two original anchor0 problems remain blocked; no replacement invented.",
    "named_selector_scope": "Only exact original named function/case selectors; none broadened to a module. Native collection and all actual baseline/failure classifications remain pending.",
    "tests_started": 0, "project_imports": 0, "pytest_imports": 0,
    "mutant_executions": 0, "Docker_calls": 0, "Git_actions": 0,
    "source_or_Handoff_edits": 0, "fresh_kill_credit": 0, "acceptance_complete": False,
    "stop": "Assigned100 decisions complete; do not expand to other rows or replay302. Root owns independent review/native release and combined totals with parallel first100.",
}
assert all(sha(Path(path)) == pin for path, pin in prior_files.items())
assert all(sha(SOURCE / path) == pin for path, pin in source_pins.items())
assert sha(cef_pack_path) == "a133d10e44d2031dc88a465b936f868e869c259be7757645515ced6d9abe39cd"
write("review.json", review)
names = ["selection.json", "manual-notes.json", "build_review.py", "catalogue.json", "lineages.json", "reviewed-functions.json", "blockers.json", "review.json"]
write("pack-finalization.json", {"status": "FROZEN_ASSIGNED100_DELTA_ONLY_NATIVE_PENDING",
                                 "source_head": HEAD,
                                 "files_sha256": {name: sha(OUT / name) for name in names},
                                 "new_original_decisions": 100, "READY_eligibility_only": 89,
                                 "BLOCKED": 11, "source_and_prior_pins_unchanged": True,
                                 "tests_imports_mutants_Docker_Git": 0,
                                 "fresh_kill_credit": 0, "acceptance_complete": False})
print(json.dumps({"status": review["status"], "new_original_decisions": 100,
                  "READY_eligibility_only": 89, "BLOCKED": 11,
                  "catalogue_sha256": sha(OUT / "catalogue.json"),
                  "review_sha256": sha(OUT / "review.json"),
                  "finalization_sha256": sha(OUT / "pack-finalization.json")}))

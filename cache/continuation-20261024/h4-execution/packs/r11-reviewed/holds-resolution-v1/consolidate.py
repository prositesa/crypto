"""Read retained held-row evidence only; cache output, no project imports/execution."""

import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
HERE = Path(__file__).resolve().parent
PACK = HERE.parent
ARCHIVE = CACHE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
ORIGINAL = ROOT / ".cache/p4-impl/R11/mutations.json"
HISTORICAL = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152"
OVERLAYS = {
    "extension-v2": "099a90c23899717e8782e1ff22b0e01b5d8c1bf2f011a2c6b3224aed7290e3dd",
    "extension-v3": "aeefb8de5c460037a63f3c58c24d531b49e1aa5d2ece7caace46415fa001b21e",
    "extension-v4a": "03115b0747ea3a6c0efb000af5a97d71d2f068516bf0b4e1d783eb6639a9483d",
    "extension-v4b": "c72d8e908ebf6c2ba7198c3a66af3bb7b6cb4c2d975d8969540ac91278c4ace5",
    "extension-v5a": "67bbdb2ed123fcf29f9973e10443b13cdc5d9a1ebb39616271a008d5b9356c2b",
    "extension-v5b": "5bb834997bf642162529f680b1bb94ca4c786a52427c82a3f72f56afaff539bf",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    path = HERE / name
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return sha(path)


manifest = read(ARCHIVE / "manifest.json")
assert sha(ARCHIVE / "manifest.json") == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
assert sha(ORIGINAL) == "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a"
input_pins, inventory = {str(ORIGINAL): sha(ORIGINAL)}, {}
for name, expected in OVERLAYS.items():
    path = PACK / name / "catalogue.json"
    assert sha(path) == expected
    input_pins[str(path)] = expected
    for row in read(path)["mutations"]:
        inventory[row["id"]] = (name, row)
assert len(inventory) == 509
originals = [(name, row) for name, row in inventory.values() if row["origin"]["task"] == "R11"]
assert len(originals) == 468
assert all(row.get("primary_causal_review", {}).get("status") != "PENDING_NOT_REVIEWED" for _, row in originals)
accepted_c3 = {"C3-M1", "C3-M22"}
held = sorted(
    [(name, row) for name, row in originals if row["status"] == "BLOCKED" and row["origin"]["id"] not in accepted_c3],
    key=lambda item: item[1]["origin"]["row_index"],
)
assert len(held) == 64
assert sum(row["status"] == "READY" for _, row in originals) == 402

# Normalize already-reviewed semantic evidence without repeating the READY producers/oracles.
block_sources = {
    "extension-v2": "policy-review-holds.json",
    "extension-v3": "mapping-and-policy-blockers.json",
    "extension-v4a": "mapping-and-policy-blockers.json",
    "extension-v4b": "blockers.json",
    "extension-v5a": "mapping-and-policy-blockers.json",
    "extension-v5b": "blockers.json",
}
blocks = {}
for name, filename in block_sources.items():
    path = PACK / name / filename
    data = read(path)
    input_pins[str(path)] = sha(path)
    entries = data if isinstance(data, list) else data["rows"]
    blocks[name] = {row["id"]: row for row in entries}

MANUAL_SIGNATURES = {
    "C3-M13": ("ValueError", "a virtual read cannot precede its genesis", "src/trader_domain/virtual_account.py", "_read_time", "now < created"),
    "C3-M16": ("ValueError", "a static stop lies on the loss side of its entry", "src/trader_domain/virtual_account.py", "VirtualStaticPosition.__post_init__", "loss-side predicate for valid SHORT"),
    "C3-M31": ("IndexError", "index out of range", "tests/unit/risk/test_virtual_account.py", "test_static_usd_m_row_appears_in_account_guard_facts_and_book_exposures", "venue.positions[0]"),
    "C4-M13": ("ValueError", "selected facts belong to this book and its ceiling view", "src/trader/risk/inputs.py", "GuardSelection.__post_init__", "origin.book is not self.book"),
    "C4-M19": ("AttributeError", "'NoneType' object has no attribute 'facts'", "src/trader/risk/inputs.py", "_select_live", "live_facts.facts() with live_facts=None"),
}


def normalized_signature(name, row, evidence):
    causal = row["primary_causal_review"]
    ident = row["origin"]["id"]
    sig = causal.get("semantic_exception_signature") or evidence.get("semantic_exception_signature")
    if sig:
        return {
            "classification": "SEMANTIC_EXCEPTION_REVIEW",
            "exception_class": sig["exception_class"],
            "message": sig["message_exact_or_required_fragment"],
            "message_match_kind": sig.get("message_match_kind", "exact"),
            "producer_trace": sig.get("producer_or_oracle_trace", {key: value for key, value in sig.items() if key.startswith("trace_") or key in ("expression", "named_call_path", "named_call_function", "named_call_expression", "named_call_line")}),
            "retained_exact_signature_evidence": sig,
            "actual_current_exception_observed_by_this_writer": False,
        }
    sig = evidence.get("semantic_exception_review")
    if sig:
        return {
            "classification": "SEMANTIC_EXCEPTION_REVIEW",
            "exception_class": sig["expected_potential_class"],
            "message": sig["expected_potential_message"],
            "message_match_kind": "static_expected_fragment_or_parameter_dependent_as_explicitly_marked",
            "producer_trace": sig["producer_trace"],
            "retained_exact_signature_evidence": sig,
            "actual_current_exception_observed_by_this_writer": False,
        }
    if ident in MANUAL_SIGNATURES:
        cls, message, path, function, expression = MANUAL_SIGNATURES[ident]
        trace = evidence.get("exact_raising_site") or evidence.get("exact_raising_scope") or evidence.get("path")
        return {
            "classification": "SEMANTIC_EXCEPTION_REVIEW",
            "exception_class": cls,
            "message": message,
            "message_match_kind": "contains" if ident == "C3-M31" else "exact",
            "producer_trace": {"path": path, "function": function, "expression": expression, "previously_reviewed_trace": trace},
            "retained_exact_signature_evidence": evidence,
            "actual_current_exception_observed_by_this_writer": False,
        }
    return None


def categories(row, signature):
    causal = row["primary_causal_review"]
    text = " ".join(causal.get("blocking_reasons", [])) + " " + causal.get("oracle_kind", "")
    result = []
    if "ANCHOR" in text:
        result.append("SOURCE_ANCHOR_MISSING_OR_NONUNIQUE")
    if "COMPOSITE" in text:
        result.append("COMPOSITE_PAYLOAD_AUTHORITY")
    if "SELECTOR" in text or "PARAMETER" in text:
        result.append("STALE_ORIGINAL_SELECTOR_OR_PARAMETER")
    if "NO_NAMED_PRIMARY" in text:
        result.append("MISSING_NAMED_PRIMARY")
    if "STRENGTH" in text:
        result.append("UNISOLATED_NAMED_ORACLE")
    if signature:
        result.append("SEMANTIC_EXCEPTION_REVIEW")
    assert result, row["id"]
    return result


rows, target_pins = [], {}
for name, row in held:
    if row["path"] not in target_pins:
        target_pins[row["path"]] = sha(SOURCE / row["path"])
    assert target_pins[row["path"]] == row["base_sha256"] == manifest["files"][row["path"]]
    evidence = blocks[name][row["id"]]
    signature = normalized_signature(name, row, evidence)
    cats = categories(row, signature)
    rows.append({
        "id": row["id"],
        "origin": row["origin"],
        "origin_overlay": str(PACK / name / "catalogue.json"),
        "origin_overlay_sha256": OVERLAYS[name],
        "origin_row_sha256": digest(json.dumps(row, sort_keys=True)),
        "producer_path": row["path"],
        "base_sha256": row["base_sha256"],
        "application": row["application"],
        "candidate_mutant_sha256": row.get("candidate_mutant_sha256"),
        "original_tests": row["tests"],
        "original_primary_nodes": row["primary_nodes"],
        "original_frozen_status": row["status"],
        "original_disposition": row["disposition"],
        "categories": cats,
        "semantic_failure_signature": signature,
        "existing_causal_review": row["primary_causal_review"],
        "existing_hold_evidence": evidence,
        "existing_hold_evidence_path": str(PACK / name / block_sources[name]),
        "current_resolution": "HELD_NO_NEW_EXECUTION_POLICY_OR_MAPPING_APPROVAL",
        "fresh_credit": 0,
    })

# Only three explicitly assigned missing named primary mappings are investigated.
# Their historical raw logs select the original whole module; the actual failure nodes
# and the BYTE-EXACT current test module recover their authority without a new test.
PORTFOLIO = "tests/unit/risk/test_portfolio.py"
portfolio_path = SOURCE / PORTFOLIO
portfolio_sha = sha(portfolio_path)
assert portfolio_sha == "8548d6d3a5303d77d4a1bf9e3f53c4d847d7d518a205a968f2596902aae1b7d2"
assert portfolio_sha == manifest["files"][PORTFOLIO]
portfolio_text = portfolio_path.read_text(encoding="utf-8")
portfolio_functions = {node.name: node for node in ast.parse(portfolio_text).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
MAPPINGS = {
    "RV-P-CONFIGURED-CLUSTERS": ("mutroot-a", ["test_metrics_use_the_statistics_of_the_books_own_graph_not_the_configured_ones"]),
    "RV-P-CONFIGURED-TERMS": ("mutroot-b", ["test_metrics_use_the_statistics_of_the_books_own_graph_not_the_configured_ones", "test_metrics_refuse_a_book_without_its_statistics_and_never_drop_a_row"]),
    "RV-P-BOOK-CONST": ("mutroot-a", ["test_metrics_read_the_asked_book_only"]),
}
mapped, mapping_evidence = [], []
for ident, (part, names) in MAPPINGS.items():
    inherited = next(row for _, row in held if row["origin"]["id"] == ident)
    raw_path = HISTORICAL / part / ".cache/p4-impl/R11" / ("mutation-" + ident + ".log")
    raw_text = raw_path.read_text(encoding="utf-8")
    result_lines = [line for line in raw_text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    assert len(result_lines) == 1
    old_result = json.loads(result_lines[0].removeprefix("LINUX-GATE-RESULT "))
    old_failures = old_result["steps"]["pytest-B"]["report"]["failures"]
    nodes = [PORTFOLIO + "::" + name for name in names]
    assert set(failure["id"] for failure in old_failures) == set(nodes)
    old_test = HISTORICAL / part / PORTFOLIO
    assert sha(old_test) == portfolio_sha
    current = []
    for name in names:
        node = portfolio_functions[name]
        current.append({"selector": PORTFOLIO + "::" + name, "file_sha256": portfolio_sha, "line": node.lineno, "end_line": node.end_lineno, "definition_ast_sha256": digest(ast.dump(node)), "source": ast.get_source_segment(portfolio_text, node), "assertions": [ast.get_source_segment(portfolio_text, n) for n in ast.walk(node) if isinstance(n, ast.Assert)]})
    proposal = copy.deepcopy(inherited)
    proposal["primary_nodes"] = nodes
    proposal["primary_mapping_authority"] = {
        "kind": "RETAINED_ACTUAL_HISTORICAL_FAILURE_NODE_WITH_BYTE_EXACT_CURRENT_TEST_MODULE",
        "original_empty_primary_nodes_preserved_in_frozen_overlay": [],
        "raw_log_path": str(raw_path),
        "raw_log_sha256": sha(raw_path),
        "actual_historical_failed_nodes": nodes,
        "current_test_path": str(portfolio_path),
        "current_and_historical_test_module_sha256": portfolio_sha,
        "historical_test_path": str(old_test),
        "selector_rename": "none; exact original qualified name survives, stronger than a speculative rename",
        "legacy_kills_donated_as_current_acceptance": False,
    }
    if ident == "RV-P-BOOK-CONST":
        proposal["status"] = "BLOCKED"
        signature = {
            "classification": "SEMANTIC_EXCEPTION_REVIEW",
            "exception_class": "trader.risk.inputs.CollectorUnavailable",
            "message": "the book moved since its stamp",
            "message_match_kind": "exact",
            "producer_trace": {"path": "src/trader/risk/inputs.py", "function": "RiskCollector._snapshot", "call": "Portfolio.metrics(SIMULATION) -> collect_book(PAPER,SIMULATION stamp) -> _snapshot"},
            "historical_actual_call_exception": True,
            "current_static_expected_same_contract": True,
            "current_native_execution": False,
        }
        proposal["disposition"] = "Named mapping recovered exactly; strict runtime eligibility still requires per-row semantic review. Valid SIMULATION metrics with PAPER substitution raises CollectorUnavailable before its positive assertions."
        proposal["primary_causal_review"] = {"status": "REVIEWED_MAPPING_RESOLVED_SEMANTIC_EXCEPTION_REVIEW", "semantic_exception_signature": signature, "references": current, "source_head": manifest["head"], "fresh_execution_credit": 0}
        resolution = "MAPPING_RESOLVED_SEMANTIC_EXCEPTION_REVIEW"
    else:
        assert all(any("AssertionError" in line or "DID NOT RAISE" in line for line in failure["lines"]) for failure in old_failures)
        proposal["status"] = "READY"
        proposal["disposition"] = "PROPOSED_STATIC_ELIGIBILITY_ONLY: actual historical named assertion failures recovered; unchanged byte-exact current test and current native producer reviewed, no new execution/acceptance. Root independent approval pending."
        proposal["primary_causal_review"] = {"status": "REVIEWED_MAPPING_RECOVERED_ELIGIBLE_NATIVE_PROOF_PENDING", "references": current, "source_head": manifest["head"], "fresh_execution_credit": 0}
        resolution = "NAMED_MAPPING_RESOLVED_READY_METADATA_PROPOSAL"
    assert proposal["tests"] == inherited["tests"]
    assert proposal["application"] == inherited["application"]
    assert proposal["candidate_mutant_sha256"] == inherited["candidate_mutant_sha256"]
    mapped.append(proposal)
    entry = {"id": inherited["id"], "original_row_index": inherited["origin"]["row_index"], "origin": inherited["origin"], "resolution": resolution, "mapping": proposal["primary_mapping_authority"], "current_unchanged_named_functions": current, "historical_actual_report": old_result["steps"]["pytest-B"]["report"], "historical_failure_excerpts": old_failures, "fresh_execution_credit": 0}
    mapping_evidence.append(entry)
    item = next(item for item in rows if item["id"] == inherited["id"])
    item["current_resolution"] = resolution
    item["resolution_evidence"] = entry
    if ident == "RV-P-BOOK-CONST":
        item["resolved_categories"] = ["SEMANTIC_EXCEPTION_REVIEW"]
        item["resolved_semantic_failure_signature"] = signature
    else:
        item["resolved_categories"] = []

# Three observed semantic exceptions were source-eligible, so are supplemental to,
# never silently inserted into, this exact original64 held-row inventory.
runtime_path = CACHE / "h4-execution/packs/r11-57-cef/handoff-runtime-review.json"
assert sha(runtime_path) == "c399c1acdbbdbbe3db2c452362ed005846572537e3a0bb937691889605838942"
runtime = read(runtime_path)
semantic_ids = {"H4-R11-C2-M11", "H4-R11-C2-M13", "H4-R11-C2-M18"}
supplement = [copy.deepcopy(row) for row in runtime["rows"] if row["id"] in semantic_ids]
assert len(supplement) == 3
assert all(row["status"] == "INFRA" and row["credit"] == 0 and row["restored"] for row in supplement)
runtime_signature_sha = write("observed-c2-semantic-calls.json", {
    "status": "EXISTING_INDEPENDENT_RUNTIME_REVIEW_REUSED_NOT_REAUDITED_OR_RECLASSIFIED",
    "receipt_path": str(runtime_path),
    "receipt_sha256": sha(runtime_path),
    "supplement_outside_original_static64_holds": True,
    "exception_class": "trader.risk.memory_store.InvalidCommit",
    "message_exact": "invalid original H1 ledger",
    "chained_cause_class": "trader_domain.risk_reservations.ReservationInputError",
    "chained_cause_message_exact": "accepted event has no matching prior dispatch",
    "native_trace": ["test _snapshot(repo)", "MemoryRiskRepository.read memory_store.py1624", "_ledger original validation530 and wrapper raise546", "_validate_item_events risk_reservations.py509"],
    "per_row_review": supplement,
    "registry_proposal_only": "Only these exact immutable-target/primary-node/class/message/cause/call-phase contracts after root independent policy approval and same-source GREEN baseline, zero import/setup/collection errors, complete source/private/origin restoration. Never accept arbitrary InvalidCommit or relabel existing raw INFRA. Future rerun/review is root-owned.",
    "new_execution_or_credit": 0,
})

before_categories = Counter(category for row in rows for category in row["categories"])
after_categories = Counter(category for row in rows for category in row.get("resolved_categories", row["categories"]))
after_held = [row for row in rows if row.get("resolved_categories", row["categories"])]
assert len(after_held) == 62
assert before_categories["SEMANTIC_EXCEPTION_REVIEW"] == 43
assert after_categories["SEMANTIC_EXCEPTION_REVIEW"] == 44
assert after_categories["MISSING_NAMED_PRIMARY"] == 1
assert sum(category_counts for category_counts in after_categories.values()) == 63  # one anchor+semantic overlap
mapping_sha = write("three-mapping-proposals.json", {"rows": mapping_evidence, "new_tests_or_assertions": 0, "source_changes": 0, "historical_credit_donated": 0})
catalogue_sha = write("catalogue.json", {
    "schema": "h4-pack-v1",
    "pack_id": "r11-holds-resolution-v1-mapped3",
    "source_head": manifest["head"],
    "source_manifest_sha256": sha(ARCHIVE / "manifest.json"),
    "source_archive_sha256": manifest["archive_sha256"],
    "status": "ROOT_REVIEW_PENDING_STATIC_MAPPING_PROPOSALS_ONLY",
    "mutations": mapped,
    "fresh_kill_credit": 0,
    "acceptance_complete": False,
})
holds_sha = write("remaining64.json", {"status": "EXACT64_FROZEN_SOURCE_HOLDS_PROVENANCE_PRESERVED_WITH_SEPARATE_RESOLUTION_PROPOSALS", "source_head": manifest["head"], "original64_count": 64, "rows": rows, "category_memberships_before": dict(before_categories), "category_memberships_after_two_READY_mapping_proposals": dict(after_categories), "after_proposals_remaining_held_count": 62, "overlap": "H5A-M5 has both nonunique anchor and structural semantic-exception debt", "fresh_credit": 0})
review = {
    "schema": "r11-holds-resolution-static-v1",
    "status": "FROZEN_EXACT64_CONSOLIDATED_TWO_READY_MAPPING_PROPOSALS_ONE_MAPPING_TO_SEMANTIC_HOLD",
    "source_head": manifest["head"],
    "source_manifest_sha256": sha(ARCHIVE / "manifest.json"),
    "source_archive_sha256": manifest["archive_sha256"],
    "inventory": {"original_rows": 468, "previous_source_eligible_rows_not_rereviewed": 402, "accepted_C3_rows_not_replayed": 2, "original_held_rows_consolidated": 64, "historical_exclusion_metadata_unchanged": 41, "total": 509},
    "mapping_proposals": {"eligible_metadata_only": ["RV-P-CONFIGURED-CLUSTERS", "RV-P-CONFIGURED-TERMS"], "mapping_resolved_still_semantic_review": ["RV-P-BOOK-CONST"], "both_original_and_current_test_modules_byte_exact": portfolio_sha, "renamed_or_new_test_invented": False, "frozen_catalogues_changed": False, "parent_independent_approval_required_before_future_native_execution": True},
    "if_root_accepts_two_READY_mapping_proposals": {"source_eligible_category": 404, "separately_accepted_C3": 2, "remaining_source_review_holds": 62, "metadata_only": 41, "runtime_credit_added": 0, "three_observed_C2_runtime_exception_rows_are_separate_supplement_not_already_in_static64": True},
    "remaining_holds_disjoint_priorities": {"source_anchor_missing_or_nonunique": 5, "stale_original_selector_or_parameter": 4, "missing_named_primary": 1, "composite_payload_authority": 8, "unisolated_named_oracle": 1, "semantic_exception_only_without_other_mapping_anchor_debt": 43},
    "remaining_holds_semantic_memberships_including_anchor_overlap": 44,
    "remaining_semantic_message_precision": "Inherited static forecasts remain explicitly unobserved; parameter-dependent KeyError/ValidationError/FileNotFoundError renderings are marked as such and must be pinned by future exact native cause review, never invented as an observed exact string.",
    "bounded_observed_C2_policy_candidates": {"path": "observed-c2-semantic-calls.json", "sha256": runtime_signature_sha, "ids": sorted(semantic_ids), "raw_INFRA_and_zero_credit_preserved": True},
    "inputs": input_pins,
    "current_held_target_file_pins": target_pins,
    "remaining64_sha256": holds_sha,
    "three_mapping_proposals_sha256": mapping_sha,
    "mapped3_catalogue_sha256": catalogue_sha,
    "no_completed_review_repeated": "Only64 frozen held rows and the explicitly assigned three mappings were consolidated.402 READY producer/oracle reviews were not repeated. Existing independently audited C2 receipt reused for exact call signatures; no raw campaign rerun or acceptance relabel.",
    "next_priorities": ["Root review the two recovered historical named assertion mappings; release future native only if approved", "Root narrow per-row semantic exception contract registry/control review, beginning with already observed C2 exact InvalidCommit cause", "Resolve five missing/nonunique producer anchors through explicitly claimed exact source mapping, not old producer transplant", "Resolve four stale selector/parameter and one still-empty named primary mapping with retained original authority", "Resolve eight declared composite payload authorities and one unisolated injection oracle without inventing producer/test edits", "Keep all original exclusions and global H4/final-V obligations explicit; no Phase4 closure claim from metadata"],
    "activity": {"project_imports": 0, "tests": 0, "mutants": 0, "Docker": 0, "Git": 0, "source_or_Handoff_edits": 0, "frozen_catalogue_edits": 0, "fresh_credit": 0},
}
review_sha = write("review.json", review)
for path, expected in input_pins.items():
    assert sha(Path(path)) == expected
assert sha(portfolio_path) == portfolio_sha
final = {"status": review["status"], "original_holds": 64, "new_READY_mapping_proposals": 2, "remaining_holds_after_proposals": 62, "source_head": manifest["head"], "fresh_credit": 0, "files_sha256": {name: sha(HERE / name) for name in ("consolidate.py", "remaining64.json", "three-mapping-proposals.json", "catalogue.json", "observed-c2-semantic-calls.json", "review.json")}}
write("pack-finalization.json", final)
print(json.dumps(final))

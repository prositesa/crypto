"""Cache-only static producer/oracle decisions. Never imports project modules."""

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
EXCLUDED = ROOT / ".cache/p4-impl/R11/excluded.json"
INPUTS = {
    "extension-v2/catalogue.json": "099a90c23899717e8782e1ff22b0e01b5d8c1bf2f011a2c6b3224aed7290e3dd",
    "extension-v3/catalogue.json": "aeefb8de5c460037a63f3c58c24d531b49e1aa5d2ece7caace46415fa001b21e",
    "extension-v4a/catalogue.json": "03115b0747ea3a6c0efb000af5a97d71d2f068516bf0b4e1d783eb6639a9483d",
    "extension-v4b/catalogue.json": "c72d8e908ebf6c2ba7198c3a66af3bb7b6cb4c2d975d8969540ac91278c4ace5",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, data):
    path = HERE / name
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return sha(path)


SEMANTIC = {
    "C8-REDUCTION-LOCK": {
        "exception_class": "TimeoutError",
        "message_exact_or_required_fragment": "",
        "trace_path": "src/trader/risk/engine.py",
        "trace_function": "RiskEngine.recheck",
        "expression": "async with self._repository.admission(original.book)",
        "named_call_path": "tests/unit/risk/test_engine_recheck.py",
        "named_call_function": "test_a_widening_that_now_tightens_is_rechecked_without_the_entry_lock",
        "named_call_expression": "await asyncio.wait_for(rig.engine.recheck(intent, prior), timeout=5)",
        "valid_original_contract": "Real now-tightening protection intent must finish without admission while the caller owns that lock (INV20). The mutant instead waits until the existing timeout cancels it.",
    },
    "C9A-G3-UNAVAILABLE": {
        "exception_class": "NativeStageAUnavailable",
        "message_exact_or_required_fragment": "the fixture producer is unavailable",
        "trace_path": "tests/unit/risk/test_collector.py",
        "trace_function": "FixedBookStageA.__call__",
        "expression": "raise NativeStageAUnavailable",
        "named_call_path": "tests/unit/risk/test_collector.py",
        "named_call_function": "test_collect_book_refuses_a_book_without_its_own_statistics",
        "named_call_expression": "asyncio.run(collector.collect_book(RiskBook.PAPER, snapshot.stamp))",
        "valid_original_contract": "The deliberately unavailable native producer is a supported negative fixture. collect_book must translate it to CollectorUnavailable; its native domain exception is a different call-phase refusal contract.",
    },
    "C9A-G3-MOMENT": {
        "exception_class": "CollectorUnavailable",
        "message_exact_or_required_fragment": "no owned exchange-corrected moment",
        "trace_path": "src/trader/risk/inputs.py",
        "trace_function": "RiskCollector._pin",
        "expression": "raise CollectorUnavailable",
        "named_call_path": "tests/unit/risk/test_portfolio.py",
        "named_call_function": "test_the_static_book_of_a_virtual_account_appears_with_its_coin_collateral",
        "named_call_expression": "metrics = _metrics(Portfolio(repository, collector), scope)",
        "valid_original_contract": "The complete native static book has StageA's owned moment and intentionally unread FixedClock(None). Mutating it to read the unrelated decision clock rejects a valid positive collection. Other retained primary has direct time/read-count assertions.",
    },
    "C9A-P-UNCONFIGURED": {
        "exception_class": "AttributeError",
        "message_exact_or_required_fragment": "'NoneType' object has no attribute 'stamp'",
        "trace_path": "src/trader/risk/portfolio.py",
        "trace_function": "Portfolio.metrics",
        "expression": "snapshot.stamp",
        "named_call_path": "tests/unit/risk/test_portfolio.py",
        "named_call_function": "test_a_portfolio_reads_one_repository_through_its_own_exact_collector",
        "named_call_expression": "_metrics(portfolio, RiskScope.aggregate(), RiskBook.SIMULATION)",
        "valid_original_contract": "The absent SIMULATION book is a deliberate supported API negative. Portfolio must raise CollectorUnavailable(not configured), not dereference None.",
    },
    "C9A-P-TYPES": {
        "exception_class": "AttributeError",
        "message_exact_or_required_fragment": "'tuple' object has no attribute 'venues'",
        "trace_path": "src/trader_domain/risk_book.py",
        "trace_function": "_scope_accounts",
        "expression": "for venue in scope.venues",
        "named_call_path": "tests/unit/risk/test_portfolio.py",
        "named_call_function": "test_a_portfolio_reads_one_repository_through_its_own_exact_collector",
        "named_call_expression": "_metrics(portfolio, cast(\"Any\", (\"VENUE\", BINANCE)))",
        "valid_original_contract": "The deliberately invalid tuple scope must receive TypeError before reading. After removal of the exact-type fence, the real metric kernel sees tuple.venues. Original negative fixture/assertion remains unchanged.",
    },
    "P415-POLICY": {
        "exception_class": "ValueError",
        "message_exact_or_required_fragment": "not enough values to unpack (expected 1, got 0)",
        "trace_path": "src/trader/risk/resume.py",
        "trace_function": "ResumeDriver._judge",
        "expression": "policy=None (mutated from policy=self._policy)",
        "named_call_path": "tests/unit/risk/test_resume_app.py",
        "named_call_function": "test_the_injected_policy_sets_the_cool_offs",
        "named_call_expression": "(resumed,) = _run(rig).resumed",
        "valid_original_contract": "Injected transient_cool_s60 must release at60s, whereas default900 leaves an empty tuple. The retained original positive-oracle unpack raises. The market-loss parameter separately has an assertion witness; do not drop the transient parameter to avoid its exception.",
    },
    "P415-GUARD-FACTS": {
        "exception_class": "ResumeRefusedError",
        "message_exact_or_required_fragment": "a human-only trip requires the safe-box record",
        "trace_path": "src/trader_domain/risk_state.py",
        "trace_function": "_human_evidence",
        "expression": "if facts.guard is None",
        "named_call_path": "tests/unit/risk/test_resume_app.py",
        "named_call_function": "test_a_human_only_trip_refuses_system_and_human_and_clears_only_with_the_safe_box_record",
        "named_call_expression": "resumed = _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX, act)",
        "valid_original_contract": "Real matching safe-box evidence must release the native human-only stop and consume/audit its record. Dropping that evidence causes a native refusal returned by _judge and raised by ResumeDriver.resume on the valid positive call.",
    },
    "P415-ATTEMPTS": {
        "exception_class": "ValueError",
        "message_exact_or_required_fragment": "not enough values to unpack (expected 1, got 0)",
        "trace_path": "src/trader/risk/resume.py",
        "trace_function": "ResumeDriver._attempt",
        "expression": "for _ in range(1) (mutated from range(_ATTEMPTS))",
        "named_call_path": "tests/unit/risk/test_resume_app.py",
        "named_call_function": "test_a_lost_publication_race_is_judged_again_on_the_latest_state",
        "named_call_expression": "(resumed,) = _run(rig).resumed",
        "valid_original_contract": "One or three genuine competing publications remain inside native bound4. A fresh read must eventually release; one attempt yields a held result and the original positive tuple unpack raises before its later revision/count oracle.",
    },
}


def definitions(text):
    result = {}

    def walk(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                result.setdefault(name, []).append(child)
                walk(child, name + ".")

    walk(ast.parse(text))
    return result


manifest = read(ARCHIVE / "manifest.json")
assert manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
assert sha(ARCHIVE / "manifest.json") == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
assert sha(ORIGINAL) == "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a"
assert sha(EXCLUDED) == "cbdc5e557d4f8044255d3fcae1b5b3bb234aea6e77651d7b90a0d118e18d10bf"
for relative, expected in INPUTS.items():
    assert sha(PACK / relative) == expected, relative
v2 = read(PACK / "extension-v2/catalogue.json")
v3 = read(PACK / "extension-v3/catalogue.json")
base = {row["id"]: row for row in v2["mutations"]}
base.update({row["id"]: row for row in v3["mutations"]})
pending = sorted(
    [row for row in base.values() if row.get("primary_causal_review", {}).get("status") == "PENDING_NOT_REVIEWED"],
    key=lambda row: row["origin"]["row_index"],
)
assert len(base) == 509 and len(pending) == 401
selected = pending[200:300]
indexes = [row["origin"]["row_index"] for row in selected]
assert indexes == list(range(267, 367))
notes = read(HERE / "manual-notes.json")
assert set(notes) == {row["origin"]["id"] for row in selected}
assert set(SEMANTIC) <= set(notes)

texts, maps, pins, functions, literals = {}, {}, {}, {}, {}


def source(path):
    if path not in texts:
        pins[path] = sha(SOURCE / path)
        assert pins[path] == manifest["files"][path], path
        texts[path] = (SOURCE / path).read_text(encoding="utf-8")
        maps[path] = definitions(texts[path])
        literals[path] = [
            {"line": n.lineno, "source": ast.get_source_segment(texts[path], n)}
            for n in ast.parse(texts[path]).body
            if isinstance(n, (ast.Assign, ast.AnnAssign))
        ]
    return texts[path]


def record(path, name):
    source(path)
    nodes = maps[path].get(name, [])
    if len(nodes) != 1:
        return None
    node = nodes[0]
    key = path + "::" + name
    if key not in functions:
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        functions[key] = {
            "path": path,
            "qualified_name": name,
            "file_sha256": pins[path],
            "line": node.lineno,
            "end_line": node.end_lineno,
            "ast_sha256": digest(ast.dump(node)),
            "decorated_source": "".join(texts[path].splitlines(keepends=True)[first - 1:node.end_lineno]),
            "assertions": [{"line": n.lineno, "source": ast.get_source_segment(texts[path], n)} for n in ast.walk(node) if isinstance(n, ast.Assert)],
            "raises_calls": [{"line": n.lineno, "source": ast.get_source_segment(texts[path], n)} for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"raises", "fail"}],
        }
    return functions[key]


rows, decisions = [], []
for old in selected:
    row = copy.deepcopy(old)
    ident = row["origin"]["id"]
    text = source(row["path"])
    assert pins[row["path"]] == row["base_sha256"]
    scope = row["application"]["scope"]
    start, end = 0, len(text)
    if scope:
        assert record(row["path"], scope) is not None
        node = maps[row["path"]][scope][0]
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        lines = text.splitlines(keepends=True)
        start, end = sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))
    count = text[start:end].count(row["application"]["old"])
    reasons = []
    if count != 1:
        reasons.append("EXACT_SOURCE_ANCHOR_MISSING_OR_NONUNIQUE")
    if not row["primary_nodes"]:
        reasons.append("NO_NAMED_PRIMARY_ORACLE")
    if ident in SEMANTIC:
        reasons.append("SEMANTIC_EXCEPTION_REVIEW_EXISTING_DRIVER_UNCHANGED")
    references = []
    for selector in row["primary_nodes"]:
        path, name = selector.split("::", 1)
        name = name.split("[", 1)[0]
        body = record(path, name)
        if body is None:
            reasons.append("MISSING_OR_AMBIGUOUS_NAMED_SELECTOR")
            references.append({"selector": selector, "resolved": False})
            continue
        closure, frontier = {name}, [(name, 0)]
        while frontier:
            item_name, depth = frontier.pop()
            if depth >= 4:
                continue
            for call in ast.walk(maps[path][item_name][0]):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                    helper = call.func.id
                    choices = maps[path].get(helper, [])
                    if len(choices) == 1 and isinstance(choices[0], (ast.FunctionDef, ast.AsyncFunctionDef)) and helper not in closure:
                        closure.add(helper)
                        record(path, helper)
                        frontier.append((helper, depth + 1))
        if not any(functions[path + "::" + item][field] for item in closure for field in ("assertions", "raises_calls")):
            reasons.append("NO_ACTUAL_ASSERT_OR_RAISES_IN_NAMED_HELPER_CLOSURE")
        references.append({
            "selector": selector,
            "resolved": True,
            "file_sha256": pins[path],
            "line": body["line"],
            "function_ast_sha256": body["ast_sha256"],
            "actual_assertions": body["assertions"],
            "raises_calls": body["raises_calls"],
            "local_helper_closure": sorted(closure),
            "parameter_contract": "Original exact selector retained; named dictionaries/literal decorators and real fixture construction inspected. Metadata does not claim dynamic collection; future baseline must collect every original designated selector.",
        })
    candidate_hash = None
    if count == 1:
        candidate = text[:start] + text[start:end].replace(row["application"]["old"], row["application"]["new"], 1) + text[end:]
        candidate_hash = digest(candidate)
        assert candidate_hash == old["candidate_mutant_sha256"]
    signature = None
    if ident in SEMANTIC:
        signature = copy.deepcopy(SEMANTIC[ident])
        trace = record(signature["trace_path"], signature["trace_function"])
        call = record(signature["named_call_path"], signature["named_call_function"])
        assert trace is not None and call is not None
        signature.update({
            "status": "STATIC_EXPECTED_CALL_SIGNATURE_NOT_EXECUTED_NOT_NATIVE_FAILURE_PROOF",
            "message_match_kind": "exact",
            "trace_file_sha256": trace["file_sha256"],
            "trace_function_line": trace["line"],
            "trace_ast_sha256": trace["ast_sha256"],
            "named_call_file_sha256": call["file_sha256"],
            "named_call_line": call["line"],
            "policy": "SEMANTIC_EXCEPTION_REVIEW is not an automatic infrastructure/product blocker. Existing assertion-only driver remains unchanged. A future row-specific registry requires independent expected-cause review, fresh same-source GREEN baseline, actual named call, zero collection/setup/import errors, exact native origins/pins and restoration. Never blanket exception credit.",
        })
    reasons = list(dict.fromkeys(reasons))
    status = "BLOCKED" if reasons else "READY"
    row.update({
        "status": status,
        "disposition": ("BLOCKED: " + "; ".join(reasons) if reasons else "STATIC_ELIGIBILITY_ONLY_NATIVE_BASELINE_AND_CAUSAL_PROOF_PENDING") + ". " + notes[ident],
        "static_anchor_matches": count,
        "fresh_execution_credit": 0,
        "primary_causal_review": {
            "status": "REVIEWED_HELD_NO_RUNTIME_CREDIT" if reasons else "REVIEWED_METADATA_ELIGIBLE_NATIVE_PROOF_PENDING",
            "expected_behavior": notes[ident],
            "references": references,
            "blocking_reasons": reasons,
            "semantic_exception_signature": signature,
            "source_head": manifest["head"],
            "actual_runtime_status": "NOT_EXECUTED",
            "assertion_policy": "Current strict driver unchanged; actual designated call AssertionError/DID NOT RAISE after GREEN exact baseline/origins/restoration and independent cause review. Semantic exceptions require separate per-row policy review, never a fabricated assertion.",
            "no_new_or_rewritten_assertion_or_selector": True,
            "no_producer_transplant_or_semantic_reanchor": True,
        },
    })
    for key in ("application", "tests", "primary_nodes", "origin", "base_sha256", "candidate_mutant_sha256"):
        assert row[key] == old[key], (ident, key)
    rows.append(row)
    decisions.append({"id": row["id"], "original_id": ident, "original_row_index": row["origin"]["row_index"], "status": status, "path": row["path"], "scope": scope, "anchor_count": count, "candidate_mutant_sha256": candidate_hash, "primary_nodes": row["primary_nodes"], "expected_behavior": notes[ident], "blocking_reasons": reasons, "semantic_exception_signature": signature})

# Additional real fixture/native contracts read for the named producer call paths.
HELPERS = {
    "tests/unit/risk/test_engine_evaluate.py": ["_rig", "_simulation_world", "_world", "Source", "Rig"],
    "tests/unit/risk/engine_support.py": ["management_case"],
    "tests/unit/risk/test_collector.py": ["_collector", "_held_case", "_repository", "_book_stage_a", "_book_graph", "_expiring", "FixedBookStageA", "_LookalikeStageA"],
    "tests/unit/risk/test_portfolio.py": ["_metrics", "_oracle", "_two_venues"],
    "tests/unit/risk/test_resume_app.py": ["_rig", "_stopped", "_observe", "_commit_observation", "_competitor", "Conditions", "Delay", "_safe_box", "_assert_audited"],
    "tests/unit/risk/fakes.py": ["StaticGuard"],
    "src/trader/risk/engine.py": ["_Under", "_increase_view", "RiskEngine._reduction", "RiskEngine._recheck_exhausted"],
    "src/trader/risk/inputs.py": ["RiskCollector._pin"],
    "src/trader/risk/resume.py": ["ResumeDriver._guard_facts", "ResumeDriver._scope_conditions"],
    "src/trader_domain/risk_book.py": ["equity_for_sizing", "_scope_accounts"],
    "src/trader_domain/risk_state.py": ["resume", "_check_resume", "_resume_wait", "_human_evidence"],
}
for path, names in HELPERS.items():
    for name in names:
        assert record(path, name) is not None, (path, name)

combined = dict(base)
for relative in ("extension-v4a/catalogue.json", "extension-v4b/catalogue.json"):
    combined.update({row["id"]: row for row in read(PACK / relative)["mutations"]})
assert sum(row.get("primary_causal_review", {}).get("status") == "PENDING_NOT_REVIEWED" for row in combined.values()) == 201
before = copy.deepcopy(combined)
combined.update({row["id"]: row for row in rows})
selected_ids = {row["id"] for row in rows}
assert len(combined) == 509
assert all(combined[key] == value for key, value in before.items() if key not in selected_ids)
assert sum(row.get("primary_causal_review", {}).get("status") == "PENDING_NOT_REVIEWED" for row in combined.values()) == 101
counts = dict(Counter(row["status"] for row in rows))
assert len(rows) == 100 and counts == {"READY": 89, "BLOCKED": 11}
assert len([row for row in decisions if row["semantic_exception_signature"]]) == 8
assert len([row for row in decisions if not row["primary_nodes"]]) == 3

catalogue_sha = write("catalogue.json", {
    "schema": "h4-pack-v1",
    "pack_id": "r11-reviewed-extension-v5a-original267-366",
    "source_head": manifest["head"],
    "source_manifest_sha256": sha(ARCHIVE / "manifest.json"),
    "source_archive_sha256": manifest["archive_sha256"],
    "source_file_count": 1257,
    "status": "FROZEN_STATIC100_DELTA_ONLY_NO_EXECUTION_OR_ACCEPTANCE",
    "delta_only_not_full509_catalogue": True,
    "prior_overlay_pins": INPUTS,
    "mutations": rows,
    "fresh_kill_credit": 0,
    "acceptance_complete": False,
})
selection_sha = write("selection.json", {
    "frozen_v3_pending_count": 401,
    "selected_pending_positions": [200, 300],
    "exact_original_row_indexes": indexes,
    "rows": [{"id": row["id"], "origin": row["origin"]} for row in rows],
    "prior_v4a_indexes": [67, 166],
    "prior_v4b_indexes": [167, 266],
    "disjoint_peer_v5b_indexes": [367, 467],
    "no_previous267_original_reviews_or41_metadata_repeated_or_rewritten": True,
})
functions_sha = write("reviewed-functions.json", functions)
literals_sha = write("module-literals.json", literals)
blockers_sha = write("mapping-and-policy-blockers.json", [row for row in decisions if row["status"] == "BLOCKED"])
handoff = ROOT / "docs/HANDOFF.md"
review_sha = write("review.json", {
    "schema": "h4-r11-bounded-static-review-v5a",
    "status": "FROZEN100_ACTUAL_CURRENT_CEF_PRODUCER_FIXTURE_ORACLE_DECISIONS_NO_NATIVE_CREDIT",
    "catalogue_sha256": catalogue_sha,
    "source_head": manifest["head"],
    "source_manifest_sha256": sha(ARCHIVE / "manifest.json"),
    "source_archive_sha256": manifest["archive_sha256"],
    "source_file_count": 1257,
    "original_task_rows": 468,
    "historical_exclusion_metadata_rows": 41,
    "full_inventory": 509,
    "selected_original_indexes_inclusive": [267, 366],
    "new_reviewed_originals": 100,
    "delta_statuses": counts,
    "hold_categories": {"SEMANTIC_EXCEPTION_REVIEW": 8, "NO_NAMED_PRIMARY_ORACLE": 3, "SOURCE_ANCHOR_DEBT": 0, "MISSING_EXISTING_NAMED_SELECTOR": 0, "COMPOSITE_PAYLOAD_AUTHORITY": 0},
    "all100_current_exact_scoped_anchors_and_mutant_hashes_match_inherited_authority": True,
    "decisions": decisions,
    "source_and_test_pins": pins,
    "function_evidence_sha256": functions_sha,
    "module_parameter_and_literal_evidence_sha256": literals_sha,
    "selection_sha256": selection_sha,
    "blockers_sha256": blockers_sha,
    "previously_frozen_authorities_reused": INPUTS,
    "original_table_sha256": sha(ORIGINAL),
    "historical_exclusions_sha256": sha(EXCLUDED),
    "standalone_combined_totals_before_disjoint_peer_v5b": {
        "original_reviewed": 367,
        "genuinely_pending_originals": 101,
        "static_READY_rows_across_v2_v3_v4a_v4b_v5a": 311,
        "reviewed_static_BLOCKED_rows": 56,
        "historical_exclusions_metadata_only": 41,
        "two_original_C3_native_promotions_are_separate_root_acceptance_authority_not_rewritten_in_old_overlays": True,
        "prior_static_READY_is_not_a_claim_of_current_unexecuted_or_runtime_credit": True,
    },
    "policy": "P4 plan failing-test requirement is broader than the current cached strict driver. Valid-call domain/oracle exceptions are SEMANTIC_EXCEPTION_REVIEW pending row-specific policy; they are not permanent product blockers or automatic infrastructure. Current driver/assertions/fixtures unchanged. No broad exception waiver, invented selector, transplanted producer or donated historical kill.",
    "handoff_ownership_read": {"path": str(handoff), "sha256_at_read": sha(handoff), "matching_parent_routing_correction": "v4b already frozen by mv14c; kr4 retains original267-366 v5a and mv14c retains367-467 v5b", "source_review_is_immutable_CEF_read_only": True},
    "latest_root_closed302_reused_never_reaudited_or_reexecuted": True,
    "all_other409_inventory_rows_preserved_by_delta_overlay": True,
    "activity": {"project_imports": 0, "pytest_imports": 0, "tests": 0, "mutants": 0, "Docker": 0, "Git": 0, "source_or_shared_docs_edits": 0, "fresh_credit": 0},
    "next": "Root independently reviews/composes disjoint finalv5a/v5b decisions, resolves explicit mapping/semantic policy debts and releases only unexecuted eligible rows on a frozen native source. Static eligibility is not H4 or Phase4 closure.",
})
for relative, expected in INPUTS.items():
    assert sha(PACK / relative) == expected
for path, expected in pins.items():
    assert sha(SOURCE / path) == expected
final = {
    "status": "FROZEN_ASSIGNED100_DELTA_ONLY_NATIVE_PENDING",
    "catalogue_sha256": catalogue_sha,
    "review_sha256": review_sha,
    "source_head": manifest["head"],
    "original_indexes_inclusive": [267, 366],
    "new_original_decisions": 100,
    "READY_eligibility_only": 89,
    "BLOCKED": 11,
    "semantic_exception_review": 8,
    "missing_named_primary_mapping": 3,
    "all_source_and_prior_pins_unchanged": True,
    "tests_imports_mutants_Docker_Git": 0,
    "fresh_kill_credit": 0,
    "acceptance_complete": False,
    "files_sha256": {name: sha(HERE / name) for name in ("build_overlay.py", "manual-notes.json", "catalogue.json", "selection.json", "reviewed-functions.json", "module-literals.json", "mapping-and-policy-blockers.json", "review.json")},
}
write("pack-finalization.json", final)
print(json.dumps(final))

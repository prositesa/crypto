"""Metadata/source-only observation proposal. No project/harness imports or execution."""
import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
HERE = H4 / "packs/r11-semantic-observation-v1"
INPUT = H4 / "packs/r11-reviewed/holds-resolution-v1"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"

BASELINES = {
    23: "Initialize the genuine owned world; a1ms UTC step back within owned-clock tolerance returns account None and leaves its captured root identical.",
    26: "Accept the valid isolated ETHUSDT SHORT entry2500/stop2600 and preserve its projected short row; separately refuse profit-side stop declarations in the existing pytest.raises controls.",
    41: "The valid static row remains in AccountState, derived PaperAccount/guard facts and open_count1; the original exact exposure arithmetic assertions and owner row assertion succeed.",
    54: "Offering valid-shaped SIMULATION origin to PAPER returns unavailable (None,None); the optional-source boundary does not crash.",
    60: "LIVE with a valid ceiling source and no facts source returns a labelled unknown selection without dereferencing None or crashing.",
    70: "The deliberately dict-shaped leverage response, wrong key and stale/future variants return unknown None at the existing typed optional-source API boundary.",
    75: "The native resealed LAB_ASSUMED_ARMED PAPER/LIVE approval is refused, while the unchanged structural primary finds its unconditional verifier book requirement.",
    79: "Ordinary non-fast resealed lab approval is refused on PAPER/LIVE, and the original structural AST oracle still finds an unconditional verifier requirement.",
    80: "The native lab restriction is active rather than dead code; behavioral resealing refusal and the original unconditional structural AST lookup both succeed.",
    100: "The original intentionally dict-shaped OpeningCashRequirement arguments raise the documented TypeError before any unchecked release-hash attribute access.",
    104: "Later20s book terms accept the valid15s price and preserve the rederived amount; the same original test's tighter4s terms refuse it as stale.",
    114: "Entry collection on moved-book/unusable-clock fixtures raises the expected CollectorUnavailable boundary exception; None time never reaches a lower-level unwrapped ValueError.",
    119: "A valid CLOSE reduction with an unusable owned clock still receives its unread moment0 inputs and an APPROVE answer through the lock-free reduction path.",
    129: "The genuine LIVE collector reads no PAPER fee model and keeps its observation-age policy; the no-model/source assertions succeed.",
    130: "UNAVAILABLE/CLOSED PAPER configurations with retained prior activation bind no fee model; original policy/result assertions remain valid.",
    133: "A well-shaped configuration offered from the other virtual book binds no local fee model to PAPER, without crashing policy construction.",
    164: "Changing a non-limit HUMAN/SYSTEM setting preserves REGISTRY_DEFAULT limit status and valid same-rows runtime composition.",
    172: "A native runtime built from the actual0.004 limit row composes with those same settings and carries exactly that configured limit, rather than inventing0.005.",
    206: "The own-clock case tolerates the explicit NativeStageAUnavailable fixture, returns stage_a=None and pins its moment once after reads; original packet/log assertions succeed.",
    230: "Native runtime and collector built from the same changed HUMAN limit rows agree on USER_SET status and compose successfully.",
    237: "Omitting an injected instrument reader builds the real OwnedInstruments source from the same repository; original port/default-preview assertions succeed.",
    239: "The release hash includes both declared risk source trees; pristine _copy_sources creates both temporary trees, so the subsequent notes.txt write and independent hash assertions run. Mutation-induced fixture-file failure is a separate observation kind.",
    247: "While an entry owns admission and waits on StalledDepth, valid CLOSE completes within the existing10s asyncio.wait_for window before release; original APPROVE/stall assertions succeed.",
    255: "The original failing second tap callback OSError('disk full') is wrapped as AuditWriteError, aborts publication, preserves the root and leaves no decision receipt.",
    313: "A widening that now tightens rechecks while admission is already held, completes within the original5s wait_for, collects once and publishes its successor.",
    324: "The intentionally unavailable book-statistics fixture is translated from NativeStageAUnavailable to the documented CollectorUnavailable boundary exception.",
    329: "collect_book uses StageA's owned later moment without reading the decision clock; the valid static-book Portfolio with FixedClock(None) still computes its exact metrics.",
    336: "SIMULATION absent from a genuine PAPER repository is refused as CollectorUnavailable(not configured), without dereferencing the missing snapshot.",
    337: "The existing intentionally tuple-shaped scope is refused as TypeError before portfolio reads, preserving the native exact-type API boundary.",
    340: "One genuine repository serves PAPER and SIMULATION; requested SIMULATION metrics contain its XRP position alone and collect SIMULATION, while later PAPER metrics retain its reservation/entry.",
    344: "Injected transient60s and market-loss7200s policies govern their actual resume boundaries; the expected positive resumed tuple is populated at that boundary.",
    358: "A genuine matching unconsumed HUMAN_SAFEBOX record clears the human-only trip and is consumed/audited; SYSTEM/HUMAN without that record remain refused.",
    364: "With the existing races1/3 callbacks publishing real competing state, the driver rereads/retries, resumes successfully and names before.revision==races.",
    369: "An explicit failing audit tap yields a held/journaled unaudited resume result, with no uncaught AuditTapRefused and no trip release.",
    373: "Even when RefusingJournal records then raises its intentional RuntimeError, the run still returns the held trip and counts it rather than releasing or escaping.",
    379: "Both unchanged original tests keep their outcomes: failed audit holds the trip; successful automatic resume taps its real audit record before constructing the expected notice.record_hash.",
    389: "Valid engagement/engage-and-release events have exactly one audited event per newly joined trip and publish StateEventsCommitted.",
    390: "One safe-box act clears the same AGGREGATE STOP id standing in two venue slots with its two per-slot audited release events.",
    395: "After a valid state commit, replaying the same prepared state unit returns Stale(current), without revalidating old release events against the already released state.",
    415: "Default PAPER/SIMULATION engine composition installs each book's own virtual leverage source; direct key checks and the original production-default E2E approvals/reservations succeed.",
    422: "A genuine runtime deliberately offering no registered guard still builds a closed engine with an empty virtual-bound map rather than invoking PaperLeverageBound on None.",
    424: "The original deliberately beyond-int64 clock value is refused through GuardUnavailable/PaperLeverageUnavailable; the collector sees an unknown bound rather than an unwrapped Pydantic ValidationError.",
    444: "For each real virtual-book parameter, production-default E2E composition contains its native virtual bound and approves/reserves its entry; direct dictionary indexing succeeds.",
}

SPECIAL_KINDS = {
    41: "MIXED_VALUE_EXPRESSION_INDEX_ERROR_AND_DIRECT_BEHAVIOR_ASSERTION",
    75: "MIXED_STRUCTURAL_LIST_LOOKUP_EXCEPTION_AND_BEHAVIORAL_RESEALING_ASSERTIONS",
    79: "MIXED_STRUCTURAL_LIST_LOOKUP_EXCEPTION_AND_BEHAVIORAL_RESEALING_ASSERTIONS",
    80: "MIXED_STRUCTURAL_LIST_LOOKUP_EXCEPTION_AND_BEHAVIORAL_RESEALING_ASSERTIONS",
    239: "MIXED_INDEPENDENT_RELEASE_HASH_ASSERTION_AND_MUTATION_DEPENDENT_FIXTURE_FILE_ERROR",
    247: "EXISTING_TEST_INTERNAL_10S_WAIT_FOR_TIMEOUT_NOT_DRIVER_300S_TIMEOUT",
    313: "EXISTING_TEST_INTERNAL_5S_WAIT_FOR_TIMEOUT_NOT_DRIVER_300S_TIMEOUT",
    344: "MIXED_EXISTING_RESUME_VALUE_UNPACK_AND_BOUNDARY_ASSERTIONS",
    364: "EXISTING_VALID_RESUME_VALUE_UNPACK_ORACLE",
    379: "MIXED_HELD_RESULT_ASSERTION_AND_AUDIT_RECORD_VALUE_INDEX_ERROR",
    415: "MIXED_BOUND_SOURCE_ASSERTION_AND_PARAMETER_DEPENDENT_E2E_KEY_ERROR",
    444: "PARAMETER_DEPENDENT_E2E_BOUND_SOURCE_KEY_ERROR",
}

CUSTOM = {
    "CollectorUnavailable": ("trader.risk.inputs.CollectorUnavailable", "src/trader/risk/inputs.py"),
    "NativeStageAUnavailable": ("trader.risk.inputs.NativeStageAUnavailable", "src/trader/risk/inputs.py"),
    "AuditTapRefused": ("trader.risk.memory_store.AuditTapRefused", "src/trader/risk/memory_store.py"),
    "AuditWriteError": ("trader_domain.risk_ports.AuditWriteError", "src/trader_domain/risk_ports.py"),
    "ResumeRefusedError": ("trader_domain.risk_state.ResumeRefusedError", "src/trader_domain/risk_state.py"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(name, value):
    path = HERE / name
    with path.open("xb") as file:
        file.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode())
    return sha(path.read_bytes())


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = (prefix + "." if prefix else "") + child.name
            yield name, child
        yield from scopes(child, name)


def span(text, node):
    lines = text.splitlines(keepends=True)
    first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]]) - 1
    return sum(map(len, lines[:first])), sum(map(len, lines[:node.end_lineno]))


def main():
    paths = [INPUT / name for name in ("remaining64.json", "catalogue.json", "three-mapping-proposals.json", "review.json")]
    paths.extend([ROOT / ".cache/p4-impl/R11/mutations.json", ARCHIVE / "manifest.json", H4 / "harness-v3-proposal/reuse-r0-r11/baseline-reuse-index.json"])
    input_pins = {str(path): sha(path.read_bytes()) for path in paths}
    held, mapped, mapping = [load(path) for path in paths[:3]]
    legacy, manifest = load(paths[4]), load(paths[5])
    reusable = load(paths[6])
    assert held["original64_count"] == 64 and len(legacy) == 468 and len(manifest["files"]) == 1257
    selected = [copy.deepcopy(row) for row in held["rows"] if row["categories"] == ["SEMANTIC_EXCEPTION_REVIEW"]]
    assert len(selected) == 42
    r340 = next(row for row in mapped["mutations"] if row["origin"]["row_index"] == 340)
    old340 = next(row for row in held["rows"] if row["origin"]["row_index"] == 340)
    selected.append({**copy.deepcopy(old340), "original_tests": r340["tests"], "original_primary_nodes": r340["primary_nodes"], "semantic_failure_signature": r340["primary_causal_review"]["semantic_exception_signature"], "current_resolution": "MAPPING_RESOLVED_SEMANTIC_EXCEPTION_REVIEW", "mapped_row_authority": r340["primary_mapping_authority"]})
    selected.sort(key=lambda row: row["origin"]["row_index"])
    assert {row["origin"]["row_index"] for row in selected} == set(BASELINES) and len(selected) == 43
    assert not {row["origin"]["row_index"] for row in selected} & {76, 338, 339}
    assert not {row["id"] for row in selected} & {"H4-R11-C2-M11", "H4-R11-C2-M13", "H4-R11-C2-M18"}
    source_pins, oracle_refs, rows = {}, {}, []
    loaded = {}

    def source(path):
        if path not in loaded:
            raw = (SOURCE / path).read_bytes()
            assert sha(raw) == manifest["files"][path]
            source_pins[path] = sha(raw)
            text = raw.decode()
            loaded[path] = (raw, text, list(scopes(ast.parse(raw))))
        return loaded[path]

    def primary(selector):
        if selector in oracle_refs:
            return oracle_refs[selector]
        path, qualified = selector.split("::", 1)
        qualified = qualified.split("[", 1)[0]
        raw, text, nodes = source(path)
        found = [node for name, node in nodes if name == qualified]
        assert len(found) == 1
        node = found[0]
        first, end = span(text, node)
        oracle_refs[selector] = {"selector": selector, "path": path, "file_sha256": sha(raw), "definition_ast_sha256": sha(ast.dump(node, include_attributes=False).encode()), "definition_source_sha256": sha(text[first:end].encode()), "first_line": node.lineno, "last_line": node.end_lineno, "source": text[first:end], "calls": [{"line": n.lineno, "expression": ast.get_source_segment(text, n)} for n in ast.walk(node) if isinstance(n, ast.Call)], "baseline_native_collectability": "UNOBSERVED_EXPECTED_ONLY; exact function source retained, parameter expansion requires native baseline"}
        return oracle_refs[selector]

    for retained in selected:
        index = retained["origin"]["row_index"]
        original = legacy[index]
        assert original["id"] == retained["origin"]["id"] and retained["origin"]["sha256"] == input_pins[str(paths[4])]
        path, app = retained["producer_path"], retained["application"]
        assert path == original["path"] and app["old"] == original["old"] and app["new"] == original["new"]
        assert retained["original_tests"] == original["tests"]
        raw, text, nodes = source(path)
        assert sha(raw) == retained["base_sha256"]
        first, end = 0, len(text)
        if app["scope"] is not None:
            found = [node for name, node in nodes if name == app["scope"]]
            assert len(found) == 1
            first, end = span(text, found[0])
        piece = text[first:end]
        assert piece.count(app["old"]) == app["expected_matches"] == 1
        changed = (text[:first] + piece.replace(app["old"], app["new"], 1) + text[end:]).encode()
        ast.parse(changed)
        assert sha(changed) == retained["candidate_mutant_sha256"]
        primary_nodes = retained["original_primary_nodes"]
        assert primary_nodes
        refs = [primary(selector) for selector in primary_nodes]
        signature = retained["semantic_failure_signature"]
        short = signature["exception_class"].rsplit(".", 1)[-1]
        if short in CUSTOM:
            qualified, classpath = CUSTOM[short]
            _, _, classnodes = source(classpath)
            assert any(name == short and isinstance(node, ast.ClassDef) for name, node in classnodes)
            class_origin = {"kind": "STATIC_NATIVE_CLASS_DEFINITION_NO_RUNTIME_IDENTITY_PROOF", "path": classpath, "sha256": source_pins[classpath]}
        elif short == "ValidationError":
            qualified, class_origin = "pydantic_core.ValidationError", {"kind": "SAVED_REEXPORT_CLASS_FORECAST_ONLY; actual native defining module/qualname must be observed"}
        else:
            assert short in {"ValueError", "IndexError", "AttributeError", "TypeError", "FileNotFoundError", "TimeoutError", "OSError", "RuntimeError", "KeyError"}
            qualified, class_origin = "builtins." + short, {"kind": "BUILTIN_CLASS_FORECAST_NOT_RUNTIME_OBSERVED"}
        group = {"tests": sorted(retained["original_tests"]), "path": path, "kind": "python_module"}
        key = sha((json.dumps(group, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii"))[:24]
        available = reusable["groups"].get(key)
        rows.append({"id": retained["id"], "status": "READY_FOR_NATIVE_OBSERVATION", "strict_kill_qualified": False, "native_current_observed": False, "fresh_credit": 0, "origin": retained["origin"], "path": path, "base_sha256": sha(raw), "application": app, "candidate_mutant_sha256": sha(changed), "tests": retained["original_tests"], "primary_nodes": primary_nodes, "target_kind": "python_module", "original_payload_and_selectors_preserved": True, "current_anchor_matches": 1, "syntax": "AST_PARSE_PASS_NO_EXECUTION", "pristine_baseline_expectation": {"status": "EXPECTED_GREEN_UNOBSERVED_UNTIL_NATIVE_PROOF_OR_APPROVED_EXACT_REUSE", "fixture_and_contract": BASELINES[index], "all_original_selectors_required": True, "named_primary_source_refs": refs, "reusable_group_key": key, "existing_pinned_green_group_available": available is not None, "existing_group_provenance_if_any": None if available is None else {"index_sha256": input_pins[str(paths[6])], "run_id": available["run_id"], "prior_pid": available["prior_pid"], "no_fresh_baseline_credit": True}}, "forecast": {"status": "STATIC_FORECAST_UNOBSERVED_NOT_AN_EXCEPTION_ACCEPTANCE_REGISTRY", "exception_class_saved": signature["exception_class"], "qualified_exception_forecast": qualified, "class_origin": class_origin, "message_forecast": signature["message"], "message_forecast_kind": signature["message_match_kind"], "exact_runtime_message_observed": False, "source_lineage": signature.get("producer_trace"), "trace_kind": "STATIC_CAUSAL_LINEAGE; not a promise that every frame appears in the raised exception traceback", "witness_kind": SPECIAL_KINDS.get(index, "PUBLIC_API_TYPED_REFUSAL_OR_VALID_POSITIVE_CALL_REGRESSION"), "historical_340_trace_is_not_current_native_proof": index == 340}, "raw_handling": "Keep existing strict classifier. Actual unwrapped semantic exceptions remain raw INFRA/actual_assertion=false and zero credit until root's independent per-row native call/cause review. Preserve any mixed assertion/exception outcomes and all original selectors. No blanket exception acceptance, no producer/test/driver/profile edit.", "inherited_source_oracle_decision": retained["original_disposition"], "retained_hold_evidence": retained.get("existing_hold_evidence"), "retained_exact_forecast_evidence": signature.get("retained_exact_signature_evidence"), "mapping_authority_if340": retained.get("mapped_row_authority")})
    assert all(sha(path.read_bytes()) == pin for path, pin in ((Path(name), value) for name, value in input_pins.items()))
    assert all(sha((SOURCE / path).read_bytes()) == pin for path, pin in source_pins.items())
    excluded = [{"id": row["id"], "origin_row_index": row["origin"]["row_index"], "categories": row["categories"], "reason": "Separate READY mapping338/339; excluded from semantic observation" if row["origin"]["row_index"] in {338, 339} else "Other anchor/composite/stale/empty/unisolated debt; no observation release here"} for row in held["rows"] if row["origin"]["row_index"] not in BASELINES]
    assert len(excluded) == 21
    proposal = {"schema": "h4-semantic-observation-proposal-v1", "status": "SOURCE_ONLY_43_READY_FOR_NATIVE_OBSERVATION_NOT_STRICT_KILL_QUALIFICATION", "source_head": manifest["head"], "source_manifest_sha256": input_pins[str(paths[5])], "source_archive_sha256": manifest["archive_sha256"], "source_files": 1257, "mutations": rows, "excluded_from_original64": excluded, "native_three_C2_excluded": ["H4-R11-C2-M11", "H4-R11-C2-M13", "H4-R11-C2-M18"], "not_harness_executable_schema": "Parent review/materialization required. Observation readiness is not ordinary h4-pack-v1 READY or automatic semantic acceptance.", "tests_or_mutants_executed": 0, "fresh_credit": 0, "phase_acceptance": False}
    proposal_sha = save("proposal.json", proposal)
    review = {"status": "FROZEN43_STATIC_OBSERVATION_PROPOSAL_NATIVE_PENDING_ZERO_CREDIT", "proposal_sha256": proposal_sha, "rows": 43, "partition": "42 pure original semantic holds + recovered340; H5A-M5 semantic/anchor overlap excluded. Original338/339 READY excluded, no402 source-ready rereview or native3C2 replay.", "source_payloads_unique_anchored_original_legacy468_fields": True, "original_selectors_preserved": True, "current_source_and_named_oracle_pins": source_pins, "input_sha256": input_pins, "named_primary_refs": len(oracle_refs), "available_pinned_green_group_rows": sum(row["pristine_baseline_expectation"]["existing_pinned_green_group_available"] for row in rows), "missing_baseline_is_not_green": True, "exception_policy_changed": False, "important_limits": ["All forecasts are unobserved; exact runtime identity, message, call phase and actual causal frame require future native evidence.", "Two timeout forecasts refer to existing5s/10s test-level wait_for, not driver300s timeouts; cancellation may change visible traceback frame chains.", "H5A structural lookup ValueErrors are not advertised as native financial API exceptions; preserve their mixed behavioral/structural witnesses.", "C6-M22 forecast FileNotFoundError is mutation-dependent fake-tree notes.txt call-body IO, distinct from the previously proved harness tmp_path setup failure; pristine baseline and actual call trace are mandatory.", "Malformed dict/tuple/optional-source cases are original negative API-boundary fixtures with expected typed refusal, not new private-constructor fake failures.", "Mixed selectors remain intact, even if they also produce genuine AssertionError outcomes; no selector trimming or inferred completed assertions.", "KeyError/ValidationError/FileNotFoundError messages may depend on actual parameters/temp paths and are explicitly not pinned runtime strings.", "No inferred H4/V/Phase4 acceptance or baseline/kill credit."], "activity": {"project_imports": 0, "harness_imports_or_execution": 0, "pytest": 0, "mutants": 0, "Docker": 0, "source_tests_driver_profile_docs_or_Git_edits": 0}}
    review_sha = save("review.json", review)
    print(json.dumps({"proposal": str(HERE / "proposal.json"), "proposal_sha256": proposal_sha, "review_sha256": review_sha, "rows": 43, "oracle_refs": len(oracle_refs), "available_prior_group_rows": review["available_pinned_green_group_rows"]}))


if __name__ == "__main__":
    main()

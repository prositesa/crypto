"""Normalize/cache R10 reviewed static eligibility; execute no project code or mutants."""

import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024"
HERE = BASE / "h4-execution/packs/r10-reviewed"
INPUT = BASE / "h4-execution/packs/root-legacy/R10-static-catalogue.json"
LEGACY = ROOT / ".cache/p4-impl/R10/resume-20261019/r10-mutation-catalogue-design-v8.json"
ARCHIVE = BASE / "linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ARCHIVE / "source"

# These notes follow source inspection of every named primary and its shared
# approved_case/_refused/_verified helpers, not an automatic description echo.
ORACLES = {
    "R10-M30-V": "Seven bad raw symbol states keep gate_open=True and empty NTCs; a verified positive is resealed, then direct verify_approval must be False.",
    "R10-M31-V": "The same independent verifier oracle explicitly includes UNKNOWN, so adding it to the admission set changes a real designated assertion.",
    "R10-M32-E": "Raw evaluate_gates and full approval assertions pin age -1/0/2999999999/3000000000/3000000001 for symbol/global separately; TTL is explicitly longer.",
    "R10-M32-V": "A resealed verified positive pins method freshness at boundary-1/equality/+1 independently of executable TTL.",
    "R10-M33-E": "Actual depth=None after a healthy positive must yield exact (MISSING_ORDER_BOOK, LIQUIDITY_UNKNOWN) from raw gate and public refusal, preventing downstream masking.",
    "R10-M33-V": "Resealed unjudged-book missing/old/future depth plus a distinct shorter raw-age policy isolate raw depth check from economic validation.",
    "R10-M34-V": "Verified positive resealed with global NO_TRADE/UNKNOWN and no NTC codes must fail direct verifier.",
    "R10-M35-E": "Real Phase3 projected symbol/global faults must preserve the exact four source NTCs in direct raw report and final refusal.",
    "R10-M35-GLOBAL-E": "In addition to four-fault projection, healthy symbol plus independently current global latency NTC pins the exact ABNORMAL_LATENCY raw refusal.",
    "R10-M36-E": "Captured Saturday no-trading schedule after a genuine positive must produce exact SESSION_CLOSED raw report before final refusal.",
    "R10-M37-E": "Generated valid inverse reductions across actions/books/origins/authority faults poison every entry prerequisite, then assert actual risk-reducing APPROVED identity and empty reasons.",
    "R10-M43-SCHEMA": "All declared schemas/dataclass names exclude benchmark vocabulary; validation explicitly rejects each extra_forbidden key after an actual approved positive.",
    "R10-M90-CODES": "Direct catalogue_order output is compared to enum declaration order, a literal two-code order, and empty identity; set iteration is not accepted as ordering.",
    "R10-M91-CLOCK": "Actual check_record with injected literal time must match independently pinned full v2 record bytes/body hash; current reviewed golden preserves v1 too.",
    "R10-M91-UUID": "Actual check_record must preserve the injected all-zero previous hash and full independently pinned record bytes; a random valid hash fails value assertions.",
    "R10-M92-RECORD": "The independently pinned full actual record body/bytes include inputs/derived/policy hashes, so removing fields changes a direct literal assertion.",
    "R10-M93-MONEY": "Direct plain/canonical_json assertions include negative zero, exponents and a long exact Decimal; full actual record plus v1/v2 typed readback assert independent bytes.",
    "R10-HELD-V": "A distinct held ETH instrument is stale while candidate BTC stays healthy; after valid baseline/resealing direct verifier must reject raw held-symbol quality.",
    "R10-HELD-E": "Real owned held position is proved in virtual guard; candidate remains FRESH; _refused asserts exact STALE_MARKET_DATA raw report before prior/sizing and final answer.",
    "R10-DELIVERY-CLOCK-E": "Injected delivery remaining time pins cutoff-1/equality/+1; patched hostile time_ns records calls and final assertion requires zero host-clock calls.",
    "R10-FUTURE-E": "The -1ns age branch in direct raw and public gate assertions proves the nonnegative lower bound separately from the upper TTL boundary.",
    "R10-FUTURE-V": "Only raw quality symbol/global timestamps are future-dated; unchanged valid economic depth, explicit seals and matching hashes precede direct verifier False.",
    "R10-QUALITY-EQUALITY-E": "Method age exactly3000000000 is explicitly allowed by raw gate and full approval, so strict-less replacement changes the equality assertion.",
    "R10-SESSION-EQUALITY-E": "Direct raw gate compares close cutoff-1/equality/+1 plus exact-ns offsets, with genuine open positive; equality must be SESSION_CLOSED.",
    "R10-SESSION-GAP-E": "Schema-valid continuous/gap/homogeneous-wrong-group schedules compare true positive to exact raw SESSION_CLOSED before final refusal.",
    "R10-SESSION-UNKNOWN-E": "Separate UNKNOWN current/future segments after an approved positive must make raw report closed, while continuous and irrelevant overlap remain positive.",
    "R10-SESSION-NS-E": "Historical integer-endpoint/integer-cutoff equivalence proof retained exactly, zero credit; exact-ns named boundary control retained as context only.",
    "R10-SESSION-EQUALITY-V": "A genuine tradfi positive is resealed and executable deadline adjusted; exact close equality must fail direct verification independently of other time checks.",
    "R10-SESSION-NS-V": "Historical integer-endpoint/integer-cutoff equivalence proof retained exactly, zero credit; verifier boundary controls are not claimed to kill an equivalent floor.",
    "R10-VIRTUAL-DAILY-V": "Owned virtual guard has recovered positive daily headroom; changing only daily_latch among explicit blockers must fail resealed direct verification.",
    "R10-VIRTUAL-TOTAL-V": "Verified same-book virtual positive with total_latch versus halt controls must fail direct verification despite otherwise positive facts.",
    "R10-INTEGRITY-V": "Enabled integrity matrix pins missing/flagged/current-unflagged facts with verified positive and resealed policy hashes, then directly asserts expected verification.",
    "R10-SOURCE-E": "A real atomically owned guard positive precedes negative-only book/source metadata mismatch; _refused compares direct raw CALC_FAILURE rather than downstream refusal alone.",
    "R10-CANARY-UNAVAILABLE-E": "Inactive unavailable positive and actual active canary positive precede forged UNAVAILABLE origin; exact GUARD_BLOCKED is asserted in direct raw helper.",
    "R10-CANARY-PAUSE-E": "Actual canary producers for two sources prove TRADE_AT_CAP and own PAUSE positives, then foreign PAUSE requires exact GUARD_BLOCKED raw report.",
    "R10-P5-GLOBAL-E": "Unscoped healthy candidate plus unrelated venue network outage remains approved for OFF/UNKNOWN, but ON must have exact WITHDRAWAL_PERMISSION_DETECTED raw report; own UNKNOWN remains a local veto.",
    "R10-P5-GLOBAL-V": "After verified positive, reseal unrelated BYBIT/OKX network-down venue with OFF/UNKNOWN/ON; only ON must make direct verifier False.",
    "R10-POLICY-GATES-HASH": "Each explicit gate setting changes policy hash, prevents prior identity reuse and causes old approval verification to fail.",
    "R10-POLICY-ORIGIN-HASH": "Each origin book/source/virtual hash/canary source/mode change must alter policy hash and invalidate both prior verification and prior reuse.",
    "R10-BRAKE-DEDUP": "Actual approved .8*.9*.8 quantity is exact72/125 with authentic independent verification; tuple multiplicity3 versus deduplicated18/25 result is asserted.",
    "R10-BRAKE-TIE": "Numeric-equal Decimal spellings retain duplicate tuple multiplicity and canonical string order/hash; full approved quantity/audit/prior controls also apply.",
    "R10-INPUT-ORDER": "Reversed semantic instruments have identical content hash/full audit/prior, including a genuine approved two-account permutation fixture.",
    "R10-POSITION-ORDER": "Nested reversed positions preserve authentic guard and full result/prior; genuine multi-account accepted fixture prevents degenerate empty/singleton proof.",
    "R10-ACCOUNT-ORDER": "Rich cross-segment canonical snapshot and actual approved two-account reversal pin canonical account ordering, full audit and prior identity.",
    "R10-RESERVATION-ORDER": "Reversed reservation collection must preserve content hash, audit and prior; rich genuine two-account fixture asserts approved behavior.",
    "R10-DERIVED-ORDER": "Reversed stored derived instruments preserve derived_hash plus full evaluated fingerprint/prior along with separately reordered policy maps.",
    "R10-D7-EXTERNAL-HASH": "Decoder pytest.raises includes unchanged valid canonical bytes with deliberately wrong independent expected_context_hash; exact external reference must be checked.",
    "R10-D7-INTERNAL-HASH": "Decoder pytest.raises changes record time inside payload while retaining stored/external old hash; internal payload hash validation is the isolated refusal.",
    "R10-D7-CANONICAL-BYTES": "Decoder pytest.raises explicitly includes leading whitespace on otherwise valid stored canonical bytes; changing only canonical-byte check should lose that rejection.",
    "R10-D7-NESTED-INTEGRITY": "A captured context is mutated in nested scenario sigmas; to_bytes and replay must each raise matching hash-integrity ValueError, not silently serialize/replay.",
    "R10-D7-PRESTATE": "Distinct bound pre-states replay actual approved quantities1 versus.8 and different full records; restored original record matches independent fresh evaluation.",
    "R10-D7-READINGS": "Metadata readings/floored/ATR bars leave legacy derived_hash equal but change context hash; restored full instrument metadata must equal the supplied original.",
    "R10-D7-SCENARIO-REFERENCE": "A structurally valid rehashed context with separately corrupted scenario_set_hash must raise ValidationError instead of deriving a replacement reference and accepting it.",
    "R10-D7-METHOD-KEYSET": "Rehashed extra method namespace is deliberately accepted/ignored by the permissive factory, so exact codec keyset pytest.raises isolates the stronger stored boundary.",
    "R10-D4-TP-SHARE-SUM": "Exact Fraction total is1+1e-28; low-precision ROUND_DOWN must still raise matched position-overclose ValidationError. Missing raise is an assertion witness.",
    "R10-D4-TP-QUANTITY-SUM": "Exact approved TP quantities overclose by1e-28 on a1e-28 grid; low-precision ROUND_DOWN must raise matched entry-overclose ValidationError.",
    "R10-D4-INVERSE-ABS": "Actual stored inverse reconstruction/replay under Inexact/Rounded traps must preserve approval and complete answer/record/context bytes; engine arithmetic refusals must become designated value assertions, never credit raw unexpected exceptions.",
    "R10-D2-CLUSTER-MEMBERS": "Genuine approved two-account multi-instrument case reverses non-singleton cluster members, then requires identical policy hash/full audit, valid old approval and prior identity.",
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def dump(path, value):
    with path.open("xb") as handle:
        handle.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from scopes(child, name)


def span(text, qualified):
    if qualified is None:
        return 0, len(text), None
    found = [node for name, node in scopes(ast.parse(text)) if name == qualified]
    if len(found) != 1:
        raise ValueError("Scope does not resolve uniquely: " + str(qualified))
    node = found[0]
    lines = text.splitlines(keepends=True)
    first = min([node.lineno, *(item.lineno for item in getattr(node, "decorator_list", ()))])
    return sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno])), node


def primary(selector, manifest):
    name, function = selector.split("::", 1)
    function = function.split("[", 1)[0]
    raw = (SOURCE / name).read_bytes()
    assert sha(raw) == manifest["files"][name]
    text = raw.decode("utf-8")
    first, end, node = span(text, function)
    assert node is not None
    assertions = [ast.get_source_segment(text, item) for item in ast.walk(node) if isinstance(item, ast.Assert)]
    raises = [ast.get_source_segment(text, item) for item in ast.walk(node) if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == "raises"]
    assert assertions or raises or "_refused(" in text[first:end]
    return {"selector": selector, "path": name, "file_sha256": sha(raw), "first_line": node.lineno, "last_line": node.end_lineno, "definition_ast_sha256": sha(ast.dump(node, include_attributes=False).encode()), "definition_source_sha256": sha(text[first:end].encode()), "assertions": assertions, "pytest_raises": raises}


def main():
    original_raw, legacy_raw, manifest_raw = INPUT.read_bytes(), LEGACY.read_bytes(), (ARCHIVE / "manifest.json").read_bytes()
    source, legacy, manifest = json.loads(original_raw), json.loads(legacy_raw), json.loads(manifest_raw)
    assert manifest["head"] == "0431127aa1b6b7889d03898bb63f9b39ac77c50a" and len(manifest["files"]) == 1257
    assert len(source["mutations"]) == len(legacy["mutants"]) == len(ORACLES) == 58
    by_id = {row["id"]: (index, row) for index, row in enumerate(legacy["mutants"])}
    rows, rewrites, pins, primary_refs = [], [], {}, {}
    for index, old in enumerate(source["mutations"]):
        row = copy.deepcopy(old)
        ident = row["id"].removeprefix("H4-R10-")
        old_index, historical = by_id[ident]
        assert ident in ORACLES and old["legacy_table"]["sha256"] == sha(legacy_raw)
        row["origin"] = {"task": "R10", "id": ident, "catalogue": str(LEGACY), "sha256": sha(legacy_raw), "row_index": old_index}
        row["root_static_mapping_preserved"] = {"path": str(INPUT), "sha256": sha(original_raw), "row_index": index, "origin": old["origin"], "status": old["status"], "disposition": old["disposition"], "application": old["application"]}
        row["primary_nodes"] = row.pop("namedprimary_nodes")
        row["expected_assertion"] = {"any_message_contains": []}
        row["base_sha256"] = manifest["files"][row["path"]]
        application = row["application"]
        if ident == "R10-P5-GLOBAL-E":
            application["old"] = "row.withdrawal_permission_detected is True for row in rows"
            application["new"] = "row.withdrawal_permission_detected is True for row in ()"
        elif ident == "R10-P5-GLOBAL-V":
            application["old"] = "row.withdrawal_permission_detected is True\n                and (row.venue_id is self.venue or row.venue_id not in cleared)\n                for row in self.inputs.venue_operating"
            application["new"] = "row.withdrawal_permission_detected is True\n                and (row.venue_id is self.venue or row.venue_id not in cleared)\n                for row in ()"
        raw = (SOURCE / row["path"]).read_bytes()
        assert sha(raw) == row["base_sha256"]
        pins[row["path"]] = sha(raw)
        text = raw.decode("utf-8")
        first, end, node = span(text, application["scope"])
        piece = text[first:end]
        assert piece.count(application["old"]) == 1, row["id"]
        changed = (text[:first] + piece.replace(application["old"], application["new"], 1) + text[end:]).encode("utf-8")
        assert changed != raw
        ast.parse(changed)
        compile(changed, row["path"], "exec", dont_inherit=True)
        row["static_anchor_matches"] = 1
        row["candidate_mutant_sha256"] = sha(changed)
        row["current_scope_ast_sha256"] = None if node is None else sha(ast.dump(node, include_attributes=False).encode())
        if ident.startswith("R10-P5-GLOBAL-"):
            row["current_semantic_reanchor"] = {"old_mapping_match_count": old["static_anchor_matches"], "reason": "Current C26 aggregate pause-clear composition retains the same withdrawal detection predicate but binds/filters rows (evaluator) and adds clear-aware condition (verifier). This edit disables only that global any traversal inside its original qualified scope; all surrounding current policy/guards are preserved. Named unscoped OFF/UNKNOWN/ON assertions exercise the same historical fault.", "fresh_credit": 0}
            rewrites.append(row["id"])
        if historical["status"] == "PROVEN_EQUIVALENT_VALID_SCHEMA":
            row["status"] = "EQUIVALENT"
            row["disposition"] = "Preserved historical valid-schema equivalence, not a kill. Integer TimeMs schedule endpoints and integer Count-second cutoff retain the same floor comparison law. No execution or kill credit."
            row["historical_equivalence_proof"] = historical["equivalence_proof"]
        else:
            row["status"] = "READY"
            row["disposition"] = "Reviewed static eligibility only: current exact scoped edit and named primary assertions. Same-source native green baseline, fresh execution, zero-error actual designated assertion and independent causal review remain mandatory; no historical kill is reused as fresh credit."
        row["legacy_status"] = historical["status"]
        row["legacy_primary_oracle_claim"] = historical.get("primary_oracle")
        row["fresh_execution_credit"] = 0
        row["primary_causal_review"] = {"review_kind": "READ_ONLY_CURRENT_SOURCE_AND_ASSERTIONS", "expected_behavior": ORACLES[ident], "any_message_contains_empty_semantics": "No additional message filter; actual call AssertionError/DID NOT RAISE at a designated primary plus all baseline/settings/origin/restore checks and manual causality review are still required. Unexpected exceptions/import/compile/collection errors never qualify.", "references": []}
        for selector in row["primary_nodes"]:
            if selector not in primary_refs:
                primary_refs[selector] = primary(selector, manifest)
            row["primary_causal_review"]["references"].append(primary_refs[selector])
        rows.append(row)
    assert Counter(row["status"] for row in rows) == {"READY": 56, "EQUIVALENT": 2}
    for ref in primary_refs.values():
        pins[ref["path"]] = ref["file_sha256"]
    helper_paths = ["tests/unit/risk/gate_support.py", "tests/unit/risk/test_r10_mutation_controls.py", "tests/unit/risk/test_verify_gates.py"]
    for name in helper_paths:
        assert sha((SOURCE / name).read_bytes()) == manifest["files"][name]
        pins[name] = manifest["files"][name]
    assert INPUT.read_bytes() == original_raw and LEGACY.read_bytes() == legacy_raw
    assert all(sha((SOURCE / name).read_bytes()) == value for name, value in pins.items())
    pack = {"schema": "h4-pack-v1", "pack_id": "r10-reviewed", "source_head": manifest["head"], "source_manifest_sha256": sha(manifest_raw), "source_archive_sha256": manifest["archive_sha256"], "source_file_count": len(manifest["files"]), "status": "STATIC_REVIEWED_ELIGIBILITY_ONLY_NOT_EXECUTED", "mutations": rows, "native_executions": 0, "fresh_kill_credit": 0, "acceptance_complete": False}
    dump(HERE / "catalogue.json", pack)
    result = {"schema": "h4-r10-static-review-v1", "status": "FROZEN_STATIC_REVIEWED_56_ELIGIBLE_2_EQUIVALENT_NATIVE_PENDING", "source_head": manifest["head"], "source_files": len(manifest["files"]), "catalogue_sha256": sha((HERE / "catalogue.json").read_bytes()), "root_static_original_sha256": sha(original_raw), "legacy_v8_sha256": sha(legacy_raw), "all_58_origin_rows_preserved": True, "all_58_exact_scope_anchors_unique_and_in_memory_compile_only": True, "scoped_reanchors": rewrites, "original_equivalence_dispositions_restored": [row["id"] for row in rows if row["status"] == "EQUIVALENT"], "unique_primary_selectors": len(primary_refs), "selected_source_test_pins": pins, "tests_started": 0, "project_imports": 0, "mutant_executions": 0, "Docker_calls": 0, "fresh_kill_credit": 0, "baseline_green_claim": False, "acceptance_complete": False, "original_inputs_and_source_unchanged": True, "strict_classifier_note": "R10 numeric trap test must yield an actual designated value assertion through real fail-closed engine behavior; a raw decimal exception remains INFRA/zero credit. No relaxed exception policy.", "protocol": "Current-source fresh native baselines and actual per-row primary assertion/JUnit/source-origin/restore proofs are pending. Existing historical kills are provenance/selector rationale only."}
    dump(HERE / "review.json", result)
    print(json.dumps({"catalogue_sha256": result["catalogue_sha256"], "review_sha256": sha((HERE / "review.json").read_bytes()), "statuses": dict(Counter(row["status"] for row in rows)), "primary_selectors": len(primary_refs)}))


if __name__ == "__main__":
    main()

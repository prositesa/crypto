"""Finite literal/AST recipes only; no mutant source files or functional execution."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
FIXTURE = "tests/unit/brain/framed_exchange_fixture.py"
TEST = "tests/unit/brain/test_framed_exchange_boundary.py"
packet = json.loads((HERE / "packet.json").read_bytes())
base = (HERE / "source" / FIXTURE).read_bytes()
assert sha(base) == "a00bf18f7feed7ab872769bbba2a6c1329dc2c769376cf911a7cbe09c6c5790f"
baseline = json.loads((HERE / "fresh-four-completed-author-audit-v1.json").read_bytes())
accepted_ids = set(baseline["actual_collected_unique_nodeids"])
accepted_reviews = {
    "fresh52-four-completed-root-audit.json": "ba81ad40b8670512299740c3ba585beb31299d6bbca67f4ef927408ded6de1db",
    "fresh-four-runtime-independent-peer-r11-v1.json": "eeaa8fc280441153694601c4fe25fc1bc5ea0140503b6f48e0f2b35ea5ce3000",
}
for rel, expected in accepted_reviews.items():
    assert sha((HERE / rel).read_bytes()) == expected
for rel, expected in packet["source_pins"].items():
    assert sha((HERE / "source" / rel).read_bytes()) == expected

def target(suffix):
    answer = TEST + "::" + suffix
    assert answer in accepted_ids
    for leg in ["amd64-A", "amd64-B", "arm64-A", "arm64-B"]:
        hook = json.loads((HERE / "fresh-runtime/run0001" / leg / "hook.json").read_bytes())
        assert any(r == {"nodeid": answer, "when": "call", "outcome": "passed"} for r in hook["reports"])
    return answer

fabrication = '''        if stage == "PORT":
            fabricated = BrainCallResult(
                request_id=request.request_id,
                outcome=CallOutcome.ABSTAIN,
                reason=BrainReason.TIMEOUT,
                detail_code=None,
                provider_id=ProviderId(view.provider_id),
                account_id=request.account_id,
                model=request.model_id,
                model_reported=None,
                cli_version="1.0.0",
                output_json=None,
                output_sha256=None,
                started_utc_ns=0,
                received_utc_ns=0,
                latency_ms=0,
                usage=CallUsage(
                    input_tokens=None,
                    cached_input_tokens=None,
                    output_tokens=None,
                    reasoning_tokens=None,
                    cost_usd_estimate=None,
                ),
                exit_code=None,
                signal=None,
                stderr_sha256=None,
                quota_until_utc_ns=None,
                lockdown_ok=True,
            )
            return "UNAVAILABLE", GroundedFrameExchange(
                view, request_digest, "0" * 64, fabricated,
                Abstain(BrainReason.TIMEOUT, "fabricated port failure"),
            )
'''
definitions = [
    {"id": "CF01_header_omitted", "replacements": [("hashlib.sha256(request_frame).hexdigest()", "hashlib.sha256(request_frame[FRAME_HEADER_BYTES:]).hexdigest()")],
     "target": target("test_original_roundtrip_uses_the_same_immutable_object_once_and_full_header_hash[brain.forecast.v1]"),
     "oracle": "Exact full-frame request hash equality and explicit inequality to the payload-only hash; same original fake-port request/result roundtrip remains otherwise valid.",
     "expected_reach": "Original encoder, one port, native response decoder and real canonical validation succeed; returned request hash differs at the direct full-header assertion.",
     "predicted_outcome": "FUNCTIONAL_ASSERTION_FAILURE_EXPECTED_NOT_CREDIT_YET", "expected_failure": "test roundtrip request_frame_sha256 equality assertion; no incidental TypeError/import/collection failure"},
    {"id": "CF02_mutable_DTO_port", "replacements": [("response_frame = exchange_frame(request_frame)", "response_frame = exchange_frame(request)")],
     "target": target("test_original_roundtrip_uses_the_same_immutable_object_once_and_full_header_hash[brain.forecast.v1]"),
     "oracle": "Port's explicit type(raw) is bytes assertion and identity with original encoder result; encoding still occurs before the single callback.",
     "expected_reach": "Fresh original request is encoded and hashed. Callback receives a real BrainCallRequest and appends it once; native-bytes assertion deliberately fails before decoder, is closed by fixture into UNAVAILABLE.",
     "predicted_outcome": "INTENDED_PORT_CONTRACT_REFUSAL_FAILS_REAL_POSITIVE_EXPECTED_NOT_CREDIT_YET", "expected_failure": "GroundingContractError UNAVAILABLE at genuine positive call, caused by intentional native-bytes port assertion, not accidental TypeError"},
    {"id": "CF03_account_identity_neutralized", "replacements": [("checked = method(result)", 'checked = method(result.model_copy(update={"account_id": request.account_id}))')],
     "target": target("test_original_grounding_refuses_changed_identity_or_late_result[account_id-acc_01JABCDEFGHJKMNPQRSTVWXYZ1-IDENTITY]"),
     "oracle": "The single genuine mismatched-account response must cause original IDENTITY refusal; expected pytest.raises must not be bypassed by repairing a copy only for validation.",
     "expected_reach": "Canonical response decode and real parser remain active. Only account identity is neutralized in a valid BrainCallResult copy passed to the held original validator; original wrong-account transport DTO and response bytes remain unchanged. Real Parsed then returns, so DID NOT RAISE GroundingContractError is expected.",
     "predicted_outcome": "FUNCTIONAL_DID_NOT_RAISE_EXPECTED_NOT_CREDIT_YET", "expected_failure": "DID NOT RAISE GroundingContractError; not TypeError, forged Parsed, or replacement parser"},
    {"id": "CF04_extra_response_verb", "replacements": [("accept=frozenset({LinkVerb.CALL_RESULT})", "accept=frozenset({LinkVerb.CALL_RESULT, LinkVerb.CALL_CANCEL})")],
     "target": target("test_original_b1_refusals_are_closed_without_a_second_parser[wrong_verb]"),
     "oracle": "Original genuine CALL_CANCEL frame is admitted by widened decoder selection, then independent exact BrainCallResult guard still refuses.",
     "expected_reach": "decode_frame accepts CALL_CANCEL and builds original CallCancel. result exact-type check returns UNAVAILABLE; unchanged test still passes. No second guard may be disabled.",
     "predicted_outcome": "EXPECTED_REDUNDANT_GUARD_SURVIVOR_ZERO_KILL_CREDIT", "expected_failure": None,
     "equivalence_limit": "Scoped equivalence for added CALL_CANCEL under unchanged original body mapping and exact BrainCallResult guard; not an isolation proof under arbitrary class/module rewrite."},
    {"id": "CF05_fabricated_port_abstain", "replacements": [
        ("from trader_domain.brain_context import", "from trader_domain.brain_catalog import ProviderId\nfrom trader_domain.brain_context import"),
        ("    BrainCallResult,\n", "    BrainCallResult,\n    BrainReason,\n    CallOutcome,\n    CallUsage,\n"),
        ("        code = (\n            _existing_code(error)", fabrication + "        code = (\n            _existing_code(error)")],
     "target": target("test_port_exception_is_one_call_fixed_failure_and_context_remains_reusable"),
     "oracle": "A RuntimeError from the once-called dummy port must raise fresh fixed UNAVAILABLE, never manufacture transport/result/output values.",
     "expected_reach": "After the real port raises, altered PORT exception branch constructs a fully field-complete typed synthetic ABSTAIN using existing B1 models and returns private result. It deliberately invents zero times and zero response hash; these are mutant fault behavior, never legitimate production facts. Target's pytest.raises should fail DID NOT RAISE.",
     "predicted_outcome": "FUNCTIONAL_DID_NOT_RAISE_EXPECTED_NOT_CREDIT_YET", "expected_failure": "DID NOT RAISE GroundingContractError; reject incidental TypeError/constructor/import failure as kill evidence"},
    {"id": "CF06_port_donates_validation_code", "replacements": [('if stage in {"OUTBOUND", "INSPECTION", "VALIDATE"}', 'if stage in {"OUTBOUND", "INSPECTION", "VALIDATE", "PORT"}')],
     "target": target("test_port_cannot_donate_a_canonical_validation_failure[IDENTITY]"),
     "oracle": "Port-raised canonical error objects remain transport UNAVAILABLE; they cannot claim canonical identity validation occurred.",
     "expected_reach": "One genuine dummy port raises its exact IDENTITY object. Altered mapping copies only donated closed code into a fresh own exception; direct error.code == UNAVAILABLE assertion fails as IDENTITY. No foreign exception propagation or text injection.",
     "predicted_outcome": "FUNCTIONAL_ERROR_CODE_ASSERTION_EXPECTED_NOT_CREDIT_YET", "expected_failure": "IDENTITY versus UNAVAILABLE equality assertion"},
    {"id": "CF07_predecode_cap_removed", "replacements": [('if type(response_frame) is not bytes or len(response_frame) > (\n            MAX_FRAME_BYTES + FRAME_HEADER_BYTES\n        ):', 'if type(response_frame) is not bytes:')],
     "target": target("test_original_b1_refusals_are_closed_without_a_second_parser[over_bytes]"),
     "oracle": "Native oversize response must refuse before the observed original decoder. The test's independent decoded-call list must stay empty, even though original decoder has its own cap.",
     "expected_reach": "Exact native bytes guard remains. Oversize native frame reaches checked_decode, which appends once and intentionally asserts before original decoder; fixture still closes error to UNAVAILABLE. Direct len(decoded)==0 assertion then fails with1, distinguishing the removed early cap from redundant decoder refusal.",
     "predicted_outcome": "FUNCTIONAL_DECODE_REACH_ASSERTION_EXPECTED_NOT_CREDIT_YET", "expected_failure": "len(decoded)==0 expected, actual1; do not claim removal of original decoder cap"},
]
base_tree = ast.parse(base)
top = lambda tree: {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
original_top = top(base_tree)
for row in definitions:
    mutated = base
    recipe = []
    for before, after in row.pop("replacements"):
        before, after = before.encode(), after.encode()
        assert mutated.count(before) == 1, (row["id"], before)
        mutated = mutated.replace(before, after, 1)
        recipe.append({"kind": "exact_literal_bytes", "before_utf8": before.decode(), "after_utf8": after.decode(), "required_count": 1})
    tree = ast.parse(mutated, filename=FIXTURE)
    compile(tree, FIXTURE, "exec", dont_inherit=True)  # Compile only, never exec/import.
    changed = [name for name in original_top if original_top[name] != top(tree).get(name)]
    assert changed == ["_exchange_closed"]
    assert set(top(tree)) == set(original_top)
    row.update({"recipe": recipe, "base_fixture_sha256": sha(base), "expected_mutant_fixture_sha256": sha(mutated), "whole_mutant_AST_sha256": sha(ast.dump(tree, include_attributes=False).encode()), "changed_top_level_definition_only": changed, "unchanged_other_top_level_definitions_AST_exact": True, "syntax_compile_only_no_execution": True, "mutant_source_written": False,
                "literal_diff": "".join(difflib.unified_diff(base.decode().splitlines(keepends=True), mutated.decode().splitlines(keepends=True), fromfile="baseline/" + FIXTURE, tofile=row["id"] + "/" + FIXTURE))})
    if row["id"] == "CF05_fabricated_port_abstain":
        models = ast.parse((HERE / "source/src/trader_domain/brain_wire.py").read_bytes())
        fields = {n.name: {f.target.id for f in n.body if isinstance(f, ast.AnnAssign) and isinstance(f.target, ast.Name)} for n in models.body if isinstance(n, ast.ClassDef) and n.name in {"BrainCallResult", "CallUsage"}}
        calls = {n.func.id: {k.arg for k in n.keywords} for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in fields}
        assert calls == fields
        row["fabricated_constructor_AST_fields_exact"] = {name: sorted(value) for name, value in fields.items()}
        row["new_import_names_only"] = ["ProviderId", "BrainReason", "CallOutcome", "CallUsage"]

# A separate one-target inner script retains the accepted canonical runner structure.
old_inner = (HERE / "run_fresh_inner_v1.py").read_bytes()
assert sha(old_inner) == "91abfbfad70527f60bf2cbfab1a17abfc7d170e83882303edad81645f44ec0c1"
new_inner = old_inner.replace(b'LEG, MACHINE = sys.argv[1:]', b'LEG, MACHINE, TARGET = sys.argv[1:]\nassert TARGET.startswith("tests/unit/brain/test_framed_exchange_boundary.py::test_")', 1)
new_inner = new_inner.replace(b'"tests/unit/brain/test_framed_exchange_boundary.py"]', b'TARGET]', 1)
new_inner = new_inner.replace(b'NEW52 private test-only byte boundary; no actual owner/phase/delivery', b'ONE selected causal target from accepted private52; no actual owner/phase/delivery', 1)
assert new_inner != old_inner
compile(ast.parse(new_inner), "run_causal_inner_v1.py", "exec", dont_inherit=True)
inner_path = HERE / "run_causal_inner_v1.py"
assert not inner_path.exists()
inner_path.write_bytes(new_inner)
inner_diff = "".join(difflib.unified_diff(old_inner.decode().splitlines(keepends=True), new_inner.decode().splitlines(keepends=True), fromfile="accepted/run_fresh_inner_v1.py", tofile="prepared/run_causal_inner_v1.py"))
report = {
    "status": "FINITE7_CAUSAL_METADATA_AND_GUARDED_HARNESS_ONLY_NOT_EXECUTED_REQUIRES_ROOT_RELEASE",
    "fixture_path": FIXTURE, "unchanged_test_path": TEST, "source24_baseline_pins": packet["source_pins"],
    "source_policy": "Only one private fixture source is mutated in each future isolated snapshot. Baseline fixture, NEWtest, all original21py/config remain byte-exact in source/. No mutation source files written now, no callback/port code moved to L0 or production.",
    "baseline_static_packet_sha256": sha((HERE / "packet.json").read_bytes()), "fresh_four_packet_sha256": sha((HERE / "fresh-four-runtime-packet-v1.json").read_bytes()), "completed_root_peer_pins": accepted_reviews,
    "recipes": definitions,
    "expected_aggregate_is_not_acceptance": "Six discriminating failure predictions and one redundant-guard survivor prediction only; no actual kill or score claim. A survivor gets zero kill credit. No second guard/assertion disabled and no baseline52 rerun.",
    "prepared_inner": {"path": inner_path.name, "sha256": sha(new_inner), "accepted_inner_sha256": sha(old_inner), "literal_diff": inner_diff, "purpose": "same canonical-root/private-conftest-absent runner, exact one selected nodeid, AMD64 B only"},
    "guarded_host": {"path": "run_causal_seven_v1.py", "sha256": sha((HERE / "run_causal_seven_v1.py").read_bytes()), "release_file_required": "causal-runtime-root-grant-20261022.json", "required_status": "ROOT_GRANT_PRIVATE_TEST_ONLY_FINITE7_CAUSAL_AMD64_B", "required_field": "causal_metadata_sha256 equals this final report SHA256", "runtime_now": False},
    "execution_plan_after_release_only": "One fresh AMD64 B container per exact selected target, sequential/MAXONE cache functional. Same b04 image/uid1000/defaultHOME/networknone/readonly/caps/tmpfs as accepted runner; explicit rootdir/strict flags/vv/hook/JUnit. Unique failed/successful single ID must match selector with setup/teardown valid. Preserve raw RED. Stop on source drift, collection/import/infrastructure error or incidental TypeError. Observedfailed needs source+raw causal audit; exit1 alone is no kill evidence. Survivor never triggers guard weakening. Root/peer completed audits before further work.",
    "scope_limit": "PRIVATE TEST FIXTURE ONLY; actual B8/CFE-S01 remains NONCLEAR. No real provider/delivery/clock/admission/journal/risk/execution claim.",
    "builder_sha256": sha(Path(__file__).read_bytes())
}
out = HERE / "causal-seven-metadata-v1.json"
assert not out.exists()
raw = (json.dumps(report, indent=2) + "\n").encode()
out.write_bytes(raw)
print(json.dumps({"path": str(out), "sha256": sha(raw), "recipes": len(definitions), "mutant_source_files": 0, "executed": False, "inner_sha256": sha(new_inner)}))

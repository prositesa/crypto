"""Freeze bounded R0-R8 raw review and18 exact-cause proposals; never executes tests."""
import hashlib
import json
from collections import Counter
from pathlib import Path

PACK = Path(__file__).resolve().parent
path = PACK / "handoff-runtime-review.json"
raw = path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "a0ed9bf3c1fb363d9c340f91b9edad1168e198c70751cb88352bbd6b9c3bf8a5"
review = json.loads(raw)
rows = {row["id"]: row for row in review["rows"]}
assert len(rows) == 205 and review["summary"] == {"KILLED_CANDIDATE": 187, "INFRA": 18}
assert review["reused_frozen_review"]["children"] == 38 and review["reused_frozen_review"]["new_children_audited_here"] == 167
assert len(review["baselines"]) == 170 and review["reused_baseline_groups"] == 33 and review["fresh_baseline_groups"] == 137
assert review["terminal_proof"]["all1257_source_private_restored"]

source_signals = {}
for ident, signals in {
    "R0.M3": ("AR-P-04", "BROKEN", "trader.config"),
    "R0.M4": ("RSK-1", "imports random", "src/trader/risk/clean.py"),
    "R0.M4b": ("RSK-1", "imports random", "src/trader/risk/__init__.py"),
}.items():
    row = rows[ident]
    assert row["target_kind"] == "source_text" and row["status"] == "KILLED_CANDIDATE"
    text = "\n".join(f["longrepr"] for f in row["causal_primary_failures"])
    assert all(signal in text for signal in signals), ident
    source_signals[ident] = {"target_kind": "source_text", "actual_named_call_assertions": [f["nodeid"] for f in row["causal_primary_failures"]], "actual_diagnostic_fragments": [line.strip() for line in text.splitlines() if any(signal in line for signal in signals)][:18], "not_import_or_compile_failure": True, "no_arbitrary_nonassertion_credit": True}
assert all(a["original_alias_has_actual_named_failure"] for a in review["canonical_json_original_witnesses"])
assert sum(len(a["witnesses"]) for a in review["canonical_json_original_witnesses"]) == 4
assert all(w["status"] == "DIRECT_CALL_FAILURE" for a in review["canonical_json_original_witnesses"] for w in a["witnesses"])

causes = {
    "R2.R2-M2": ("COLLECTION_VALUE_ID_DRIFT_WITH_ACTUAL_ASSERTIONS", "The single EXCHANGE_DEGRADED enum value is re-spelled. The corresponding parameter id changes to EXCHANGE_DEGRADE; all other ids/counts are unchanged. Both actual enum-name/value assertion and fixed c2 catalogue assertion fail. No missing selector, setup/import error or arbitrary inventory waiver.", ["AssertionError"], ["test_c1_every_value_is_domain_dot_code", "test_c2_the_catalogue_keeps_every_pinned_code_in_its_place"]),
    "R2.R2-M2b": ("COLLECTION_VALUE_ID_DRIFT_WITH_ACTUAL_ASSERTIONS", "The single STALE_MARKET_DATA value is re-spelled STALE_DATA; exactly one parameter id changes with it. Real c1/c2 call assertions detect the spelling. Retain raw collection-drift INFRA until exact per-row policy review, no generic normalization.", ["AssertionError"], ["test_c1_every_value_is_domain_dot_code", "test_c2_the_catalogue_keeps_every_pinned_code_in_its_place"]),
    "R2.R2-M7": ("MIXED_ASSERTION_AND_VALID_BASELINE_MODEL_FAILURE", "Inverting KELLY_NO_EDGE book classification fails the original exact CodeKind assertion and invalidates two formerly valid PAPER/LIVE RiskVerdict constructions. Native ValidationError is during the named positive call, not import/setup. No claim later readback assertions execute.", ["AssertionError", "pydantic_core._pydantic_core.ValidationError"], ["tests/unit/risk/test_reason_codes.py", "tests/unit/risk/support.py:212"]),
    "R3.R3-M1b": ("MIXED_SOURCE_ASSERTION_AND_VALID_BASELINE_PARSER_FAILURE", "Adding a required read of intentionally ignored maintMarginPercent makes eight original missing/None/garbage ignored-field positive parse calls raise symbols:none_parsed. Separate named source-field assertion actually reports maintMarginPercent. Both are original witnesses, not a transplanted/private constructor failure.", ["AssertionError", "trader.adapters.binance.parsing.ParseFailure"], ["src/trader/adapters/binance/parse_instrument_risk.py:283"]),
    "R3.R3-M2": ("VALID_BASELINE_PARSER_CALL_FAILURE", "Requiring MIN_NOTIONAL on COIN-M destroys valid native COIN-M/quarterly parsing. Both selected positive parser calls raise exact ParseFailure symbols:none_parsed at the no-rows branch; no fixture/setup fault.", ["trader.adapters.binance.parsing.ParseFailure"], ["src/trader/adapters/binance/parse_instrument_risk.py:283"]),
    "R3.R3-M14": ("VALID_BASELINE_DRY_RUN_MODEL_CALL_FAILURE", "Removing 'not verdict.dry_run' from the approval-presence equivalence makes the valid dry-run GateAnswer(verdict=dry,approval=None) fail construction in the first equality operand. This proves a dry-run schema/availability regression, not that an executable dry-run approval was successfully created later.", ["pydantic_core._pydantic_core.ValidationError"], ["tests/unit/risk/test_inputs.py:1216"]),
    "R4.R4-A1": ("ORDINARY_NUMERIC_ASSERTIONS_PLUS_ASSERTION_ONLY_HYPOTHESIS_GROUP", "Removing Bybit extra-margin fee adjustment directly fails both BY3/BY4 golden LP literals. Hypothesis also emits an ExceptionGroup with exactly two printed native AssertionError children (NONE/PRICE status and exact Fraction/tick root). Strict wrapper classification remains INFRA; no general ExceptionGroup acceptance proposed.", ["AssertionError", "builtins.ExceptionGroup"], ["tests/unit/risk/test_risk_math_properties.py:471", "tests/unit/risk/test_risk_math_properties.py:476"]),
    "R5.M-ceil": ("ORDINARY_NUMERIC_ASSERTION_PLUS_NATIVE_ZERO_DENOMINATOR", "Changing k ceil to floor produces actual captured-book k7 versus expected8 and k0 on the short 0.95 golden. The latter divides an exact Fraction by0 inside _fhs_tail. Real native arithmetic regression; not fixture division or setup.", ["AssertionError", "builtins.ZeroDivisionError"], ["src/trader_domain/risk_stats.py:1106", "/usr/local/lib/python3.14/fractions.py:847"]),
    "R7.R7-COLL": ("VALID_BASELINE_RETURNED_EXPOSURE_SHAPE_FAILURE", "Discarding _collateral rows returns an empty native collateral_coins() result. The original one-row tuple-unpacking witness raises ValueError(expected1,got0) after metrics_of returns; the repeated selected test fails the same way. This is returned-book-shape evidence, not invalid private fixture construction.", ["builtins.ValueError"], ["tests/unit/risk/test_book.py:438"]),
    "R1.R1-M3c": ("VALID_BASELINE_CONFIGURATION_EQUALITY_FAILURE", "Changing ordering '>' to '>=' rejects legitimate equality in defaults/valid SYSTEM-H configuration. All59 actual failures are named call ConfigError CONTRADICTION, from native settings loading. No setup/import errors; does not prove any wrong SYSTEM write was accepted.", ["trader.config.errors.ConfigError"], ["src/trader/config/settings.py:269"]),
    "R4.R4-A6": ("ORDINARY_NUMERIC_ASSERTION_PLUS_ASSERTION_ONLY_HYPOTHESIS_GROUP", "Dropping OKX extra margin directly fails the OK4 safe-tick LP literal. The Hypothesis ExceptionGroup prints exactly two native AssertionError children (exact Fraction/tick root and NONE/PRICE status). Retain raw INFRA; no arbitrary grouped-exception whitelist.", ["AssertionError", "builtins.ExceptionGroup"], ["tests/unit/risk/test_risk_math_properties.py:471", "tests/unit/risk/test_risk_math_properties.py:476"]),
    "R0.M2": ("EXACT_SOURCE_CONTRACT_LOOKUP_AND_SET_ASSERTION", "Deleting AR-P-04-RISK makes the original exact contract lookup raise KeyError('AR-P-04-RISK') and the separate exact documented-set assertion actually fail. This is metadata/contract presence, not import/compilation/bootstrap failure.", ["builtins.KeyError", "AssertionError"], ["tests/architecture/test_import_contracts.py:116"]),
    "R1.R1-M1": ("MIXED_NAMESPACE_ASSERTION_AND_VALID_REGISTRY_REJECTION", "Changing risk.limits namespace to classA/AIWRITE fails the exact GLOSSARY class-H assertion and causes two native registry reads to raise ConfigError REGISTRY_INVALID on row/namespace disagreement. It proves namespace contract failure and fail-closed refusal, not successful AI access.", ["AssertionError", "trader.config.errors.ConfigError"], ["src/trader/config/registry.py:414"]),
    "R2.R2-M6": ("VALID_BASELINE_EXACT_JSON_CALL_FAILURE", "Removing parse_float=Decimal creates floats for otherwise valid JSON numeric recorded fields. Native parse_intent_json wraps validation as IntentSchemaError with raw_confidence/risk_reward/expected_value_r float_refused. This occurs in the original positive exact-number parse call.", ["trader_domain.risk_intent.IntentSchemaError"], ["src/trader_domain/risk_intent.py:904"]),
    "R4.R4-M18": ("VALID_BASELINE_NATIVE_ZERO_DENOMINATOR", "Allowing denominator==0 reaches numerator/denominator in the native inverse1x-short liquidation root. Four selected golden/property executions raise exact Fraction(1,0) ZeroDivisionError; original inputs were valid baseline NONE cases.", ["builtins.ZeroDivisionError"], ["src/trader_domain/risk_money.py:751", "/usr/local/lib/python3.14/fractions.py:847"]),
    "R7.R7-O9": ("VALID_BASELINE_NATIVE_NEGATIVE_RISK_REFUSAL", "Letting a crossed profit-side stop produce a negative move sends native negative risk into Exposure validation. The independent nonnegative invariant raises BookError RISK.CALC_FAILURE:risk must not be negative. It proves the stress-fallback contract was lost; no accepted negative-risk exposure is claimed.", ["trader_domain.risk_book.BookError"], ["src/trader_domain/risk_book.py:186"]),
    "R8.R8-M71": ("VALID_BASELINE_ZERO_NAV_STATE_CALL_FAILURE", "Replacing exhausted-day blocked handling with StateError causes the native second evaluate_trips call across midnight at zero equity to raise 'zero day-start NAV'. Original baseline must remain blocked without division; later latch assertions do not execute under mutant.", ["trader_domain.risk_state.StateError"], ["src/trader_domain/risk_state.py:254"]),
    "R8.R8-M72": ("VALID_BASELINE_WITHDRAWAL_MODEL_CALL_FAILURE", "Adding reference_capital>0 invalidates two legitimate NavLedger.flow withdrawals whose reference capital is0/-50 while units/equity remain valid. Native model_validate inside flow raises exact greater_than ValidationError, not a fixture constructor failure.", ["pydantic_core._pydantic_core.ValidationError"], ["src/trader_domain/risk_state.py:214"]),
}
held = {ident for ident, row in rows.items() if row["status"] == "INFRA"}
assert held == set(causes) and len(held) == 18
proposal = []
for ident, (kind, note, types, locations) in causes.items():
    row = rows[ident]
    assert all(f["when"] == "call" for f in row["all_failures"])
    text = "\n".join(f["longrepr"] for f in row["all_failures"])
    assert all(location in text for location in locations), ident
    if not row["same_collection"]:
        assert ident in {"R2.R2-M2", "R2.R2-M2b"}
        assert len(row["collection_difference"]["baseline_only"]) == len(row["collection_difference"]["mutant_only"]) == 1
    if ident in {"R4.R4-A1", "R4.R4-A6"}:
        group = next(f for f in row["all_failures"] if f["exception_type"] == "ExceptionGroup")
        assert group["message"] == "Hypothesis found 2 distinct failures. (2 sub-exceptions)"
        assert group["longrepr"].count("| AssertionError:") == 2
        assert any(f["actual_assertion"] for f in row["all_failures"])
    proposal.append({"id": ident, "raw_status": "INFRA", "proposed_review_kind": kind, "independent_actual_cause": note, "observed_exception_types": dict(Counter(f["exception_type"] for f in row["all_failures"])), "qualified_names_from_native_trace": types, "required_native_trace_fragments_present": locations, "actual_named_failures": [{k: f[k] for k in ("nodeid", "when", "exception_type", "actual_assertion", "message")} for f in row["all_failures"]], "same_collection": row["same_collection"], "collection_difference": row["collection_difference"], "zero_setup_collection_XML_errors": True, "valid_same_settings_baseline": row["baseline"], "root_per_row_qualification_pending": True, "automatic_credit": 0, "no_driver_policy_or_original_test_change": True})
review["status"] = "CLOSED_INDEPENDENT_R0_R8_205_RUNTIME_REVIEW_187_STRICT_18_PER_ROW_REVIEW_HOLDS"
review["issues"] = []
review["raw_intermediate_audit_sha256"] = hashlib.sha256(raw).hexdigest()
review["strict_trial_recommendations"] = 187
review["non_strict_per_row_cause_proposal"] = proposal
review["source_text_actual_graph_and_scanner_signals"] = source_signals
review["canonical_json_alias_closure"] = "All four original named witnesses actually fail under one identical complete canonical_json payload: canonical text, content SHA, golden intent id, and every-key-field golden ids. One trial/payload, two original row aliases, no extra unique credit."
review["process_counts"] = {"fresh_native_processes": 137 + 205, "reused_old_process_proofs_not_fresh": 33, "combined_run_id_pid_identity_keys": len(review["process_identity_keys"])}
assert review["process_counts"]["combined_run_id_pid_identity_keys"] == 375
review["raw_call_exception_types"] = dict(Counter(f["exception_type"] for row in rows.values() for f in row["all_failures"]))
review["acceptance_limits"] = "Independent bounded raw review closed,187 strict native named-call candidate recommendations. Remaining18 preserve rawINFRA and zero automatic credit:2 exact enum-value parameter-ID drifts,7 mixed named assertion+semantic/grouped failures,9 native positive-call semantic failures. Root may qualify only exact reviewed row causes under PLAN339-347; no generic collection/exception whitelist, test rewrite, import-error kill, unsafe approval claim or old raw relabel.33 baseline groups were reused, not rerun; prior38 review preserved and only167 newly audited. Full H4/Phase4 acceptance and global complete-payload dedup remain root duties."
review["H4_credit"] = "187 strict recommendations only;18 exact per-row proposals pending root acceptance, no automatic credit."
review["finalizer_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
path.write_bytes((json.dumps(review, indent=2, sort_keys=True) + "\n").encode("utf-8"))
print(json.dumps({"status": review["status"], "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "strict": 187, "holds": 18, "source_text_signals": list(source_signals), "original_alias_witnesses": 4, "fresh_processes": 342, "reused_groups": 33}))

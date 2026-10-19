"""Build a cache-only R10 mutation DESIGN; do not execute or write any mutant.

Only this script's new JSON output is written. Source/test bytes are read and
hashed twice. Every proposed edit is applied and compiled in memory. A ready
entry is not a kill claim: the focused baseline and mutant still need Linux
execution and assertion-level review using the established R9 classifications.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
ENGINE = "src/trader_domain/risk_evaluate.py"
VERIFY = "src/trader_domain/risk_verify.py"
INPUTS = "src/trader_domain/risk_inputs.py"
VERDICT = "src/trader_domain/risk_verdict.py"
RECORDS = "src/trader_domain/risk_records.py"
CODES = "src/trader_domain/risk_codes.py"
GATES = "tests/unit/risk/test_engine_gates.py"
PROPERTIES = "tests/unit/risk/test_engine_gate_properties.py"
FAMILY = "tests/unit/risk/test_engine_family_gates.py"
INDEPENDENT = "tests/unit/risk/test_verify_gates.py"
CONTRACTS = "tests/unit/risk/test_r10_gate_contracts.py"
GOLDEN = "tests/unit/risk/test_r10_record_golden.py"
REPLAY = "src/trader_domain/risk_replay.py"
INTENT = "src/trader_domain/risk_intent.py"
REPLAY_TESTS = "tests/unit/risk/test_r10_replay_context.py"
CONTROLS = "tests/unit/risk/test_r10_mutation_controls.py"
NUMERIC = "tests/unit/risk/test_r10_numeric_context.py"


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def selector(path: str, name: str) -> str:
    return path + "::" + name


def build() -> dict[str, object]:
    sources = {
        path: (ROOT / path).read_bytes()
        for path in (ENGINE, VERIFY, INPUTS, VERDICT, RECORDS, CODES, REPLAY, INTENT)
    }
    watched = dict(sources)
    for path in (
        *sorted((ROOT / "src").rglob("*.py")),
        *sorted((ROOT / "tests/unit/risk").rglob("*.py")),
        *sorted((ROOT / "tests/integration/risk").rglob("*.py")),
        ROOT / "tests/fixtures/risk/r10-approved-check-v1.json",
        ROOT / "tests/conftest.py",
        ROOT / "pyproject.toml",
    ):
        if path.is_file():
            watched[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    entries: list[dict[str, object]] = []
    scopes: dict[tuple[str, str], tuple[str, int]] = {}

    def find_scope(path: str, scope: str) -> tuple[str, int]:
        if (path, scope) in scopes:
            return scopes[path, scope]
        source = sources[path].decode("utf-8")
        tree = ast.parse(source)
        found: list[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef] = []

        def visit(body: list[ast.stmt], prefix: str = "") -> None:
            for node in body:
                if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                    qualified = prefix + node.name
                    if qualified == scope:
                        found.append(node)
                    visit(node.body, qualified + ".")

        visit(tree.body)
        if len(found) != 1:
            raise ValueError(f"Expected one scope {path}:{scope}, found {len(found)}")
        node = found[0]
        block = "".join(source.splitlines(keepends=True)[node.lineno - 1 : node.end_lineno])
        scopes[path, scope] = (block, node.lineno)
        return block, node.lineno

    def add(
        ident: str,
        requirement: str,
        description: str,
        path: str,
        scope: str,
        old: str,
        new: str,
        tests: list[str],
        *,
        oracle: str,
        missing_control: str | None = None,
    ) -> None:
        source = sources[path].decode("utf-8")
        newline = "\r\n" if b"\r\n" in sources[path] else "\n"
        old, new = old.replace("\n", newline), new.replace("\n", newline)
        block, line = find_scope(path, scope)
        matches = block.count(old)
        if matches != 1 or old == new:
            raise ValueError(f"Invalid unique edit {ident}: {matches} scoped matches")
        replacement = block.replace(old, new, 1)
        offset = sum(len(row) for row in source.splitlines(keepends=True)[: line - 1])
        if source[offset : offset + len(block)] != block:
            raise ValueError(f"Scope offset mismatch: {ident}")
        mutant = (source[:offset] + replacement + source[offset + len(block) :]).encode("utf-8")
        # Compilation is deliberately non-executing and writes no pyc.
        compile(mutant, f"<R10-design:{ident}:{path}>", "exec", dont_inherit=True)
        for target in tests:
            test_path, name = target.split("::", 1)
            raw = (ROOT / test_path).read_bytes()
            watched.setdefault(test_path, raw)
            if not any(
                isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name
                for node in ast.parse(raw).body
            ):
                raise ValueError(f"Missing top-level test selector {target}")
        entries.append(
            {
                "id": ident,
                "requirement": requirement,
                "description": description,
                "status": "NEEDS_DIRECT_CONTROL" if missing_control else "STATIC_READY_NOT_RUN",
                "path": path,
                "scope": scope,
                "scope_first_line": line,
                "old": block,
                "new": replacement,
                "local_old": old,
                "local_new": new,
                "old_matches": 1,
                "whole_block_text_matches": source.count(block),
                "application": "Resolve the unique AST-qualified scope; replace its one local anchor. Never global-replace duplicate method text.",
                "base_source_sha256": sha(sources[path]),
                "mutant_source_sha256": sha(mutant),
                "tests": tests,
                "primary_oracle": oracle,
                "missing_control": missing_control,
                "mutant_execution": "NOT_RUN",
            }
        )

    def e(ident: str, requirement: str, scope: str, old: str, new: str, test: str,
          oracle: str, missing: str | None = None) -> None:
        add(ident, requirement, requirement, ENGINE, scope, old, new, [test],
            oracle=oracle, missing_control=missing)

    def v(ident: str, requirement: str, scope: str, old: str, new: str, name: str,
          missing: str | None = None) -> None:
        add(ident, requirement, requirement, VERIFY, scope, old, new,
            [selector(INDEPENDENT, name)],
            oracle="Baseline resealed answer verifies; changing only raw facts must make the independent verifier return False.",
            missing_control=missing)

    # PLAN mandatory cases. Each record specifies which implementation is faulty.
    v("R10-M30-V", "M30: trust gate_open instead of raw symbol admission", "_RawGates._quality",
      "quality.state in {DataState.FRESH, DataState.QUIET, DataState.LAGGING}\n"
      "                and quality.excluded is False\n"
      "                and quality.provisional is False\n"
      "                and not quality.ntc_codes", "quality.gate_open",
      "test_resealed_open_report_never_authorizes_bad_raw_symbol_state")
    v("R10-M31-V", "M31: admit UNKNOWN symbol state", "_RawGates._quality",
      "{DataState.FRESH, DataState.QUIET, DataState.LAGGING}",
      "{DataState.FRESH, DataState.QUIET, DataState.LAGGING, DataState.UNKNOWN}",
      "test_resealed_open_report_never_authorizes_bad_raw_symbol_state")
    e("R10-M32-E", "M32: use five-second approval TTL for quality age", "_GateRun.quality",
      "self.policy.method.verdict_max_age_ms * 1_000_000", "self.policy.verdict_max_age_ns",
      selector(GATES, "test_quality_age_is_not_the_longer_executable_approval_ttl"),
      "Raw GateReport.open must fail at quality age 3000000001 ns, independently of late sizing/verifier failure.")
    v("R10-M32-V", "M32: independent verifier uses approval TTL for quality age", "_RawGates._quality",
      "self.policy.method.verdict_max_age_ms * 1_000_000", "self.policy.verdict_max_age_ns",
      "test_raw_quality_age_is_inclusive_and_not_the_approval_ttl")
    e("R10-M33-E", "M33: skip book_judged=False depth requirement", "_GateRun.quality",
      "if not facts.book_judged:", "if False and not facts.book_judged:",
      selector(GATES, "test_missing_external_depth_is_refused_by_the_gate_before_liquidity_sizing"),
      "Exact MISSING_ORDER_BOOK gate code must remain; generic later LIQUIDITY_UNKNOWN/CALC_FAILURE is not a kill oracle.")
    v("R10-M33-V", "M33: independent verifier ignores unjudged book", "_RawGates._quality",
      "if quality.book_judged is not True:", "if False and quality.book_judged is not True:",
      "test_unjudged_book_requires_a_fresh_depth_sample")
    v("R10-M34-V", "M34: ignore raw global state", "_RawGates._quality",
      "_require(global_quality.state in {GlobalState.OK, GlobalState.DEGRADED})", "pass",
      "test_raw_global_state_closes_a_resealed_open_report")
    e("R10-M35-E", "M35: drop symbol NTC codes", "_GateRun.quality",
      "self.codes.update(RiskCode(code.value) for code in facts.ntc_codes)", "pass",
      selector(GATES, "test_original_quality_ntcs_survive_the_gate_and_public_refusal_verbatim"),
      "Literal four-code set must match GateReport and public refusal; rejection alone is insufficient.")
    e("R10-M35-GLOBAL-E", "M35: drop global NTC codes", "_GateRun.quality",
      "self.codes.update(RiskCode(code.value) for code in global_facts.ntc_codes)", "pass",
      selector(GATES, "test_original_quality_ntcs_survive_the_gate_and_public_refusal_verbatim"),
      "The measured ABNORMAL_LATENCY code must survive verbatim alongside three symbol codes.")
    e("R10-M36-E", "M36: skip TradFi session rule", "_GateRun.run",
      "self.sessions()", "pass",
      selector(FAMILY, "test_real_captured_saturday_schedule_blocks_a_trading_tradfi_contract"),
      "Captured Saturday must produce SESSION_CLOSED at the raw gate after a real open positive control.")
    e("R10-M37-E", "M37: force reductions through increasing path", "evaluate",
      "if effect is IntentEffect.RISK_REDUCING:",
      "if False and effect is IntentEffect.RISK_REDUCING:",
      selector(PROPERTIES, "test_inverse_valid_reduction_ignores_all_ntcs_trips_nan_stats_and_guard"),
      "Actual REDUCE/CLOSE/tightening remain APPROVED with poisoned entry fields and absent limits/derived/guard.")
    add("R10-M43-SCHEMA", "M43/P7: add a benchmark risk input", "Forbidden display-only benchmark enters RiskInputs",
        INPUTS, "RiskInputs", "now_utc_ns: TimeNs", "now_utc_ns: TimeNs\n    benchmark: Decimal | None = None",
        [selector(GOLDEN, "test_current_complete_approved_check_record_matches_every_literal_golden_byte")],
        oracle="Pinned complete record changes because a forbidden input enters its input hash; additionally require a direct schema-name oracle before P7 closure.",
        missing_control="Add explicit forbidden-name assertions over all risk input/context schemas and a display-only context invariance control. Existing AiRiskView check is not complete P7.")
    add("R10-M90-CODES", "M90/D3: use set iteration for code order", "Emit hash-seed-dependent reason order",
        CODES, "catalogue_order", "return tuple(code for code in RiskCode if code in chosen)",
        "return tuple(chosen)",
        [selector("tests/unit/risk/test_reason_codes.py", "test_c5_the_order_is_deterministic")],
        oracle="Literal complete catalogue sequence must be preserved; also execute multi-code failures under seeds 0/1/4242 without -I.")
    add("R10-M91-CLOCK", "M91/D5: host timestamp in audit record", "Ignore supplied audit timestamp",
        VERDICT, "check_record", "at_utc_ns=at_utc_ns,", "at_utc_ns=__import__(\"time\").time_ns(),",
        [selector(GOLDEN, "test_current_complete_approved_check_record_matches_every_literal_golden_byte")],
        oracle="A valid but host-dependent timestamp changes literal full record bytes; architecture scanner remains an additional control.")
    add("R10-M91-UUID", "M91/D5: random previous hash in audit record", "Ignore supplied previous chain hash",
        VERDICT, "check_record", "prev_hash=prev_hash,", "prev_hash=__import__(\"uuid\").uuid4().hex * 2,",
        [selector(GOLDEN, "test_current_complete_approved_check_record_matches_every_literal_golden_byte")],
        oracle="A well-shaped but random 64-hex previous hash changes literal record bytes; no malformed-shape or import-error kill credit.")
    add("R10-M92-RECORD", "M92/D6: omit decision provenance hashes", "Drop inputs/derived/policy hashes from stored verdict",
        VERDICT, "check_record", "verdict=verdict.to_record(),",
        "verdict={k: v for k, v in verdict.to_record().items() if k not in {\"inputs_hash\", \"derived_hash\", \"policy_hash\"}},",
        [selector(GOLDEN, "test_current_complete_approved_check_record_matches_every_literal_golden_byte")],
        oracle="Pinned standalone full text must detect missing fields even though the chain can be resealed around the shortened object.")
    add("R10-M93-MONEY", "M93: str(float) monetary serialization", "Convert exact Decimal to binary float text",
        RECORDS, "plain", "return decimal_text(value)", "return str(float(value))",
        [selector(GOLDEN, "test_current_complete_approved_check_record_matches_every_literal_golden_byte")],
        oracle="Full literal monetary text and hashes must match; review runtime failures separately from assertion kills.")
    v("R10-HELD-V", "PLAN: check only candidate quality", "_RawGates._quality",
      "required.update(position.key for position in account.positions)", "pass",
      "test_another_held_instruments_quality_is_checked_after_resealing")
    e("R10-HELD-E", "PLAN: evaluator checks only candidate quality", "_GateRun.__init__",
      "self.keys = {intent.instrument_key} | {\n"
      "            row.key for account in inputs.accounts for row in account.positions\n        }",
      "self.keys = {intent.instrument_key}",
      selector(INDEPENDENT, "test_another_held_instruments_quality_is_checked_after_resealing"),
      "Need a direct evaluator GateReport assertion with healthy candidate and stale held key; verifier-only test does not exercise this edit.",
      "Add direct evaluate_gates held-symbol closure + public exact-code assertion, with a valid full-chain baseline.")
    e("R10-DELIVERY-CLOCK-E", "PLAN/D5: delivery cutoff uses host clock", "_GateRun.instrument",
      "spec.delivery_ms * 1_000_000 - self.inputs.now_utc_ns",
      "spec.delivery_ms * 1_000_000 - __import__(\"time\").time_ns()",
      selector(FAMILY, "test_quarterly_delivery_cutoff_uses_injected_time_and_exact_boundary"),
      "Boundary test uses injected now; do not execute a host-clock mutant while real wall time is within its accidental equivalent region.",
      "Make the focused control explicitly trap/replace host time in the isolated mutant process, or review architecture-scanner assertion, to avoid date-dependent equivalence.")

    # New temporal, normalization, policy binding and independent-gate branches.
    e("R10-FUTURE-E", "Quality/depth/operating future ages must fail", "_GateRun.fresh",
      "0 <= self.inputs.now_utc_ns - at <= maximum", "self.inputs.now_utc_ns - at <= maximum",
      selector(GATES, "test_quality_age_is_not_the_longer_executable_approval_ttl"),
      "Age -1 ns is rejected while zero and exact upper boundary pass.")
    v("R10-FUTURE-V", "Independent future ages must fail", "_RawGates._fresh",
      "0 <= self.inputs.now_utc_ns - at <= age", "self.inputs.now_utc_ns - at <= age",
      "test_raw_quality_age_is_inclusive_and_not_the_approval_ttl")
    e("R10-QUALITY-EQUALITY-E", "Quality maximum age is inclusive", "_GateRun.fresh",
      "self.inputs.now_utc_ns - at <= maximum", "self.inputs.now_utc_ns - at < maximum",
      selector(GATES, "test_quality_age_is_not_the_longer_executable_approval_ttl"),
      "The exact 3000000000 ns positive must remain approved.")
    e("R10-SESSION-EQUALITY-E", "Known session must extend beyond preclose horizon", "_GateRun.sessions",
      "seen and covered_until > horizon", "seen and covered_until >= horizon",
      selector(FAMILY, "test_preclose_cutoff_has_a_real_open_session_positive_control"),
      "At exact cutoff equality raw SESSION_CLOSED remains, with a strictly outside positive.")
    e("R10-SESSION-GAP-E", "Session horizon must be contiguous and unique", "_GateRun.sessions",
      "segment.start_ms == covered_until if seen else segment.start_ms <= now",
      "segment.start_ms >= covered_until if seen else segment.start_ms <= now",
      selector(FAMILY, "test_tradfi_raw_gate_proves_unique_known_coverage_through_cutoff"),
      "Gap within the relevant horizon must fail even when final segment extends beyond cutoff.",
      "Existing six evaluator cases cover UNKNOWN/overlap/continuous coverage, not an actual gap. Add a direct omitted-interval negative plus contiguous positive.")
    e("R10-SESSION-UNKNOWN-E", "Session UNKNOWN never proves open coverage", "_GateRun.sessions",
      "SessionType.OVERNIGHT,", "SessionType.OVERNIGHT,\n                    SessionType.UNKNOWN,",
      selector(FAMILY, "test_tradfi_raw_gate_proves_unique_known_coverage_through_cutoff"),
      "Explicit UNKNOWN segment is closed; AST compilation alone cannot validate enum member availability.")
    e("R10-SESSION-NS-E", "Session clock retains nanoseconds", "_GateRun.sessions",
      "Fraction(self.inputs.now_utc_ns, 1_000_000)", "Fraction(self.inputs.now_utc_ns // 1_000_000)",
      selector(FAMILY, "test_tradfi_raw_gate_proves_unique_known_coverage_through_cutoff"),
      "Need an evaluator sub-millisecond horizon case; verifier already has its own exact-ns negative.",
      "Add direct evaluator equality+1ns session horizon assertion; existing verifier exact-ns test does not cover evaluator edit.")
    v("R10-SESSION-EQUALITY-V", "Verifier exact preclose horizon excludes equality", "_RawGates._session",
      "_require(covered > horizon)", "_require(covered >= horizon)",
      "test_tradfi_horizon_uses_exact_ns_and_rejects_the_cutoff_equality")
    v("R10-SESSION-NS-V", "Verifier session horizon keeps nanoseconds", "_RawGates._session",
      "Fraction(self.inputs.now_utc_ns, 1_000_000)", "Fraction(self.inputs.now_utc_ns // 1_000_000)",
      "test_tradfi_horizon_uses_exact_ns_and_rejects_the_cutoff_equality")
    v("R10-VIRTUAL-DAILY-V", "Own virtual daily latch survives recovered headroom", "_RawGates._guard",
      "and not facts.daily_latch", "and True", "test_virtual_own_guard_blockers_apply_despite_recovered_positive_headroom")
    v("R10-VIRTUAL-TOTAL-V", "Own virtual total latch survives recovered headroom", "_RawGates._guard",
      "and not guard.total_latch", "and True", "test_virtual_global_guard_blockers_apply_to_the_same_virtual_book")
    v("R10-INTEGRITY-V", "Enabled integrity cannot be ignored", "_RawGates._instrument",
      "if self.gates.integrity_enabled and self.intent.action is not IntentAction.MOVE_PROTECTION:",
      "if False and self.gates.integrity_enabled and self.intent.action is not IntentAction.MOVE_PROTECTION:",
      "test_enabled_integrity_requires_its_own_current_unflagged_fact")
    e("R10-SOURCE-E", "A8: guard book/source provenance must match", "_GateRun.guard",
      "origin.book is self.intent.book and origin.source.value == source", "True",
      selector(GATES, "test_missing_gate_policy_or_origin_is_unknown_even_with_empty_supplied_codes"),
      "A source mismatch needs a raw GateReport assertion, independent of later legacy fence refusal.",
      "Current selector covers absent origin only. Add source/book mismatch with valid own virtual/live baseline; tag is schema provenance, not authenticity.")
    e("R10-CANARY-UNAVAILABLE-E", "A8: unavailable canary source cannot authorize active canary", "_GateRun.guard",
      "all(not facts.canary.active for facts in guard.venues.values())", "True",
      selector(CONTRACTS, "test_guard_source_and_virtual_identity_metadata_are_policy_bound"),
      "Hash binding alone does not prove source-aware active-canary veto.",
      "Add inactive/unavailable positive plus active/unavailable raw-gate negative; retain last-SBOX/CIJ legitimate controls.")
    e("R10-CANARY-PAUSE-E", "A8: PAUSE must restrict other venues", "_GateRun.guard",
      '(mode.value != "PAUSE" or facts.canary.evidence_venue is self.venue)', "True",
      selector(CONTRACTS, "test_guard_source_and_virtual_identity_metadata_are_policy_bound"),
      "Need active known canary evidence venue vs another started venue, with TRADE_AT_CAP positive.",
      "Add explicit cross-venue PAUSE/TRADE_AT_CAP controls; origin policy hash test alone is insufficient.")
    e("R10-P5-GLOBAL-E", "A8: P5 withdrawal ON is a global raw veto", "_GateRun.system",
      "row.withdrawal_permission_detected is True for row in self.inputs.venue_operating",
      "row.withdrawal_permission_detected is True for row in ()",
      selector(INDEPENDENT, "test_foreign_p5_withdrawal_detection_is_a_global_raw_veto"),
      "The verifier has a foreign P5 test; evaluator needs a direct raw-report proof at a different candidate venue.",
      "Add evaluator foreign-venue P5 ON global closure and UNKNOWN/local-scope controls.")
    v("R10-P5-GLOBAL-V", "A8: verifier checks foreign P5 withdrawal detection", "_RawGates._operating",
      "row.withdrawal_permission_detected is True for row in self.inputs.venue_operating",
      "row.withdrawal_permission_detected is True for row in ()",
      "test_foreign_p5_withdrawal_detection_is_a_global_raw_veto")

    for ident, local_old, local_new, name in (
        ("R10-POLICY-GATES-HASH", '"gate_policy": None if self.gate_policy is None else self.gate_policy.canonical(),',
         '"gate_policy": None,', "test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior"),
        ("R10-POLICY-ORIGIN-HASH", '"guard_origin": self.guard_origin,', '"guard_origin": None,',
         "test_guard_source_and_virtual_identity_metadata_are_policy_bound"),
    ):
        e(ident, "Policy provenance and prior identity bind every consumed setting", "EvaluationPolicy.policy_hash",
          local_old, local_new, selector(CONTRACTS, name),
          "Changed policy must change hash and invalidate prior approval; compare complete answer and record.")
    e("R10-BRAKE-DEDUP", "D2: unnamed brake multiset retains duplicates", "EvaluationPolicy.__post_init__",
      "sorted(self.downward_multipliers, key=lambda value: (Fraction(value), str(value)))",
      "sorted(set(self.downward_multipliers), key=lambda value: (Fraction(value), str(value)))",
      selector(CONTRACTS, "test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit"),
      "Independent Fraction oracle requires 72/125 vs deduplicated 18/25 and actual approved min-notional-valid quantity.")
    e("R10-BRAKE-TIE", "D2: numerically equal Decimal encodings have deterministic tie order", "EvaluationPolicy.__post_init__",
      "key=lambda value: (Fraction(value), str(value))", "key=lambda value: Fraction(value)",
      selector(CONTRACTS, "test_downward_factor_hash_normal_form_retains_numeric_equal_duplicate_factors"),
      "Equivalent encodings in different insertion order preserve duplicate count and policy hash.")
    add("R10-INPUT-ORDER", "D2/P8: raw instrument tuple order leaks into provenance", "Remove instrument-key serialization order",
        INPUTS, "RiskInputs._canonical_rows",
        "handler(tuple(sorted(instruments, key=lambda row: (row.venue.value, row.symbol))))",
        "handler(instruments)",
        [selector(CONTRACTS, "test_semantic_collection_order_preserves_approval_audit_and_prior_identity")],
        oracle="At least three genuine instruments permute; full verdict/approval/record bytes and prior object identity must match.")
    add("R10-POSITION-ORDER", "D2/P8: nested held position order leaks into provenance", "Remove held instrument-key serialization order",
        INPUTS, "AccountState._canonical_rows",
        "handler(tuple(sorted(positions, key=lambda row: (row.venue.value, row.symbol))))",
        "handler(positions)",
        [selector(CONTRACTS, "test_nested_account_order_preserves_economic_result_and_authentic_guard")],
        oracle="Two held symbols independently permute while authentic guard bytes stay fixed; compare whole verified answer and record.")
    add("R10-ACCOUNT-ORDER", "D2/P8: account venue order leaks into normalization", "Remove venue ordering from account/operating keyed collections",
        INPUTS, "RiskInputs._canonical_rows",
        "handler(tuple(sorted(venues, key=lambda row: row.venue_id.value)))", "handler(venues)",
        [selector(CONTRACTS, "test_rich_normal_form_keeps_segments_distinct_and_sorts_only_semantic_collections")],
        oracle="Two-account structural normalized/hash oracle must preserve distinct venue keys. This does not substitute for the still-missing approved multi-account economic fixture.")
    add("R10-RESERVATION-ORDER", "D2/P8: own reservation order leaks into provenance", "Remove reservation identity ordering",
        INPUTS, "RiskInputs._canonical_rows",
        "handler(tuple(sorted(reservations, key=lambda row: row.reservation_id)))", "handler(reservations)",
        [selector(CONTRACTS, "test_semantic_collection_order_preserves_approval_audit_and_prior_identity")],
        oracle="Two distinct historical intents/reservations are independent of candidate; full record and prior reuse must match.")
    e("R10-DERIVED-ORDER", "D2/D7: stored quantized instruments are semantically keyed", "DerivedInputs.derived_hash",
      "for row in sorted(self.instruments, key=lambda item: item.key)", "for row in self.instruments",
      selector(CONTRACTS, "test_funding_maps_clusters_and_stored_derived_order_preserve_the_full_record"),
      "Stored derived permutation keeps complete approved audit; no statistics recomputation supplies the oracle.")

    # The new pure D7 codec is now frozen and independently read-reviewed.
    for ident, requirement, scope, old, new, name, oracle, missing in (
        ("R10-D7-EXTERNAL-HASH", "D7: independently cited context reference is mandatory", "DecisionContext.from_bytes",
         "if context.context_hash != expected_context_hash:",
         "if False and context.context_hash != expected_context_hash:",
         "test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference",
         "A valid different envelope must be refused against the original external hash, even if its internal hash is correct.", None),
        ("R10-D7-INTERNAL-HASH", "D7: payload must match its own context hash", "DecisionContext._hash_matches",
         "if self.context_hash != content_hash(self.payload):", "if False and self.context_hash != content_hash(self.payload):",
         "test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference",
         "Changing only stored audit time with an old hash must fail even when the external reference still matches the old hash.", None),
        ("R10-D7-CANONICAL-BYTES", "D7: only canonical stored bytes are accepted", "DecisionContext.from_bytes",
         "if context.to_bytes() != data:", "if False and context.to_bytes() != data:",
         "test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference",
         "Whitespace-prefixed otherwise valid strict JSON must fail; the hash alone does not enforce canonical envelope bytes.", None),
        ("R10-D7-NESTED-INTEGRITY", "D7: nested mutation cannot silently serialize under an old hash", "DecisionContext.to_bytes",
         "validated = type(self).model_validate(plain_object(self))", "validated = self",
         "test_exact_guard_wire_order_is_preserved_and_nested_mutation_cannot_bypass_integrity",
         "Mutating a nested sigma must make to_bytes raise before reuse of the sealed reference; replay remains a separate check.", None),
        ("R10-D7-PRESTATE", "D7: use exact pre-decision state rather than reset/latest state", "DecisionContext.replay",
         "data.pre_state,", 'data.pre_state.model_copy(update={"resume_remaining": 0, "resume_multiplier": __import__("decimal").Decimal(1)}),',
         "test_exact_predecision_state_is_bound_and_restored_instead_of_a_later_state",
         "Stored later resume state must still size .8 rather than the unbraked old-state quantity1; compare complete original record.", None),
        ("R10-D7-READINGS", "D7: preserve statistics metadata beyond legacy derived_hash", "_Instrument.of",
         "readings=vol.readings,", "readings=0,",
         "test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them",
         "Original readings+1 changes context hash and must restore exactly despite unchanged legacy derived_hash.", None),
        ("R10-D7-SCENARIO-REFERENCE", "D7: do not silently repair a mismatched scenario reference", "_Derived.restore",
         "scenario_set_hash=self.scenario_set_hash,", "scenario_set_hash=self.scenarios.restore().scenario_set_hash,",
         "test_even_rehashed_structurally_invalid_contexts_fail_closed",
         "A rehashed envelope with a wrong scenario_set_hash must fail, rather than replacing the cited reference with a new computed one.", None),
        ("R10-D7-METHOD-KEYSET", "D7: exact stored method namespace cannot silently ignore unrelated fields", "_Method.restore",
         "if set(self.values) != set(METHOD_KEYS):", "if False and set(self.values) != set(METHOD_KEYS):",
         "test_even_rehashed_structurally_invalid_contexts_fail_closed",
         "Current unknown risk.inv key is also rejected by the downstream factory; need a non-risk namespace extra to isolate this exact keyset guard.",
         "Add a rehashed valid-method payload with an unrelated namespace key (e.g. ui.benchmark) that RiskMethod.from_values otherwise ignores."),
    ):
        add(ident, requirement, requirement, REPLAY, scope, old, new,
            [selector(REPLAY_TESTS, name)], oracle=oracle, missing_control=missing)

    # V4 adds only the four distinct defects found by genuine D2/D4 controls.
    add("R10-D4-TP-SHARE-SUM", "D4: exact TP shares cannot depend on ambient Decimal sum",
        "Revert ProtectionSpec's exact Fraction sum", INTENT, "ProtectionSpec._within_the_position",
        "sum((Fraction(level.fraction_of_position) for level in self.take_profits), Fraction(0))",
        "sum((level.fraction_of_position for level in self.take_profits), Decimal(0))",
        [selector(NUMERIC, "test_exact_tp_fraction_overclose_is_rejected_even_when_ambient_rounding_hides_it")],
        oracle="Literal Fraction sum is 1+1/10**28. Under ROUND_DOWN the Decimal-sum revert silently admits it; the direct constructor must still raise ValidationError. Full hostile-context approved positives are separately pinned by the current six-case numeric control.")
    add("R10-D4-TP-QUANTITY-SUM", "D4: exact approved TP quantities cannot overclose",
        "Revert ApprovedOrderIntent's exact Fraction quantity sum", VERDICT, "ApprovedOrderIntent._alignment_problems",
        "sum((Fraction(level.quantity) for level in self.take_profits), Fraction(0)) > Fraction(\n            self.quantity\n        )",
        "sum((level.quantity for level in self.take_profits), Decimal(0)) > self.quantity",
        [selector(NUMERIC, "test_exact_approved_tp_quantities_cannot_overclose_by_one_tiny_grid_step")],
        oracle="A validated 1e-28 grid closes one exact grid step beyond quantity1; ROUND_DOWN must not conceal it from the approved-order constructor.")
    e("R10-D4-INVERSE-ABS", "D4: inverse candidate absolute Decimal must stay exact", "_EntryCase._caps",
      "unit_notional=candidate.unit.delta.copy_abs(),", "unit_notional=abs(candidate.unit.delta),",
      selector(NUMERIC, "test_full_stored_construction_and_approval_ignore_hostile_decimal_context"),
      "High-price inverse perpetual/delivery stored reconstruction under precision6/Inexact+Rounded traps must still produce the original complete approved answer and record. Do not count an escaped runtime exception as a kill.")
    e("R10-D2-CLUSTER-MEMBERS", "D2: cluster member order is a semantic set", "_EntryCase._statistics_context",
      "and {\n                frozenset(group)\n                for group in clusters(\n                    derived.cvar_model.matrix, threshold=policy.method.cluster_rho\n                )\n            }\n            == {frozenset(group) for group in policy.book_terms.clusters}",
      "and set(clusters(derived.cvar_model.matrix, threshold=policy.method.cluster_rho))\n            == set(policy.book_terms.clusters)",
      selector(CONTRACTS, "test_approved_two_account_permutations_preserve_complete_audit_and_prior"),
      "True owned two-account economics must remain fully approved under reversal of members within the non-singleton BTC/ETH cluster, with identical policy hash, complete audit and prior reuse; a late STATS_UNAVAILABLE is a regression. This is not the existing serializer-order mutation.")

    # V3: the ten previously pending controls now have a focused green baseline.
    # None of these edits has been executed as a mutant. Two floor-now edits are
    # equivalent on this schema and are deliberately excluded from kill claims.
    direct = {
        "R10-M43-SCHEMA": ["test_benchmark_names_and_unvalidated_display_extras_cannot_enter_risk_inputs"],
        "R10-HELD-E": ["test_actual_held_symbol_quality_closes_the_raw_gate_before_prior_or_sizing"],
        "R10-DELIVERY-CLOCK-E": ["test_delivery_cutoff_reads_only_injected_now_even_under_a_hostile_host_clock"],
        "R10-SESSION-GAP-E": ["test_tradfi_requires_a_gapless_horizon_in_the_instruments_own_group"],
        "R10-SESSION-NS-E": ["test_tradfi_evaluator_pins_one_ns_before_at_and_after_the_exact_cutoff"],
        "R10-SOURCE-E": ["test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive"],
        "R10-CANARY-UNAVAILABLE-E": ["test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot"],
        "R10-CANARY-PAUSE-E": ["test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue"],
        "R10-P5-GLOBAL-E": [
            "test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local",
            "test_p5_unknown_permission_is_still_a_local_candidate_veto",
        ],
        "R10-D7-METHOD-KEYSET": ["test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores"],
    }
    raw_controls = (ROOT / CONTROLS).read_bytes()
    control_names = {node.name for node in ast.parse(raw_controls).body if isinstance(node, ast.FunctionDef)}
    watched[CONTROLS] = raw_controls
    for row in entries:
        if row["id"] in direct:
            names = direct[row["id"]]
            if not set(names) <= control_names:
                raise ValueError("Missing new direct control: " + str(row["id"]))
            row["previous_tests"] = row["tests"]
            row["tests"] = [selector(CONTROLS, name) for name in names]
            row["resolved_direct_control_obligation"] = row["missing_control"]
            row["missing_control"] = None
            row["status"] = "STATIC_READY_NOT_RUN"
        if row["id"] in {"R10-SESSION-NS-E", "R10-SESSION-NS-V"}:
            row["status"] = "PROVEN_EQUIVALENT_VALID_SCHEMA"
            row["equivalence_proof"] = (
                "SessionSegment start_ms/end_ms are integer TimeMs and preclose cutoff is integer Count seconds. "
                "For n=now_ns, q=floor(n/1000000), r=n/1000000-q in[0,1), and every integer endpoint e "
                "and integer cutoff c, e>q+r+c iff e>q+c, and e<=q+r+c iff e<=q+c. "
                "The same identities preserve current/future selection and first-segment start inclusion. "
                "After a segment is seen, covered_until/covered is an integer end_ms, so subsequent equality "
                "and strict horizon comparisons remain unchanged. With no segment, both reject. "
                "Therefore replacing the rational moment by its millisecond floor changes no admitted or "
                "refused valid schedule in either implementation. Do not count these as assertion kills. "
                "The separate >= horizon mutants are reachable and the explicit one-ns controls pin that boundary."
            )
    equality = next(row for row in entries if row["id"] == "R10-SESSION-EQUALITY-E")
    equality["tests"].append(selector(CONTROLS, "test_tradfi_evaluator_pins_one_ns_before_at_and_after_the_exact_cutoff"))
    receipt_path = HERE / "mutation-controls-final.json"
    receipt_raw = receipt_path.read_bytes()
    receipt = json.loads(receipt_raw)
    if not receipt["complete"] or not receipt["watched_files_unchanged"]:
        raise ValueError("Focused new controls are not a complete unchanged green baseline")
    historical_drift = {
        name: {"historical": digest, "current": sha(watched[name])}
        for name, digest in receipt["hashes_after"].items()
        if name in watched and sha(watched[name]) != digest
    }
    if sha(raw_controls) != receipt["hashes_after"][CONTROLS]:
        raise ValueError("The frozen25-control test changed without a new reviewed baseline")
    for row in entries:
        if row["id"] in {"R10-INPUT-ORDER", "R10-POSITION-ORDER", "R10-ACCOUNT-ORDER", "R10-RESERVATION-ORDER"}:
            row["tests"].append(selector(CONTRACTS, "test_approved_two_account_permutations_preserve_complete_audit_and_prior"))

    inventory = {path: sha(raw) for path, raw in sorted(watched.items())}
    if any((ROOT / path).read_bytes() != raw for path, raw in watched.items()):
        raise ValueError("Source/test changed during design capture; do not publish mixed snapshot")
    return {
        "schema": "r10-mutation-design-v4",
        "status": "DESIGN_ONLY_NOT_EXECUTED",
        "owner": "/root/router_tests, same canonical R10 claim",
        "canonical_write_operations": 0,
        "mutant_execution_count": 0,
        "gate_execution_count": 0,
        "baseline_green_claim": False,
        "historical_new_controls_focused_baseline": {
            "scope": "Only the new25 direct controls before the later genuine D2/D4 fixes; final source requires its own new baselines",
            "receipt": receipt_path.relative_to(ROOT).as_posix(),
            "receipt_sha256": sha(receipt_raw),
            "test_sha256": sha(raw_controls),
            "linux": "25PASS3.04s; zero failures/errors/skips; pinned offline image",
            "statics": "new-file Ruff/format/strict mypy PASS",
            "current_source_drift": historical_drift,
            "final_source_baseline_green_claim": False,
        },
        "existing_r9_acceptance": "Retained independently; not rerun and not counted as new R10 kills.",
        "source_and_selected_test_sha256": inventory,
        "entry_count": len(entries),
        "static_ready_count": sum(row["status"] == "STATIC_READY_NOT_RUN" for row in entries),
        "needs_direct_control_count": sum(row["status"] == "NEEDS_DIRECT_CONTROL" for row in entries),
        "proven_equivalent_valid_schema_count": sum(row["status"] == "PROVEN_EQUIVALENT_VALID_SCHEMA" for row in entries),
        "all_entries_unique_scoped_edit_and_in_memory_compile": True,
        "execution_protocol": [
            "Wait for root's current final source/test checkpoint; rebuild and review hash deltas, including the new frozen D7 codec.",
            "Use one existing offline Linux gate image identified by immutable image ID; no source download/build fallback.",
            "Mount canonical source and fixed harness read-only; copy required exact source/tests/fixtures to private tmpfs; no canonical source edit.",
            "Run each unique focused selector set on unmodified private bytes first; require exit0, nonzero identical complete JUnit inventory and no unexpected skip/error.",
            "Apply exactly one pinned scoped edit; verify base and resulting SHA, compile and import intended private target module with module-path proof.",
            "Run the same selector set under identical environment/profile/timeout; use established R9 JUnit classifier, then inspect primary-oracle failure.",
            "Only exit1 with assertion failures, no errors, same complete case/skip inventories and a matching green baseline is a candidate KILL; unexpected exception/timeout/import/compile/collection failures are not kills.",
            "A resealed-positive fixture must verify before its negative; evaluator gate mutants need direct gate/code assertions, not merely late CALC_FAILURE from independent verification.",
            "Do not edit selectors to hide failures or rerun all old catalogues; record every survivor/equivalent/infra result and add targeted controls only for a concrete reachable gap.",
            "Run D3 child controls without -I, explicit PYTHONHASHSEED0/1/4242 and controlled private PYTHONPATH/module-file proof; parent launcher isolation may remain -I.",
            "Before/after canonical inventory SHA must match; retain source, mutant SHA, selectors, exact command/env/image, full stdout/JUnit and reasoned disposition.",
        ],
        "open_design_obligations": [
            "M43 structural schema/rejected-extra boundary now has a direct control. Root owns separate P7 display-only benchmark/daily-PnL invariance; never remove actual economic provenance to force invariance.",
            "D2 now has a true owned approved multi-account/cross-segment fixture and non-singleton cluster-member permutations; selected normalization mutants cite this full proof as well as structural controls. Final source baselines remain mandatory before execution.",
            "D4 now has six root-owned full hostile-context/inverse/small-grid/multiple-TP and exact-overclose controls. V4 adds three exact independent defect reverts; final source/gate/mutation receipts remain required.",
            "D7 now has eight exact codec edits against independently reviewed fc13032f/current5cd1fec1; external hash, chronology and complete guards remain required. New policy/derived unrelated-namespace controls isolate the exact method keyset guard from the permissive registry factory.",
            "New source/canary/P5 controls use genuine owned producer positives and explicit negative-only metadata faults. Remaining virtual persisted fast/rest and LIVE withdrawal-generation scope must still map to final tests before whole-R10 closure.",
        ],
        "mutants": entries,
    }


if __name__ == "__main__":
    target = HERE / "r10-mutation-catalogue-design-v4.json"
    payload = build()
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({"path": str(target), "sha256": sha(target.read_bytes()),
                      "entries": payload["entry_count"],
                      "static_ready": payload["static_ready_count"],
                      "needs_direct_control": payload["needs_direct_control_count"]}, indent=2))

"""R10 gate examples use raw facts and independently open positive controls."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.domain.quality_support import make_global, verdict
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import approved_case, projected_quality, with_candidate_quality
from trader_domain.market_quality import Admission, DataState, GlobalState, InputKind, Reason
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import DEPTH_BAND_FRACTION, ReconciliationStatus, depth_sample
from trader_domain.risk_verdict import VerdictDecision

D = Decimal


def test_documented_paper_baseline_passes_all_gates_and_independent_verifier() -> None:
    approved_case(entry_case())


def test_global_no_trade_closes_a_genuinely_fresh_symbol() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns, global_state=GlobalState.NO_TRADE
    )
    # RECONNECTS closes the global gate without making the symbol state bad.
    assert quality.state is DataState.FRESH
    assert feed.state is GlobalState.NO_TRADE
    inputs = with_candidate_quality(inputs, quality, feed)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    assert report.codes
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert set(report.codes) <= set(answer.verdict.reason_codes)


@pytest.mark.parametrize("symbol_state", [DataState.FRESH, DataState.QUIET, DataState.LAGGING])
@pytest.mark.parametrize("global_state", [GlobalState.OK, GlobalState.DEGRADED])
def test_fresh_quiet_and_lagging_with_ok_or_degraded_have_real_positive_controls(
    symbol_state: DataState, global_state: GlobalState
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states={InputKind.MARK: symbol_state},
        global_state=global_state,
        forged_gate_open=False,
    )
    assert not quality.gate_open
    inputs = with_candidate_quality(inputs, quality, feed)
    approved_case((intent, inputs, limits, state, derived, policy))


@pytest.mark.parametrize("symbol_state", [DataState.STALE, DataState.UNKNOWN])
def test_forged_open_flag_cannot_approve_stale_or_unknown(symbol_state: DataState) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states={InputKind.MARK: symbol_state},
        forged_gate_open=True,
    )
    assert quality.gate_open
    inputs = with_candidate_quality(inputs, quality, feed)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None


@pytest.mark.parametrize("case", ["excluded", "provisional", "missing-critical", "listing-unknown"])
def test_actual_aggregate_admission_and_missing_input_close_entries(case: str) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        admission=Admission.EXCLUDED
        if case == "excluded"
        else Admission.LISTING_UNKNOWN
        if case == "listing-unknown"
        else Admission.SCORED,
        provisional=case == "provisional",
        omit=(InputKind.MARK,) if case == "missing-critical" else (),
    )
    if case == "excluded":
        assert quality.excluded
    elif case == "provisional":
        assert quality.provisional
    else:
        assert quality.state is DataState.UNKNOWN
    inputs = with_candidate_quality(inputs, quality, feed)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    assert report.codes
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


@pytest.mark.parametrize("subject", ["symbol", "global"])
@pytest.mark.parametrize(
    ("age_ns", "allowed"),
    [(-1, False), (0, True), (2_999_999_999, True), (3_000_000_000, True), (3_000_000_001, False)],
)
def test_quality_age_is_not_the_longer_executable_approval_ttl(
    subject: str, age_ns: int, allowed: bool
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.method.verdict_max_age_ms == 3000
    assert policy.verdict_max_age_ns > 3_000_000_000
    quality, feed = projected_quality(judged_utc_ns=inputs.now_utc_ns)
    if subject == "symbol":
        quality = quality.model_copy(update={"as_of_utc_ns": inputs.now_utc_ns - age_ns})
    else:
        feed = feed.model_copy(update={"as_of_utc_ns": inputs.now_utc_ns - age_ns})
    inputs = with_candidate_quality(inputs, quality, feed)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.open is allowed
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert (answer.approval is not None) is allowed
    if not allowed:
        assert RiskCode.STALE_MARKET_DATA in report.codes


def test_original_quality_ntcs_survive_the_gate_and_public_refusal_verbatim() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    global_fault = make_global(
        verdict(InputKind.LATENCY, DataState.STALE, reasons=(Reason.LAG_ABOVE_MAX,))
    )
    quality, feed = projected_quality(
        judged_utc_ns=inputs.now_utc_ns,
        states={
            InputKind.MARK: DataState.STALE,
            InputKind.BOOK: DataState.GAP,
            InputKind.PRICE: DataState.INVALID,
        },
        global_override=global_fault,
    )
    expected = {
        RiskCode.STALE_MARKET_DATA,
        RiskCode.MISSING_ORDER_BOOK,
        RiskCode.INVALID_PRICE,
        RiskCode.ABNORMAL_LATENCY,
    }
    assert {RiskCode(code.value) for code in (*quality.ntc_codes, *feed.ntc_codes)} == expected
    inputs = with_candidate_quality(inputs, quality, feed)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert set(report.codes) == expected
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert set(answer.verdict.reason_codes) == expected


def test_new_global_ntc_is_not_masked_by_a_separately_judged_healthy_symbol() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    # These are two actual Phase3 projections: the symbol was judged healthy,
    # then the current global latency observation became faulty independently.
    quality, healthy_global = projected_quality(judged_utc_ns=inputs.now_utc_ns)
    global_fault = make_global(
        verdict(InputKind.LATENCY, DataState.STALE, reasons=(Reason.LAG_ABOVE_MAX,))
    )
    _, current_global = projected_quality(
        judged_utc_ns=inputs.now_utc_ns, global_override=global_fault
    )
    assert not quality.ntc_codes
    assert not healthy_global.ntc_codes
    assert current_global.ntc_codes
    assert {RiskCode(code.value) for code in current_global.ntc_codes} == {
        RiskCode.ABNORMAL_LATENCY
    }
    inputs = with_candidate_quality(inputs, quality, current_global)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.codes == (RiskCode.ABNORMAL_LATENCY,)
    assert not report.open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert answer.verdict.reason_codes == (RiskCode.ABNORMAL_LATENCY,)


@pytest.mark.parametrize("complete", [True, False])
@pytest.mark.parametrize(
    ("age_ns", "allowed"),
    [(-1, False), (0, True), (4_999_999_999, True), (5_000_000_000, True), (5_000_000_001, False)],
)
def test_unjudged_book_requires_its_own_fresh_depth_with_lower_bound_controls(
    complete: bool, age_ns: int, allowed: bool
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.gate_policy is not None
    assert policy.gate_policy.depth_snapshot_max_age_ns == 5_000_000_000
    approved_case((intent, inputs, limits, state, derived, policy))
    quality, feed = projected_quality(judged_utc_ns=inputs.now_utc_ns, book_judged=False)
    assert not quality.book_judged
    inputs = with_candidate_quality(inputs, quality, feed)
    market = inputs.markets[0]
    assert market.liquidity.top is not None
    bid, ask = market.liquidity.top.best_bid, market.liquidity.top.best_ask
    depth = depth_sample(
        market.symbol,
        inputs.now_utc_ns - age_ns,
        [(bid, D(10)), (bid - D(1), D(10))],
        [(ask, D(10)), (ask + D(1), D(10))],
        bids_whole=complete,
        asks_whole=complete,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert depth is not None
    assert depth.bid_complete is complete
    assert depth.ask_complete is complete
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"depth": depth})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.open is allowed
    if allowed:
        approved_case((intent, inputs, limits, state, derived, policy))
    else:
        assert RiskCode.MISSING_ORDER_BOOK in report.codes
        assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


def test_missing_external_depth_is_refused_by_the_gate_before_liquidity_sizing() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    quality, feed = projected_quality(judged_utc_ns=inputs.now_utc_ns, book_judged=False)
    inputs = with_candidate_quality(inputs, quality, feed)
    market = inputs.markets[0]
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"depth": None})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    # Both independent raw checks close: merely observing LIQUIDITY_UNKNOWN
    # without the unjudged-book MISSING_ORDER_BOOK would not detect M33.
    expected = (RiskCode.MISSING_ORDER_BOOK, RiskCode.LIQUIDITY_UNKNOWN)
    assert report.codes == expected
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == expected


@pytest.mark.parametrize("field", ["gate_policy", "guard_origin"])
def test_missing_gate_policy_or_origin_is_unknown_even_with_empty_supplied_codes(
    field: str,
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    policy = (
        replace(policy, gate_policy=None)
        if field == "gate_policy"
        else replace(policy, guard_origin=None)
    )
    assert policy.gate_codes == ()
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert not report.open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert answer.protection_approval is None


@pytest.mark.parametrize("field", ["one_way", "single_asset_ok"])
@pytest.mark.parametrize("value", [False, None])
def test_hedge_multiasset_and_unknown_modes_fail_closed(field: str, value: bool | None) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    account = inputs.accounts[0]
    account = account.model_copy(update={"modes": account.modes.model_copy(update={field: value})})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.codes == (RiskCode.ACCOUNT_MODE_UNSUPPORTED,)
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


@pytest.mark.parametrize("value", [True, None])
def test_api_trading_lock_or_unknown_lock_reports_exchange_degraded(value: bool | None) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    account = inputs.accounts[0]
    account = account.model_copy(
        update={"modes": account.modes.model_copy(update={"trading_locked": value})}
    )
    inputs = inputs.model_copy(update={"accounts": (account,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.codes == (RiskCode.EXCHANGE_DEGRADED,)


@pytest.mark.parametrize(
    ("source", "field", "bad", "code"),
    [
        ("global", "ai_available", False, RiskCode.AI_UNAVAILABLE),
        ("global", "db_ok", False, RiskCode.DB_CORRUPTION),
        ("global", "audit_ok", False, RiskCode.AUDIT_UNWRITABLE),
        ("global", "malformed_ai_response", True, RiskCode.MALFORMED_AI_RESPONSE),
        ("venue", "network_down", True, RiskCode.NETWORK_DOWN),
        ("venue", "exchange_degraded", True, RiskCode.EXCHANGE_DEGRADED),
        ("venue", "exchange_inconsistent", True, RiskCode.EXCHANGE_INCONSISTENT),
        ("venue", "clock_usable", False, RiskCode.CLOCK_SKEW),
        ("venue", "withdrawal_permission_detected", True, RiskCode.WITHDRAWAL_PERMISSION_DETECTED),
    ],
)
@pytest.mark.parametrize("unknown", [False, True])
def test_each_raw_operating_failure_and_unknown_has_its_specific_ntc(
    source: str, field: str, bad: bool, code: RiskCode, unknown: bool
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    value = None if unknown else bad
    if source == "global":
        inputs = inputs.model_copy(
            update={"operating": inputs.operating.model_copy(update={field: value})}
        )
    else:
        facts = inputs.venue_operating[0].model_copy(update={field: value})
        inputs = inputs.model_copy(update={"venue_operating": (facts,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert code in report.codes
    assert not report.open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert code in answer.verdict.reason_codes
    assert answer.approval is None


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (ReconciliationStatus.PENDING, RiskCode.RECONCILIATION_PENDING),
        (ReconciliationStatus.FAILED, RiskCode.RECONCILIATION_FAILED),
    ],
)
def test_raw_reconciliation_status_is_not_generic_calculation_failure(
    status: ReconciliationStatus, code: RiskCode
) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    facts = inputs.venue_operating[0].model_copy(update={"reconciliation": status})
    inputs = inputs.model_copy(update={"venue_operating": (facts,)})
    assert evaluate_gates(intent, inputs, limits, state, policy).codes == (code,)


def test_guard_missing_is_a_gate_refusal_with_no_entry_or_management_payload() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    policy = replace(policy, guard=None, guard_leverage=None)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    # Virtual source has no GUARD_UNAVAILABLE condition, but absent own virtual
    # facts still cannot become authority to enter; source-specific code is pinned
    # by the adopted GateReport rather than a live snapshot substituted here.
    assert not report.open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert answer.protection_approval is None

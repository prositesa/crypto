"""R10 family gate fixtures extend R9 coverage without changing its frozen examples."""

from decimal import Decimal

import pytest

from tests.unit.binance_market.rest_support import decoded
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.gate_support import approved_case
from tests.unit.risk.input_support import make_position
from tests.unit.risk.support import TRADE_ID, make_intent, make_limits
from trader.adapters.binance.parse_market_rest import parse_trading_schedule
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.market_models import SessionType
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import SessionSegment
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
NS_PER_MS = 1_000_000


@pytest.mark.parametrize("status", ["PRE_DELIVERING", "SETTLING", "PENDING_TRADING", "MYSTERY"])
def test_nontrading_and_unknown_status_block_entry_but_allow_close(status: str) -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    spec = inputs.instruments[0].model_copy(update={"status_raw": status})
    inputs = inputs.model_copy(update={"instruments": (spec,)})
    assert evaluate_gates(intent, inputs, limits, state, policy).codes == (
        RiskCode.SYMBOL_NOT_ACTIVE,
    )
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None
    account = inputs.accounts[0].model_copy(update={"positions": (make_position(),)})
    close_inputs = inputs.model_copy(update={"accounts": (account,)})
    close = make_intent(
        action="CLOSE",
        trade_ref=TRADE_ID,
        sizing=None,
        leverage_request=None,
        margin_type_pref=None,
        invalidation_price=None,
        protection=None,
        timeframe=None,
    )
    answer = evaluate(close, close_inputs, None, state, None, None)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.reason_codes == ()


def test_unknown_family_is_never_allowed_even_with_valid_prices_and_quality() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    spec = inputs.instruments[0].model_copy(update={"family": ContractFamily.UNKNOWN})
    inputs = inputs.model_copy(update={"instruments": (spec,)})
    assert (
        RiskCode.FAMILY_NOT_ALLOWED in evaluate_gates(intent, inputs, limits, state, policy).codes
    )
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


def test_known_family_must_also_be_in_the_explicit_allowed_set() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    approved_case((intent, inputs, limits, state, derived, policy))
    allowed = [
        family for family in limits.allowed_families if family is not inputs.instruments[0].family
    ]
    limits = make_limits({"risk.limits.allowed_families": allowed})
    assert evaluate_gates(intent, inputs, limits, state, policy).codes == (
        RiskCode.FAMILY_NOT_ALLOWED,
    )


@pytest.mark.parametrize("direction", [PositionDirection.LONG, PositionDirection.SHORT])
@pytest.mark.parametrize("control", ["NONE", "LONG", "SHORT", "UNRECOGNIZED"])
def test_position_control_is_directional_and_unknown_text_is_fail_closed(
    direction: PositionDirection, control: str
) -> None:
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), direction=direction
    )
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    spec = inputs.instruments[0].model_copy(update={"position_control_side": control})
    inputs = inputs.model_copy(update={"instruments": (spec,)})
    expected = control == "NONE" or (control in {"LONG", "SHORT"} and control != direction.value)
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.open is expected
    if expected:
        approved_case((intent, inputs, limits, state, derived, policy))
    else:
        assert report.codes == (RiskCode.SYMBOL_REDUCE_ONLY,)


@pytest.mark.parametrize("remaining_ms", [172_799_999, 172_800_000, 172_800_001])
def test_quarterly_delivery_cutoff_uses_injected_time_and_exact_boundary(remaining_ms: int) -> None:
    spec = family_spec("BTC", ContractFamily.QUARTERLY_DELIVERY)
    case = family_case(spec, price=D(100))
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    assert limits.min_time_to_delivery_s == 172800
    spec = spec.model_copy(update={"delivery_ms": inputs.now_utc_ns // NS_PER_MS + remaining_ms})
    inputs = inputs.model_copy(update={"instruments": (spec,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    allowed = remaining_ms > 172_800_000
    assert report.open is allowed
    if allowed:
        approved_case((intent, inputs, limits, state, derived, policy))
    else:
        assert report.codes == (RiskCode.DELIVERY_TOO_CLOSE,)


@pytest.mark.parametrize(
    "family", [ContractFamily.QUARTERLY_DELIVERY, ContractFamily.COIN_M_DELIVERY]
)
def test_no_funding_is_normal_for_delivery_contracts(family: ContractFamily) -> None:
    price = D(100_000) if family is ContractFamily.COIN_M_DELIVERY else D(100)
    case = family_case(family_spec("BTC", family), price=price)
    market = case[1].markets[0]
    assert market.mark is not None
    assert market.mark.funding_rate is None
    assert market.mark.next_funding_ms == 0
    assert case[-1].funding == ()
    approved_case(case)


def test_perpetual_missing_funding_is_not_confused_with_delivery_no_funding() -> None:
    case = family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    assert market.mark is not None
    market = market.model_copy(
        update={"mark": market.mark.model_copy(update={"funding_rate": None})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    assert RiskCode.CALC_FAILURE in evaluate_gates(intent, inputs, limits, state, policy).codes
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


def test_real_captured_saturday_schedule_blocks_a_trading_tradfi_contract() -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    spec, market = inputs.instruments[0], inputs.markets[0]
    assert spec.is_trading
    # The raw schedule body is captured; its explicit read timestamp is this
    # injected unit-fixture moment, not a host time or a hand-set CLOSED verdict.
    schedule = parse_trading_schedule(decoded("trading_schedule.json"), inputs.now_utc_ns).value
    current = schedule.state_at(spec.session_group, inputs.now_utc_ns // NS_PER_MS)
    assert current is not None
    assert current.is_no_trading
    segments = tuple(
        SessionSegment(
            group=item.group,
            session_type=item.session_type,
            start_ms=item.start_ms,
            end_ms=item.end_ms,
        )
        for item in schedule.sessions
        if item.group is spec.session_group
    )
    market = market.model_copy(
        update={"sessions": segments, "sessions_as_of_utc_ns": inputs.now_utc_ns}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.codes == (RiskCode.SESSION_CLOSED,)
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


@pytest.mark.parametrize("kind", ["absent", "empty", "gap", "overlap"])
def test_unknown_and_ambiguous_tradfi_sessions_are_closed(kind: str) -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    spec, market = inputs.instruments[0], inputs.markets[0]
    now = inputs.now_utc_ns // NS_PER_MS
    regular = SessionSegment(
        group=spec.session_group,
        session_type=SessionType.REGULAR,
        start_ms=now - 86_400_000,
        end_ms=now + 86_400_000,
    )
    sessions: tuple[SessionSegment, ...] | None
    if kind == "absent":
        sessions = None
    elif kind == "empty":
        sessions = ()
    elif kind == "gap":
        sessions = (regular.model_copy(update={"start_ms": now + 1}),)
    else:
        sessions = (regular.model_copy(update={"end_ms": now + 1000}), regular)
    market = market.model_copy(
        update={
            "sessions": sessions,
            "sessions_as_of_utc_ns": None if sessions is None else inputs.now_utc_ns,
        }
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    assert evaluate_gates(intent, inputs, limits, state, policy).codes == (RiskCode.SESSION_CLOSED,)
    assert evaluate(intent, inputs, limits, state, derived, policy).approval is None


@pytest.mark.parametrize("remaining_ms", [1_799_999, 1_800_000, 1_800_001])
def test_preclose_cutoff_has_a_real_open_session_positive_control(remaining_ms: int) -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    assert limits.tradfi_pre_close_cutoff_s == 1800
    spec, market = inputs.instruments[0], inputs.markets[0]
    now = inputs.now_utc_ns // NS_PER_MS
    close_ms = now + remaining_ms
    sessions = (
        SessionSegment(
            group=spec.session_group,
            session_type=SessionType.REGULAR,
            start_ms=now - 86_400_000,
            end_ms=close_ms,
        ),
        SessionSegment(
            group=spec.session_group,
            session_type=SessionType.NO_TRADING,
            start_ms=close_ms,
            end_ms=close_ms + 86_400_000,
        ),
    )
    market = market.model_copy(
        update={"sessions": sessions, "sessions_as_of_utc_ns": inputs.now_utc_ns}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    allowed = remaining_ms > 1_800_000
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.open is allowed
    if allowed:
        approved_case((intent, inputs, limits, state, derived, policy))
    else:
        assert report.codes == (RiskCode.SESSION_CLOSED,)


@pytest.mark.parametrize(
    ("kind", "expected_open"),
    [
        ("continuous", True),
        ("unknown_current", False),
        ("unknown_future", False),
        ("overlap_future", False),
        ("overlap_inside_long_current", False),
        ("overlap_after_horizon", True),
    ],
)
def test_tradfi_raw_gate_proves_unique_known_coverage_through_cutoff(
    kind: str, *, expected_open: bool
) -> None:
    case = family_case(family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL), price=D(100))
    approved_case(case)
    intent, inputs, limits, state, derived, policy = case
    spec, market = inputs.instruments[0], inputs.markets[0]
    now = inputs.now_utc_ns // NS_PER_MS
    horizon = now + limits.tradfi_pre_close_cutoff_s * 1000
    first = SessionSegment(
        group=spec.session_group,
        session_type=SessionType.UNKNOWN if kind == "unknown_current" else SessionType.REGULAR,
        start_ms=now - 86_400_000,
        end_ms=horizon + 10_000
        if kind in {"overlap_after_horizon", "overlap_inside_long_current"}
        else now + 900_000,
    )
    following = SessionSegment(
        group=spec.session_group,
        session_type=SessionType.UNKNOWN if kind == "unknown_future" else SessionType.REGULAR,
        start_ms=now + 900_000
        if kind == "overlap_inside_long_current"
        else horizon + 1
        if kind == "overlap_after_horizon"
        else first.end_ms - (1 if kind == "overlap_future" else 0),
        end_ms=horizon + 20_000
        if kind in {"overlap_after_horizon", "overlap_inside_long_current"}
        else horizon + 1,
    )
    market = market.model_copy(
        update={"sessions": (first, following), "sessions_as_of_utc_ns": inputs.now_utc_ns}
    )
    changed = inputs.model_copy(update={"markets": (market,)})
    report = evaluate_gates(intent, changed, limits, state, policy)
    assert report.open is expected_open
    if expected_open:
        approved_case((intent, changed, limits, state, derived, policy))
    else:
        assert report.codes == (RiskCode.SESSION_CLOSED,)
        assert evaluate(intent, changed, limits, state, derived, policy).approval is None

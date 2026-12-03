"""Genuine entry evidence, native quantity/margin oracles and no invented cash hold."""

import hashlib
import json
from dataclasses import replace
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from typing import Any, Final, cast

import pytest

from tests.unit.risk.engine_support import management_case, mapped_inputs
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec, flat_table
from tests.unit.risk.input_support import (
    make_account,
    make_fees,
    make_liquidity,
    make_mark,
    make_market,
    make_okx_spec,
    make_pool,
    make_position,
    make_top,
    make_venue_operating,
)
from tests.unit.risk.support import TRADE_ID
from trader.risk.reservations import reservation_spec_from_context
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import GlobalSteps, GuardFacts, VenueSteps, decode, encode
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import BracketBasis, CanarySource, GuardLeverageBound, PoolBalance
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_money import MONEY_QUANTUM, cost_to_open
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, RiskCheckRecord, content_hash
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import ReservationInputError, ReservationSpec
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import VenueId, venue_of

D = Decimal
_RELEASE: Final = "d" * 64  # Synthetic explicit reference; no measured release is asserted.
_OTHER: Final = "e" * 64
_ID: Final = "rsv-factory-positive"
_NOTIONAL: Final = D(100)


def _case(
    *,
    unit: str = "base",
    direction: PositionDirection = PositionDirection.LONG,
    notional: Decimal = _NOTIONAL,
) -> FamilyCase:
    if unit == "linear-contract":
        case = _okx_case()
    else:
        family = (
            ContractFamily.COIN_M_PERPETUAL
            if unit == "inverse"
            else ContractFamily.CRYPTO_PERPETUAL
        )
        case = family_case(
            family_spec("BTC", family),
            price=D(100_000) if unit == "inverse" else D(100),
            direction=direction,
            notional=notional,
        )
    return (*case[:5], replace(case[5], reservation_id=_ID))


def _okx_case(*, domain_active: bool = True) -> FamilyCase:
    """A modeled 10,000USDT OKX account, retaining captured CV/filter economics.

    Domain-active TRADING is an explicit model assumption, not captured adapter
    ingestion approval: the real row says live, which the current domain does not
    normalize. The separate raw-live control retains that actual refusal.
    """
    base = family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))
    captured = make_okx_spec()
    assert captured.status_raw == "live"
    spec = make_okx_spec(status_raw="TRADING") if domain_active else captured
    assert spec.contract_value == D(".01")
    pool = make_pool(venue=spec.venue)
    account = make_account(venue_id=VenueId.OKX, pools=(pool,))
    market = make_market(
        spec.symbol,
        spec.venue,
        mark=make_mark(mark_price=D(100), index_price=D(100), funding_rate=D(0)),
        last_price=D(100),
        liquidity=make_liquidity(spec.symbol, top=make_top(best_bid=D(100), best_ask=D("100.1"))),
    )
    fee = make_fees(spec.symbol, spec.venue).model_copy(
        update={"maker_rate": D(0), "taker_rate": D(0)}
    )
    table = flat_table(spec).model_copy(update={"basis": BracketBasis.QUANTITY})
    inputs = mapped_inputs(
        base[1].model_copy(
            update={
                "accounts": (account,),
                "instruments": (spec,),
                "markets": (market,),
                "fees": (fee,),
                "brackets": (table,),
                "venue_operating": (make_venue_operating(venue_id=VenueId.OKX),),
            }
        )
    ).canonical_snapshot()
    intent = TradeIntent.model_validate(
        {
            **base[0].model_dump(mode="json"),
            "symbol": spec.symbol,
            "venue": spec.venue,
        }
    )
    derived = replace(base[4], instruments=(replace(base[4].instruments[0], key=spec.key),))
    ceiling = base[5].ceiling
    assert ceiling is not None
    assert VenueId.OKX in ceiling.f_v
    working = base[3].working
    guard, origin = paper_guard_snapshot(
        PaperAccount(
            book=RiskBook.PAPER,
            as_of_ns=inputs.now_utc_ns,
            facts_seq=1,
            venues=(
                PaperVenueAccount(
                    venue=VenueId.OKX,
                    pools=(
                        PaperPool(
                            pool_id=f"{spec.venue.value}:USDT",
                            wallet_balance=pool.wallet_balance,
                            margin_balance=pool.margin_balance,
                            usd_price=D(1),
                        ),
                    ),
                    positions=(),
                    pending_entries=(),
                    day_start_equity_usd=D(10_000),
                    hwm_nav=D(1),
                    nav_units=D(10_000),
                    reference_capital_usd=D(10_000),
                    fast_realized_pnl_usd=D(0),
                    realized_day_pnl_usd=D(0),
                    total_hwm_nav=D(1),
                ),
            ),
        ),
        ceiling,
        PaperSteps(
            venues={
                VenueId.OKX: VenueSteps(
                    risk_per_trade=working.risk_per_trade,
                    daily_loss=working.daily_loss,
                    drawdown=working.drawdown,
                    last_up_ns=None,
                )
            },
            fast=GlobalSteps(fast=D(".02"), last_up_ns=None),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    state = RiskState.start(
        book=RiskBook.PAPER,
        scope=RiskScope.of_venue(VenueId.OKX),
        equity=D(10_000),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    policy = replace(
        base[5],
        guard=guard,
        guard_origin=origin,
        funding=(
            base[5].funding[0].model_copy(update={"symbol": spec.symbol, "venue": spec.venue}),
        ),
        guard_leverage=GuardLeverageBound(
            symbol=spec.symbol,
            venue=spec.venue,
            # The modeled OKX bound includes its original ceiling closing fee,
            # unlike the Binance fixture: risk_evaluate._fence_leverage requires it.
            m_eff=max(
                ceiling.m_min,
                table.tiers[0].maint_margin_ratio + ceiling.f_v[VenueId.OKX],
            ),
            max_leverage=50,
            bracket_sha256=canonical_sha256(table.model_dump()),
            as_of_utc_ns=inputs.now_utc_ns,
        ),
        venue_terms=VenueMarginTerms(taker_fee_rate=fee.taker_rate, extra_margin=D(0)),
    )
    return intent, inputs, base[2], state, derived, policy


def _bundle(case: FamilyCase) -> tuple[DecisionContextV2, GateAnswer]:
    answer = evaluate(*case)
    if answer.approval is not None:
        assert verify_approval(*case, answer)
    legacy_guard = case[5].guard
    assert legacy_guard is None or isinstance(legacy_guard, GuardFacts)
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=legacy_guard,
        expected_answer=answer,
        release_sha256=_RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    return context, answer


def _produce(context: DecisionContextV2) -> ReservationSpec:
    return reservation_spec_from_context(
        context.to_bytes(),
        expected_context_hash=context.context_hash,
        expected_release_sha256=_RELEASE,
        expected_record_bytes=context.cited_record().to_json().encode("ascii"),
    )


def _ceil_money(value: Fraction) -> Fraction:
    quantum = Fraction(MONEY_QUANTUM)
    ratio = value / quantum
    units = -(-ratio.numerator // ratio.denominator)
    return units * quantum


@pytest.mark.parametrize("unit", ["base", "inverse", "linear-contract"])
def test_genuine_family_units_keep_native_quantity_and_independent_initial_margin(
    unit: str,
) -> None:
    case = _case(unit=unit)
    context, answer = _bundle(case)
    approval = answer.approval
    assert approval is not None, answer.verdict.reason_codes
    assert approval.entry_price is not None
    source = case[1].instrument(approval.key)
    assert source is not None
    q, price = Fraction(approval.quantity), Fraction(approval.entry_price)
    numerator = q * price
    if unit == "inverse":
        assert source.quantity_unit is QuantityUnit.CONTRACT_INVERSE
        assert source.contract_size is not None
        numerator = q * Fraction(source.contract_size) / price
    elif unit == "linear-contract":
        assert source.quantity_unit is QuantityUnit.CONTRACT_LINEAR
        assert source.contract_value == D(".01")
        numerator *= Fraction(source.contract_value)
    expected_margin = _ceil_money(numerator / approval.target_leverage)
    spec = _produce(context)
    original = spec.original
    assert Fraction(original.margin) == expected_margin
    assert original.quantity == approval.quantity
    assert original.reservation_id == _ID == answer.verdict.reservation_id
    assert original.intent_id == case[0].intent_id
    assert original.book is case[0].book
    assert original.key == approval.key == case[0].instrument_key
    assert original.trade_ref is None
    assert original.direction is PositionDirection.LONG
    assert original.entry_price == approval.entry_price
    assert approval.provenance is not None
    assert original.stop_price == approval.provenance.declared_stop
    assert original.margin_asset == source.margin_asset == approval.margin_asset
    assert original.valid_until_utc_ns == approval.valid_until_utc_ns
    assert original.valid_until_utc_ns == case[1].now_utc_ns + case[5].verdict_max_age_ns
    assert not original.dispatched
    assert spec.scope == RiskScope.of_venue(venue_of(source.venue))
    if unit == "linear-contract":
        assert original.quantity == D(100)  # 100 contracts, not one BTC base unit
        assert Fraction(original.margin) != _ceil_money(q * price / approval.target_leverage)


def test_genuine_short_uses_positive_initial_margin_not_a_different_opening_cash_cost() -> None:
    case = _case(direction=PositionDirection.SHORT)
    context, answer = _bundle(case)
    approval = answer.approval
    assert approval is not None
    original = _produce(context).original
    assert original.direction is PositionDirection.SHORT
    assert approval.entry_price is not None
    expected = _ceil_money(
        Fraction(approval.quantity) * Fraction(approval.entry_price) / approval.target_leverage
    )
    assert Fraction(original.margin) == expected
    source = case[1].instrument(approval.key)
    market = case[1].market(approval.key)
    assert source is not None
    assert market is not None
    assert market.mark is not None
    assert market.last_price is not None
    opening = cost_to_open(
        approval.order_kind,
        PositionDirection.SHORT,
        model=source.margin_model,
        quantity=approval.quantity,
        order_price=approval.entry_price,
        last_price=market.last_price,
        mark_price=market.mark.mark_price,
        leverage=approval.target_leverage,
        contract_size=None,
    )
    assert opening > original.margin  # different semantics, not proof of a joint cash-cap defect


def test_clipped_entry_reserves_actual_approved_quantity_not_the_requested_size() -> None:
    from tests.unit.risk.support import make_limits  # noqa: PLC0415 -- This scenario owns its limits.
    from trader_domain.risk_limits import LIMIT_FAMILIES, family_key  # noqa: PLC0415 -- Consistent family caps.

    base = _case(notional=D(3000))
    limits = make_limits(
        {
            "risk.limits.max_leverage": 5,
            **{family_key(family, "max_leverage"): 5 for family in LIMIT_FAMILIES},
        }
    )
    case: FamilyCase = (base[0], base[1], limits, base[3], base[4], base[5])
    context, answer = _bundle(case)
    assert answer.verdict.decision is VerdictDecision.APPROVED_CLIPPED
    assert answer.approval is not None
    assert answer.verdict.binding_constraint is RiskCode.LIMIT_STRESS_LOSS
    assert answer.approval.target_margin_type is MarginType.ISOLATED
    family = next(row for row in case[2].families if row.family is ContractFamily.CRYPTO_PERPETUAL)
    assert answer.approval.target_leverage == family.max_leverage == 5
    assert case[1].fees[0].taker_rate == 0
    legacy_pool = case[1].accounts[0].pools[0]
    assert isinstance(legacy_pool, PoolBalance)
    equity = Fraction(legacy_pool.wallet_balance)
    stress_budget = equity * Fraction(case[2].max_position_stress_fraction)
    move = Fraction(case[4].stress_moves[("BTC", PositionDirection.LONG)])
    # ISOLATED stress is min(N*move,N/L), with this genuine fixture's zero closing fee.
    assert case[0].entry_price is not None
    price = Fraction(case[0].entry_price)
    per_unit_stress = price * min(move, Fraction(1, family.max_leverage))
    expected_quantity = stress_budget / per_unit_stress
    assert expected_quantity == 15  # below the requested 3000/100 = 30, without changing a cap
    original = _produce(context).original
    assert Fraction(original.quantity) == Fraction(answer.approval.quantity) == expected_quantity
    assert Fraction(original.margin) == _ceil_money(expected_quantity * price / family.max_leverage)


def test_original_market_uses_the_real_protective_limit_worst_entry() -> None:
    case = _case()
    intent = TradeIntent.model_validate(
        {
            **case[0].model_dump(mode="json"),
            "order_kind": "MARKET",
            "entry_price": None,
            "time_in_force": None,
        }
    )
    changed = (intent, *case[1:])
    context, answer = _bundle(changed)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert intent.entry_price is None
    assert answer.approval.order_kind.value == "LIMIT"
    assert answer.approval.entry_price == D("100.2")
    assert _produce(context).original.entry_price == D("100.2")


def test_raw_declared_stop_survives_a_genuinely_tighter_attached_tick_stop() -> None:
    case = _case()
    data = case[0].model_dump(mode="json")
    data["protection"]["stop"]["trigger_price"] = "99.001"
    intent = TradeIntent.model_validate(data)
    context, answer = _bundle((intent, *case[1:]))
    assert answer.approval is not None
    assert answer.approval.stop.trigger_price == D("99.01")
    assert _produce(context).original.stop_price == D("99.001")


def test_real_add_keeps_its_trade_and_only_the_increment_not_the_held_wallet() -> None:
    held = make_position(
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
    )
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        notional=D(200),
        positions=(held,),
    )
    intent = TradeIntent.model_validate(
        {
            **case[0].model_dump(mode="json"),
            "action": "ADD",
            "trade_ref": TRADE_ID,
            "leg": 1,
        }
    )
    context, answer = _bundle((intent, *case[1:5], replace(case[5], reservation_id=_ID)))
    assert answer.approval is not None
    original = _produce(context).original
    assert original.trade_ref == held.trade_ref == TRADE_ID
    assert original.quantity == D(1)
    assert original.margin == D(100)
    assert original.quantity != held.quantity + answer.approval.quantity


def test_contract_conversion_and_margin_are_independent_of_hostile_decimal_context() -> None:
    context, answer = _bundle(_case(unit="linear-contract"))
    assert answer.approval is not None
    assert answer.approval.entry_price is not None
    independent_margin = _ceil_money(
        Fraction(answer.approval.quantity)
        * Fraction(".01")
        * Fraction(answer.approval.entry_price)
        / answer.approval.target_leverage
    )
    expected = _produce(context)
    data = context.to_bytes()
    record = context.cited_record().to_json().encode("ascii")
    context_hash = context.context_hash
    hostile = Context(prec=2, Emin=-1, Emax=1)
    for signal in hostile.traps:
        hostile.traps[signal] = True
    with localcontext(hostile):
        actual = reservation_spec_from_context(
            data,
            expected_context_hash=context_hash,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=record,
        )
    assert actual == expected
    assert actual.original.quantity == D(100)
    assert Fraction(actual.original.margin) == independent_margin


def test_actual_captured_okx_raw_live_remains_refused_without_status_normalization() -> None:
    case = _okx_case(domain_active=False)
    case = (*case[:5], replace(case[5], reservation_id=_ID))
    assert case[1].instruments[0].status_raw == "live"
    assert not case[1].instruments[0].is_trading
    context, answer = _bundle(case)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.SYMBOL_NOT_ACTIVE,)
    assert answer.approval is None
    with pytest.raises(ReservationInputError, match="admitted ENTRY"):
        _produce(context)


def test_genuine_default_none_id_cannot_be_replaced_by_a_factory_fallback() -> None:
    case = _case()
    context, answer = _bundle((*case[:5], replace(case[5], reservation_id=None)))
    assert answer.approval is not None
    assert answer.approval.reservation_id is None
    with pytest.raises(ReservationInputError, match="fixed reservation ID"):
        _produce(context)


@pytest.mark.parametrize("kind", ["dry", "rejected", "protection"])
def test_non_entry_answers_never_create_a_reservation(kind: str) -> None:
    case = management_case() if kind == "protection" else _case()
    if kind == "dry":
        case = (*case[:5], replace(case[5], dry_run=True))
    elif kind == "rejected":
        case = (*case[:5], replace(case[5], guard=None))
    context, answer = _bundle(case)
    assert answer.approval is None
    if kind == "protection":
        assert answer.protection_approval is not None
        assert answer.verdict.decision is VerdictDecision.APPROVED
        assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    elif kind == "dry":
        assert answer.verdict.dry_run
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
    with pytest.raises(ReservationInputError, match="admitted ENTRY"):
        _produce(context)


@pytest.mark.parametrize("anchor", ["hash", "release", "record"])
def test_wrong_external_anchors_are_not_defaulted_or_substituted(anchor: str) -> None:
    context, answer = _bundle(_case())
    assert answer.approval is not None
    record = context.cited_record()
    if anchor == "record":
        record = record.model_copy(update={"at_utc_ns": record.at_utc_ns + 1}).sealed()
        record.verify()
    with pytest.raises(ValueError, match="external"):
        reservation_spec_from_context(
            context.to_bytes(),
            expected_context_hash=_OTHER if anchor == "hash" else context.context_hash,
            expected_release_sha256=_OTHER if anchor == "release" else _RELEASE,
            expected_record_bytes=record.to_json().encode("ascii"),
        )


def test_changed_original_supplier_cannot_be_hidden_by_a_resealed_context() -> None:
    context, answer = _bundle(_case())
    assert answer.approval is not None
    record = context.cited_record().to_json().encode("ascii")
    document: dict[str, Any] = json.loads(context.to_bytes())
    payload = document["payload"]
    guard = decode(GuardFacts, payload["original_guard_wire"].encode("ascii"))
    payload["original_guard_wire"] = encode(replace(guard, as_of_ns=guard.as_of_ns - 1)).decode(
        "ascii"
    )
    new_hash = content_hash(payload)
    document["context_hash"] = new_hash
    with pytest.raises(ValueError, match="evidence binding"):
        reservation_spec_from_context(
            canonical_bytes(document),
            expected_context_hash=new_hash,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=record,
        )


@pytest.mark.parametrize(
    "missing", ["expected_context_hash", "expected_release_sha256", "expected_record_bytes"]
)
def test_all_three_factory_anchor_keywords_are_individually_mandatory(missing: str) -> None:
    context, _ = _bundle(_case())
    supplied: dict[str, Any] = {
        "expected_context_hash": context.context_hash,
        "expected_release_sha256": _RELEASE,
        "expected_record_bytes": context.cited_record().to_json().encode("ascii"),
    }
    supplied.pop(missing)
    with pytest.raises(TypeError):
        reservation_spec_from_context(context.to_bytes(), **supplied)


def test_factory_rejects_mutable_context_buffers_and_never_changes_the_evidence() -> None:
    context, answer = _bundle(_case())
    assert answer.approval is not None
    data = context.to_bytes()
    digest = hashlib.sha256(data).hexdigest()
    record = context.cited_record().to_json().encode("ascii")
    RiskCheckRecord.from_json(record).verify()
    with pytest.raises(ReservationInputError, match="canonical context bytes"):
        reservation_spec_from_context(
            # Intentional invalid input: cast preserves the runtime bytearray.
            cast("bytes", bytearray(data)),
            expected_context_hash=context.context_hash,
            expected_release_sha256=_RELEASE,
            expected_record_bytes=record,
        )
    _produce(context)
    assert hashlib.sha256(context.to_bytes()).hexdigest() == digest

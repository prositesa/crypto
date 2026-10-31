"""Actual anchored entries and independent native cash-budget oracles; no fence claim."""

import json
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.risk.engine_support import management_case
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_fees, make_pool
from tests.unit.risk.test_reservation_factory import _case
from trader.risk.cash import (
    OpeningCashRequirement,
    PayingPool,
    opening_cash_requirement_from_context,
    rederived_native_amount,
)
from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import OrderKind, RiskBook, TradeIntent
from trader_domain.risk_money import MONEY_QUANTUM
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, canonical_json, plain_object
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import ReservationSpec
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval

D = Decimal
_RELEASE: Final = "a" * 64  # Explicit synthetic reference, not release authentication.
_FEE: Final = D(".0005")


def _fees(case: FamilyCase, *, rate: Decimal = _FEE) -> FamilyCase:
    rows = tuple(
        make_fees(spec.symbol, spec.venue).model_copy(update={"taker_rate": rate})
        for spec in case[1].instruments
    )
    inputs = RiskInputs.model_validate(
        plain_object(case[1].model_copy(update={"fees": rows}))
    ).canonical_snapshot()
    terms = case[5].venue_terms
    policy = replace(
        case[5],
        venue_terms=None
        if terms is None
        else terms.model_copy(update={"taker_fee_rate": max(D(0), rate)}),
    )
    return case[0], inputs, *case[2:5], policy


def _anchors(
    case: FamilyCase, release: str = _RELEASE
) -> tuple[DecisionContextV2, GateAnswer, dict[str, Any]]:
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
        release_sha256=release,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    return (
        context,
        answer,
        {
            "expected_context_hash": context.context_hash,
            "expected_release_sha256": release,
            "expected_record_bytes": context.cited_record().to_json().encode("ascii"),
        },
    )


def _produce(
    case: FamilyCase, release: str = _RELEASE
) -> tuple[OpeningCashRequirement, GateAnswer]:
    context, answer, anchors = _anchors(case, release)
    return opening_cash_requirement_from_context(context.to_bytes(), **anchors), answer


def _up(value: Fraction) -> Fraction:
    ratio = value / Fraction(MONEY_QUANTUM)
    return -(-ratio.numerator // ratio.denominator) * Fraction(MONEY_QUANTUM)


def _oracles(case: FamilyCase, answer: GateAnswer) -> tuple[Fraction, Fraction, Fraction]:
    approval = answer.approval
    assert approval is not None
    assert approval.entry_price is not None
    spec = case[1].instrument(approval.key)
    market, fee = case[1].market(approval.key), case[1].fee_rates(approval.key)
    assert spec is not None
    assert market is not None
    assert market.mark is not None
    assert fee is not None
    q, p = Fraction(approval.quantity), Fraction(approval.entry_price)
    mark = Fraction(market.mark.mark_price)
    rate = max(Fraction(0), Fraction(fee.taker_rate))
    long = approval.side.value == "BUY"
    index = (
        Fraction(market.mark.index_price)
        if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
        else Fraction(1)
    )
    if spec.quantity_unit is QuantityUnit.CONTRACT_LINEAR:
        assert spec.contract_value is not None
        per = Fraction(spec.contract_value) * p
        return q * _up(per * (1 + rate)), q * per * (1 + rate), index
    assert market.last_price is not None
    last = Fraction(market.last_price)
    # E retains the ORIGINAL MARKET kind, whereas V uses the approved worst P.
    assumed_e = last * Fraction(2003, 2000) if case[0].order_kind is OrderKind.MARKET else p
    if not long and case[0].order_kind is OrderKind.LIMIT:
        assumed_e = max(assumed_e, mark, last * Fraction(2003, 2000))
    assumed_v = p if long else max(p, mark, last * Fraction(2003, 2000))
    filled_e = assumed_e if case[0].order_kind is OrderKind.MARKET else p
    sign = 1 if long else -1
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        assert spec.contract_size is not None
        face = Fraction(spec.contract_size)
        unit_loss = max(Fraction(0), -sign * face * (1 / filled_e - 1 / mark))
        e = q * _up(index * _up(face / min(assumed_e, mark) + unit_loss) + rate * face)
        v = (
            index
            * _up(
                q * face / min(assumed_v, mark)
                + q * face * max(Fraction(0), -sign * (1 / p - 1 / mark))
            )
            + rate * q * face
        )
    else:
        e = q * _up(_up(assumed_e + max(Fraction(0), -sign * (mark - filled_e))) + rate * assumed_e)
        v = _up(q * assumed_v + q * max(Fraction(0), -sign * (mark - p))) + rate * q * assumed_v
    return e, v, index


@pytest.mark.parametrize(
    ("unit", "direction"),
    [
        ("base", PositionDirection.LONG),
        ("base", PositionDirection.SHORT),
        ("inverse", PositionDirection.LONG),
        ("inverse", PositionDirection.SHORT),
        ("linear-contract", PositionDirection.LONG),
    ],
)
def test_real_verified_families_keep_native_margin_and_exact_cash_oracles(
    unit: str, direction: PositionDirection
) -> None:
    # The reused OKX fixture explicitly models domain-active TRADING; its captured
    # CV=.01/filter economics remain real, not adapter/authentication acceptance.
    case = _fees(_case(unit=unit, direction=direction))
    requirement, answer = _produce(case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert requirement.reservation_spec.original.direction is direction
    e, v, index = _oracles(case, answer)
    assert requirement.e_usd == e
    assert requirement.v_usd == v
    assert Fraction(requirement.collateral_usd_price) == index
    assert Fraction(requirement.native_amount) == _up(max(e, v) / index)
    assert requirement.reservation_spec.original.quantity == answer.approval.quantity
    assert requirement.reservation_spec.original.margin <= requirement.native_amount
    assert requirement.paying_pool.asset == answer.approval.margin_asset
    assert requirement.paying_pool.segment is answer.approval.venue


def _boundary(
    coin: str,
    available: Decimal,
    other_price: Decimal | None = None,
    *,
    entry: tuple[Decimal, Decimal] = (D(100), D(500)),
) -> FamilyCase:
    """``coin`` entered at ``entry`` (price, notional) on a read listing the other coin too."""
    other = "ETH" if coin == "BTC" else "BTC"
    case = family_case(
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL),
        price=entry[0],
        notional=entry[1],
        extra_specs=(family_spec(other, ContractFamily.CRYPTO_PERPETUAL),),
        prices={other: D(100) if other_price is None else other_price},
        pools=(make_pool(available_balance=available),),
    )
    intent = TradeIntent.model_validate(
        {
            **plain_object(case[0]),
            "strategy_version_id": f"brk_vol@v1.2#{1 if coin == 'BTC' else 2:08x}",
        }
    )
    return _fees((intent, *case[1:5], replace(case[5], reservation_id=f"cash-{coin}")))


@pytest.mark.parametrize(
    ("available", "quantity", "sum_cash"), [("750", "2.498", "750.1749"), ("1000.5", "5", "1000.5")]
)
def test_requirements_expose_actual_two_entry_budget_without_claiming_a_fence(
    available: str, quantity: str, sum_cash: str
) -> None:
    first, first_answer = _produce(_boundary("BTC", D(available)))
    assert first_answer.approval is not None
    assert first_answer.approval.quantity == D(5)
    second_case = _boundary("ETH", D(available))
    inputs = RiskInputs.model_validate(
        plain_object(
            second_case[1].model_copy(
                update={
                    "reservations": (first.reservation_spec.original,),
                }
            )
        )
    ).canonical_snapshot()
    second, answer = _produce((second_case[0], inputs, *second_case[2:]))
    assert answer.approval is not None
    assert answer.approval.quantity == D(quantity)
    assert second_case[5].guard is not None
    assert second_case[5].guard.open_count == 0
    assert first.reservation_spec.original.margin == D(500)
    assert first.e_usd == first.v_usd == Fraction(2001, 4)
    assert Fraction(first.native_amount) + Fraction(second.native_amount) == Fraction(D(sum_cash))
    assert Fraction(first.reservation_spec.original.margin) + second.e_usd <= Fraction(D(available))
    if available == "750":
        assert Fraction(first.native_amount) + Fraction(second.native_amount) > Fraction(
            D(available)
        )
    # These are leverage-one admission budgets on explicitly modeled raw A.
    # Neither this test nor the producer installs an atomic cash admission fence.


def test_original_market_and_approved_limit_keep_distinct_e_and_v() -> None:
    case = _fees(_case())
    intent = TradeIntent.model_validate(
        {
            **plain_object(case[0]),
            "order_kind": "MARKET",
            "entry_price": None,
            "time_in_force": None,
        }
    )
    case = intent, *case[1:]
    requirement, answer = _produce(case)
    assert answer.approval is not None
    assert answer.approval.order_kind is OrderKind.LIMIT
    assert answer.approval.entry_price == D("100.2")
    e, v, index = _oracles(case, answer)
    assert requirement.e_usd == e
    assert requirement.v_usd == v
    assert e != v
    assert Fraction(requirement.native_amount) == _up(max(e, v) / index)


def test_raw_rebates_stay_in_projection_without_cash_credit() -> None:
    zero, _ = _produce(_fees(_case(), rate=D(0)))
    rebate, _ = _produce(_fees(_case(), rate=D("-.0001")))
    assert (rebate.e_usd, rebate.v_usd, rebate.native_amount) == (
        zero.e_usd,
        zero.v_usd,
        zero.native_amount,
    )
    raw = json.loads(rebate.financial_projection)
    assert raw["fees"][0]["taker_rate"] == "-0.0001"
    assert rebate.financial_projection != zero.financial_projection


def test_projection_preserves_all_six_original_arrays_terms_release_and_timestamps() -> None:
    case = _fees(_case())
    requirement, _ = _produce(case)
    context = DecisionContextV2.from_bytes(
        requirement.context_bytes, expected_context_hash=requirement.expected_context_hash
    )
    raw = case[1].model_dump(exclude_computed_fields=True, warnings="error")
    expected = {
        key: raw[key]
        for key in ("accounts", "instruments", "markets", "fees", "brackets", "coin_mappings")
    }
    expected.update(
        book_terms=context.payload.decision.policy.book_terms.model_dump(), release_sha256=_RELEASE
    )
    assert requirement.financial_projection == canonical_json(expected).encode("ascii")
    assert set(json.loads(requirement.financial_projection)) == set(expected)
    fee = case[1].fees[0]
    changed = case[1].model_copy(
        update={"fees": (fee.model_copy(update={"as_of_utc_ns": fee.as_of_utc_ns - 1}),)}
    )
    next_requirement, _ = _produce((case[0], changed.canonical_snapshot(), *case[2:]))
    assert next_requirement.financial_projection != requirement.financial_projection


def test_public_factory_is_independent_of_hostile_decimal_context() -> None:
    context, answer, anchors = _anchors(_fees(_case(unit="inverse")))
    assert answer.approval is not None
    data = context.to_bytes()
    baseline = opening_cash_requirement_from_context(data, **anchors)
    hostile = Context(prec=2, Emin=-2, Emax=2)
    for signal in hostile.traps:
        hostile.traps[signal] = True
    with localcontext(hostile):
        actual = opening_cash_requirement_from_context(data, **anchors)
    assert actual == baseline


@pytest.mark.parametrize(
    "anchor", ["expected_context_hash", "expected_release_sha256", "expected_record_bytes"]
)
def test_each_external_anchor_is_mandatory_and_not_replaced_by_context(anchor: str) -> None:
    context, _, anchors = _anchors(_fees(_case()))
    wrong = dict(anchors)
    wrong[anchor] = b"{}" if anchor == "expected_record_bytes" else "b" * 64
    with pytest.raises(ValueError, match=r"reference|validation"):
        opening_cash_requirement_from_context(context.to_bytes(), **wrong)
    del anchors[anchor]
    with pytest.raises(TypeError):
        opening_cash_requirement_from_context(context.to_bytes(), **anchors)


@pytest.mark.parametrize(
    "field",
    [
        "e_usd",
        "v_usd",
        "native_amount",
        "collateral_usd_price",
        "financial_projection",
        "reservation_spec",
        "paying_pool",
    ],
)
def test_requirement_rejects_tampered_derived_values_and_nested_identity(field: str) -> None:
    requirement, _ = _produce(_fees(_case()))
    changed: Any
    if field in {"e_usd", "v_usd"}:
        changed = Fraction(0)
    elif field in {"native_amount", "collateral_usd_price"}:
        changed = D(2) if field == "collateral_usd_price" else D(1)
    elif field == "financial_projection":
        changed = b"{}"
    elif field == "reservation_spec":
        spec = requirement.reservation_spec
        changed = replace(spec, original=spec.original.model_copy(update={"margin": D(1)}))
    else:
        changed = replace(requirement.paying_pool, asset="BTC")
    with pytest.raises(ValueError, match="stored originals"):
        replace(requirement, **{field: changed})
    with pytest.raises(FrozenInstanceError):
        requirement.native_amount = D(0)  # type: ignore[misc]


@pytest.mark.parametrize(
    "field", ["e_usd", "v_usd", "native_amount", "context_bytes", "expected_context_hash"]
)
def test_strict_value_types_are_not_coerced(field: str) -> None:
    requirement, _ = _produce(_fees(_case()))
    invalid: Any = True
    with pytest.raises(ValueError, match=r"exact|canonical"):
        replace(requirement, **{field: invalid})


def test_dry_or_unbound_entry_cannot_produce_cash_requirement() -> None:
    case = _fees(_case())
    for policy in (replace(case[5], dry_run=True), replace(case[5], reservation_id=None)):
        context, answer, anchors = _anchors((*case[:5], policy))
        if policy.dry_run:
            assert answer.verdict.dry_run
            assert answer.approval is None
        else:
            assert answer.approval is not None
            assert answer.approval.reservation_id is None
        with pytest.raises(ValueError, match=r"admitted ENTRY|fixed reservation ID"):
            opening_cash_requirement_from_context(context.to_bytes(), **anchors)


def test_paying_pool_rejects_enum_strings_instead_of_coercing_them() -> None:
    requirement, _ = _produce(_fees(_case()))
    values = requirement.paying_pool
    with pytest.raises(ValueError, match="exact paying-pool"):
        PayingPool(values.book, values.venue.value, values.segment, values.asset)  # type: ignore[arg-type]


@pytest.mark.parametrize("kind", ["rejected", "protection"])
def test_actual_refusal_and_protection_are_not_entry_cash(kind: str) -> None:
    case = management_case() if kind == "protection" else _fees(_case())
    if kind == "rejected":
        case = *case[:5], replace(case[5], guard=None)
    context, answer, anchors = _anchors(case)
    assert answer.approval is None
    if kind == "protection":
        assert answer.protection_approval is not None
        assert answer.verdict.decision is VerdictDecision.APPROVED
        assert verify_approval(*case, answer)
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
    with pytest.raises(ValueError, match="admitted ENTRY"):
        opening_cash_requirement_from_context(context.to_bytes(), **anchors)


@pytest.mark.parametrize("construction", ["direct", "replace"])
def test_checked_dto_detaches_caller_fraction_and_nested_spec(construction: str) -> None:
    original, _ = _produce(_fees(_case()))
    caller_fraction = Fraction(original.e_usd.numerator, original.e_usd.denominator)
    caller_spec = ReservationSpec(
        original.reservation_spec.original.model_copy(), original.reservation_spec.scope
    )
    values: dict[str, Any] = {
        field.name: getattr(original, field.name) for field in fields(original)
    }
    values.update(e_usd=caller_fraction, reservation_spec=caller_spec)
    checked = (
        OpeningCashRequirement(**values)
        if construction == "direct"
        else replace(original, e_usd=caller_fraction, reservation_spec=caller_spec)
    )
    expected_e, expected_margin = original.e_usd, original.reservation_spec.original.margin
    object.__setattr__(caller_fraction, "_numerator", 0)
    object.__setattr__(caller_fraction, "_denominator", 1)
    object.__setattr__(caller_spec.original, "margin", D(1))
    assert caller_fraction == 0
    assert caller_spec.original.margin == D(1)
    assert checked.e_usd == expected_e
    assert checked.reservation_spec.original.margin == expected_margin
    assert original.e_usd == expected_e
    assert original.reservation_spec.original.margin == expected_margin
    assert checked.reservation_spec is not caller_spec
    assert checked.reservation_spec.original is not caller_spec.original


# R11 F1: a retained hold derived again at a later decision's financial epoch.
def _market_kind(case: FamilyCase) -> FamilyCase:
    """The same entry sent as MARKET: E then keeps the original kind, V the approved price."""
    intent = TradeIntent.model_validate(
        {
            **plain_object(case[0]),
            "order_kind": "MARKET",
            "entry_price": None,
            "time_in_force": None,
        }
    )
    return intent, *case[1:]


def _held_epoch(
    price: Decimal,
    *,
    fee: Decimal = _FEE,
    held_kind: OrderKind = OrderKind.LIMIT,
    later_kind: OrderKind = OrderKind.LIMIT,
    later_entry: tuple[Decimal, Decimal] = (D(100), D(500)),
) -> tuple[FamilyCase, FamilyCase]:
    """A BTC entry and a later ETH entry whose read lists the held BTC at ``price``."""
    held = _boundary("BTC", D("1000.5"))
    later = _fees(_boundary("ETH", D("1000.5"), other_price=price, entry=later_entry), rate=fee)
    return (
        held if held_kind is OrderKind.LIMIT else _market_kind(held),
        later if later_kind is OrderKind.LIMIT else _market_kind(later),
    )


@pytest.mark.parametrize(
    ("unit", "direction", "kind"),
    [
        ("base", PositionDirection.LONG, OrderKind.LIMIT),
        ("base", PositionDirection.SHORT, OrderKind.LIMIT),
        ("inverse", PositionDirection.LONG, OrderKind.LIMIT),
        ("inverse", PositionDirection.SHORT, OrderKind.LIMIT),
        ("linear-contract", PositionDirection.LONG, OrderKind.LIMIT),
        ("base", PositionDirection.LONG, OrderKind.MARKET),
        ("base", PositionDirection.SHORT, OrderKind.MARKET),
    ],
)
def test_a_hold_rederived_at_its_own_epoch_is_its_original_amount(
    unit: str, direction: PositionDirection, kind: OrderKind
) -> None:
    case = _fees(_case(unit=unit, direction=direction))
    if kind is OrderKind.MARKET:
        case = _market_kind(case)
    requirement, answer = _produce(case)
    assert answer.approval is not None
    assert case[0].order_kind is kind
    assert rederived_native_amount(requirement, requirement) == requirement.native_amount


_LIMIT, _MARKET = OrderKind.LIMIT, OrderKind.MARKET


_SAME: Final = (D(100), D(500))


@pytest.mark.parametrize(
    ("price", "fee", "held_kind", "later_kind", "later_entry", "native"),
    [
        ("99", _FEE, _LIMIT, _LIMIT, _SAME, "505.25"),  # mark below a long's price: loss added
        ("99.5", _FEE, _LIMIT, _LIMIT, _SAME, "502.75"),
        ("101", _FEE, _LIMIT, _LIMIT, _SAME, "500.25"),  # a long LIMIT never gains from a mark
        ("100", D(0), _LIMIT, _LIMIT, _SAME, "500"),  # cheaper: the caller keeps the original
        ("99.5", _FEE, _MARKET, _LIMIT, _SAME, "503.740999"),
        # The hold keeps its own LIMIT kind under a later MARKET entry (as MARKET: 506.76787875).
        ("101", _FEE, _LIMIT, _MARKET, _SAME, "500.25"),
        # The later entry differs in size and price (6 at 50): the hold keeps its own 5 at 100.
        ("99", _FEE, _LIMIT, _LIMIT, (D(50), D(300)), "505.25"),
    ],
)
def test_rederivation_reads_every_financial_source_from_the_later_epoch(
    price: str,
    fee: Decimal,
    held_kind: OrderKind,
    later_kind: OrderKind,
    later_entry: tuple[Decimal, Decimal],
    native: str,
) -> None:
    held_case, later_case = _held_epoch(
        D(price), fee=fee, held_kind=held_kind, later_kind=later_kind, later_entry=later_entry
    )
    held, answer = _produce(held_case)
    assert held_case[0].order_kind is held_kind
    assert later_case[0].order_kind is later_kind
    assert held.native_amount == (D("500.25") if held_kind is _LIMIT else D("501.245999"))
    epoch, later = _produce(later_case)
    assert later.approval is not None
    if later_entry != _SAME:
        view = held.reservation_spec.original
        assert (view.quantity, view.entry_price) == (D(5), D(100))
        assert (later.approval.quantity, later.approval.entry_price) == (D(6), D(50))
    assert epoch.financial_projection != held.financial_projection
    # Independent oracle: the HELD approval at the LATER read's instrument, market and fee.
    e, v, index = _oracles((held_case[0], later_case[1], *held_case[2:]), answer)
    actual = rederived_native_amount(held, epoch)
    assert type(actual) is Decimal
    assert Fraction(actual) == _up(max(e, v) / index) == Fraction(D(native))
    # Pure: neither checked value changed.
    assert held == _produce(held_case)[0]
    assert epoch == _produce(later_case)[0]


_SECOND: Final = 1_000_000_000


@pytest.mark.parametrize("later_terms", ["looser", "tighter"])
def test_rederivation_judges_freshness_by_the_later_epochs_book_terms(later_terms: str) -> None:
    """The held BTC last price is aged at the later read; only the LATER terms judge it.

    Looser later terms (20 s) keep a 15 s old price fresh that the held 10 s terms would
    call stale; tighter ones (4 s) call a 5 s old price stale that the held terms accept.
    """
    held_case, later_case = _held_epoch(D(99))
    held_terms = held_case[5].book_terms
    age, limit = (
        (15 * _SECOND, 20 * _SECOND) if later_terms == "looser" else (5 * _SECOND, 4 * _SECOND)
    )
    assert (limit < age <= held_terms.max_price_age_ns) is (later_terms == "tighter")
    assert (held_terms.max_price_age_ns < age <= limit) is (later_terms == "looser")
    raw = later_case[1]
    markets = tuple(
        row.model_copy(update={"last_price_as_of_utc_ns": raw.now_utc_ns - age})
        if row.symbol == "BTCUSDT"
        else row
        for row in raw.markets
    )
    inputs = RiskInputs.model_validate(
        plain_object(raw.model_copy(update={"markets": markets}))
    ).canonical_snapshot()
    terms = replace(later_case[5].book_terms, max_price_age_ns=limit)
    later_case = later_case[0], inputs, *later_case[2:5], replace(later_case[5], book_terms=terms)
    held, answer = _produce(held_case)
    epoch, later = _produce(later_case)
    assert later.approval is not None
    assert epoch.financial_projection != held.financial_projection
    if later_terms == "tighter":
        with pytest.raises(ValueError, match=r"the last price of USD_M:BTCUSDT is stale"):
            rederived_native_amount(held, epoch)
        return
    e, v, index = _oracles((held_case[0], later_case[1], *held_case[2:]), answer)
    actual = rederived_native_amount(held, epoch)
    assert Fraction(actual) == _up(max(e, v) / index) == Fraction(D("505.25"))


def _without_btc_fee(case: FamilyCase) -> FamilyCase:
    rows = tuple(row for row in case[1].fees if row.symbol != "BTCUSDT")
    inputs = RiskInputs.model_validate(
        plain_object(case[1].model_copy(update={"fees": rows}))
    ).canonical_snapshot()
    return case[0], inputs, *case[2:]


def _coin_listed_without_its_pool() -> FamilyCase:
    """A USD-M ETH entry whose read lists the COIN-M BTC contract but no BTC pool."""
    case = family_case(
        family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        extra_specs=(family_spec("BTC", ContractFamily.COIN_M_PERPETUAL),),
        prices={"BTC": D(100_000)},
        pools=(make_pool(),),
    )
    return _fees((*case[:5], replace(case[5], reservation_id="cash-no-pool")))


@pytest.mark.parametrize(
    ("epoch", "message"),
    [
        ("release", "another release"),
        ("book", "its own book"),
        ("instrument", "same-key financial sources"),
        ("fee", "same-key financial sources"),
        ("pool", "exactly its original paying pool"),
    ],
)
def test_rederivation_refuses_another_release_or_book_and_a_missing_source(
    epoch: str, message: str
) -> None:
    if epoch in {"instrument", "pool"}:
        held, _ = _produce(_fees(_case(unit="inverse")))
        assert held.paying_pool.asset == "BTC"
        source = _fees(_case()) if epoch == "instrument" else _coin_listed_without_its_pool()
        later, answer = _produce(source)
    else:
        held_case, later_case = _held_epoch(D(100))
        held, _ = _produce(held_case)
        if epoch == "fee":
            later_case = _without_btc_fee(later_case)
        later, answer = _produce(later_case, "e" * 64 if epoch == "release" else _RELEASE)
        if epoch == "book":
            # No admitted fixture ENTRY exists for another book; relabel a checked value.
            object.__setattr__(later.paying_pool, "book", RiskBook.SIMULATION)
    assert answer.approval is not None
    with pytest.raises(ValueError, match=message):
        rederived_native_amount(held, later)


def test_rederivation_takes_only_checked_requirements() -> None:
    held, _ = _produce(_boundary("BTC", D("1000.5")))
    copied: Any = {field.name: getattr(held, field.name) for field in fields(held)}
    with pytest.raises(TypeError, match="checked opening cash"):
        rederived_native_amount(held, copied)
    with pytest.raises(TypeError, match="checked opening cash"):
        rederived_native_amount(copied, held)

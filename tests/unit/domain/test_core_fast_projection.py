"""Public FAST projection uses the original owned Core history and cash reader."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.exchange_models import Side
from trader_domain.paper_financial import (
    CoreFastInputs,
    FinancialError,
    PaperIntentFinancial,
    PaperPoolPrice,
    core_fast_projection,
)
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import CoreIncome, CoreSnapshot, VenueCore
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import VenueId

D = Decimal
ROOT = "1" * 64


def model2_profile(*, fee: str = "0.0005") -> VenueProfile:
    original = profile(fee=fee)
    return VenueProfile.model_validate(
        {
            **original.model_dump(mode="python"),
            "key": original.key,
            "maker_queue": QueuePolicy("BASE", D(1), D("0.001")),
        },
        strict=True,
    )


def inputs(
    engine: VenueCore,
    declarations: tuple[tuple[OrderRequest, bool], ...] = (),
    *,
    utc_ns: int = NOW,
) -> CoreFastInputs:
    return CoreFastInputs(
        utc_ns=utc_ns,
        source="actual-caller-cut",
        max_price_age_ns=100,
        prices=(
            PaperPoolPrice(
                venue=engine.profile.capabilities.scope.venue_id,
                pool_id=f"{engine.profile.key.segment.value}:{engine.profile.margin_asset}",
                usd_price=D(1),
                utc_ns=utc_ns,
                source="explicit-pool-quote",
            ),
        ),
        intents=tuple(
            PaperIntentFinancial(
                dispatch_key=request.dispatch_key,
                is_fast=fast,
                declared_stop=None,
            )
            for request, fast in declarations
        ),
    )


def test_flat_owned_core_returns_original_zero_cash_with_explicit_root_and_cut() -> None:
    engine, _ = core()
    result = core_fast_projection({engine.profile.key: engine}, inputs(engine), root=ROOT)
    assert result.is_fast == ((engine.profile.key, False),)
    assert result.book is RiskBook.SIMULATION
    assert result.day_start_utc_ns == 1_799_971_200_000_000_000
    assert result.utc_ns == 1_800_000_000_000_000_000
    assert result.root_sha256 == "1" * 64
    assert result.source == "actual-caller-cut"
    venue, cash = result.fast_realized_pnl_usd[0]
    assert venue is VenueId.BINANCE
    assert cash.fraction() == 0
    assert cash.root_sha256 == "1" * 64
    assert cash.utc_ns == 1_800_000_000_000_000_000


@pytest.mark.parametrize("fast", [False, True])
def test_original_entry_fee_and_fast_flag(fast: bool) -> None:
    engine, _ = core()
    engine.observe(frame())
    request = order(engine.profile)
    accepted = engine.accept(request)
    assert accepted.executed_quantity == 1
    assert accepted.fills[0].price == 101
    result = core_fast_projection(
        {engine.profile.key: engine}, inputs(engine, ((request, fast),)), root=ROOT
    )
    assert result.is_fast == ((engine.profile.key, fast),)
    expected = Fraction(-101, 2000) if fast else Fraction(0)
    assert result.fast_realized_pnl_usd[0][1].fraction() == expected


def test_original_close_clears_fast_position_and_keeps_its_daily_realized_cash() -> None:
    engine, _ = core()
    engine.observe(frame())
    entry = order(engine.profile)
    close = order(engine.profile, serial=2, side=Side.SELL, reduce_only=True)
    engine.accept(entry)
    engine.accept(close)
    result = core_fast_projection(
        {engine.profile.key: engine},
        inputs(engine, ((entry, True), (close, False))),
        root=ROOT,
    )
    assert result.is_fast == ((engine.profile.key, False),)
    # Buy101, sell99, commissions0.0505+0.0495: original realized net=-2.1.
    assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-21, 10)


def test_later_caller_cut_does_not_require_clock_equality_with_last_core_event() -> None:
    engine, clock = core()
    engine.observe(frame())
    request = order(engine.profile)
    engine.accept(request)
    clock.advance_ns(1)
    result = core_fast_projection(
        {engine.profile.key: engine},
        inputs(engine, ((request, True),), utc_ns=NOW + 1),
        root=ROOT,
    )
    assert result.utc_ns == 1_800_000_000_000_000_001
    assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-101, 2000)


def test_pending_future_ready_order_and_extra_unused_terms_are_allowed() -> None:
    engine, _ = core(profile(latency_ns=100))
    engine.observe(frame())
    pending = order(engine.profile)
    accepted = engine.accept(pending)
    assert accepted.ready_ns == 1_800_000_000_000_000_100
    assert not accepted.fills
    unused = order(engine.profile, serial=2)
    result = core_fast_projection(
        {engine.profile.key: engine},
        inputs(engine, ((pending, True), (unused, False))),
        root=ROOT,
    )
    assert result.is_fast == ((engine.profile.key, False),)
    assert result.fast_realized_pnl_usd[0][1].fraction() == 0


@pytest.mark.parametrize("duplicate", [False, True])
def test_consumed_intent_association_is_required_and_unique(duplicate: bool) -> None:
    engine, _ = core()
    engine.observe(frame())
    request = order(engine.profile)
    engine.accept(request)
    declarations = ((request, True), (request, False)) if duplicate else ()
    with pytest.raises(FinancialError, match="CORE_FAST_ORIGINAL_INTENT_FACTS_REQUIRED"):
        core_fast_projection({engine.profile.key: engine}, inputs(engine, declarations), root=ROOT)


@pytest.mark.parametrize("kind", ["missing", "duplicate", "future"])
def test_used_pool_quote_has_original_scope_and_current_time(kind: str) -> None:
    engine, _ = core()
    captured = inputs(engine)
    quote = captured.prices[0]
    prices: tuple[PaperPoolPrice, ...]
    if kind == "missing":
        prices = ()
    elif kind == "duplicate":
        prices = (quote, quote)
    else:
        prices = (quote.model_copy(update={"utc_ns": NOW + 1}),)
    changed = CoreFastInputs(
        utc_ns=captured.utc_ns,
        source=captured.source,
        max_price_age_ns=captured.max_price_age_ns,
        prices=prices,
        intents=captured.intents,
    )
    with pytest.raises(FinancialError, match=r"CORE_FAST_.*POOL_PRICE"):
        core_fast_projection({engine.profile.key: engine}, changed, root=ROOT)


@pytest.mark.parametrize("age_ns", [100, 101])
def test_original_earlier_quote_uses_explicit_caller_freshness_bound(age_ns: int) -> None:
    engine, _ = core()
    engine.observe(frame())
    request = order(engine.profile)
    engine.accept(request)
    captured = inputs(engine, ((request, True),))
    quote = captured.prices[0].model_copy(update={"utc_ns": NOW - age_ns})
    changed = CoreFastInputs(
        utc_ns=captured.utc_ns,
        source=captured.source,
        max_price_age_ns=100,
        prices=(quote,),
        intents=captured.intents,
    )
    if age_ns == 100:
        result = core_fast_projection({engine.profile.key: engine}, changed, root=ROOT)
        assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-101, 2000)
        assert changed.prices[0].utc_ns == 1_799_999_999_999_999_900
    else:
        with pytest.raises(FinancialError, match="CORE_FAST_POOL_PRICE_TIME_CHANGED"):
            core_fast_projection({engine.profile.key: engine}, changed, root=ROOT)


def test_same_venue_simulation_and_backtest_cannot_share_one_cash_projection() -> None:
    simulation, _ = core()
    original = profile(inverse=True)
    scope = original.capabilities.scope.model_copy(update={"book": RiskBook.BACKTEST})
    capabilities = original.capabilities.model_copy(update={"scope": scope})
    backtest_profile = VenueProfile.model_validate(
        {
            **original.model_dump(mode="python"),
            "key": original.key,
            "capabilities": capabilities,
        },
        strict=True,
    )
    backtest, _ = core(backtest_profile)
    captured = CoreFastInputs(
        utc_ns=NOW,
        source="actual-separate-books",
        max_price_age_ns=100,
        prices=inputs(simulation).prices + inputs(backtest).prices,
        intents=(),
    )
    with pytest.raises(FinancialError, match="CORE_FAST_SYNTHETIC_KEY_SCOPE_REQUIRED"):
        core_fast_projection(
            {simulation.profile.key: simulation, backtest.profile.key: backtest},
            captured,
            root=ROOT,
        )


def test_original_history_cannot_be_associated_with_another_key_or_earlier_cut() -> None:
    engine, _ = core()
    with pytest.raises(FinancialError, match="CORE_FAST_SYNTHETIC_KEY_SCOPE_REQUIRED"):
        core_fast_projection({profile(inverse=True).key: engine}, inputs(engine), root=ROOT)
    with pytest.raises(FinancialError, match="CORE_FAST_HISTORY_AFTER_INPUT_CUT"):
        core_fast_projection(
            {engine.profile.key: engine}, inputs(engine, utc_ns=NOW - 1), root=ROOT
        )


def test_original_funding_without_causal_prefix_refuses_instead_of_omitting_income() -> None:
    engine, _ = core()
    engine.observe(frame())
    entry = order(engine.profile)
    close = order(engine.profile, serial=2, side=Side.SELL, reduce_only=True)
    engine.accept(entry)
    income = engine.funding("original-funding", D("0.001"), utc_ns=NOW)
    engine.accept(close)
    assert income.amount == D("-0.1")
    assert engine.quantity == 0
    with pytest.raises(FinancialError, match="CORE_FAST_INCOME_PREFIX_UNAVAILABLE"):
        core_fast_projection(
            {engine.profile.key: engine},
            inputs(engine, ((entry, True), (close, False))),
            root=ROOT,
        )


def test_fast_funding_then_ordinary_close_survives_original_snapshot_reopen() -> None:
    engine, clock = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    entry = order(engine.profile)
    close = order(engine.profile, serial=2, side=Side.SELL, reduce_only=True)
    engine.accept(entry)
    income = engine.funding("original-model2-funding", D("0.001"), utc_ns=NOW)
    engine.accept(close)
    assert income.fill_count_at_income == 1
    assert len(engine.fills) == 2
    captured = inputs(engine, ((entry, True), (close, False)))
    result = core_fast_projection({engine.profile.key: engine}, captured, root=ROOT)
    assert result.is_fast == ((engine.profile.key, False),)
    # Buy101/sell99, fees0.0505+0.0495, genuine funding=-0.1.
    assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-11, 5)
    adapter = TypeAdapter(CoreSnapshot)
    raw = adapter.dump_json(engine.export_state())
    reopened = adapter.validate_json(raw, strict=True)
    assert adapter.dump_json(reopened) == raw
    restored = VenueCore.restore_snapshot(
        reopened,
        clock,
        initial_wallet=D(100000),
        initial_collateral=D(10000),
        initial_leverage=10,
    )
    actual = core_fast_projection({restored.profile.key: restored}, captured, root=ROOT)
    assert actual == result
    assert restored.income[0].fill_count_at_income == 1


def test_earlier_nonfast_funding_does_not_follow_a_later_fast_position() -> None:
    engine, _ = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    entry = order(engine.profile)
    close = order(engine.profile, serial=2, side=Side.SELL, reduce_only=True)
    later = order(engine.profile, serial=3)
    engine.accept(entry)
    income = engine.funding("nonfast-prefix", D("0.001"), utc_ns=NOW)
    engine.accept(close)
    engine.accept(later)
    result = core_fast_projection(
        {engine.profile.key: engine},
        inputs(engine, ((entry, False), (close, False), (later, True))),
        root=ROOT,
    )
    assert income.fill_count_at_income == 1
    assert result.is_fast == ((engine.profile.key, True),)
    assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-101, 2000)


def test_each_income_keeps_its_own_prefix_when_fast_and_nonfast_positions_alternate() -> None:
    engine, _ = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    first = order(engine.profile)
    first_close = order(engine.profile, serial=2, side=Side.SELL, reduce_only=True)
    second = order(engine.profile, serial=3)
    second_close = order(engine.profile, serial=4, side=Side.SELL, reduce_only=True)
    engine.accept(first)
    first_income = engine.funding("fast-prefix", D("0.001"), utc_ns=NOW)
    engine.accept(first_close)
    engine.accept(second)
    second_income = engine.funding("nonfast-prefix", D("0.002"), utc_ns=NOW)
    engine.accept(second_close)
    result = core_fast_projection(
        {engine.profile.key: engine},
        inputs(
            engine,
            ((first, True), (first_close, False), (second, False), (second_close, False)),
        ),
        root=ROOT,
    )
    assert first_income.fill_count_at_income == 1
    assert second_income.fill_count_at_income == 3
    assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-11, 5)


def test_funding_prefix_is_captured_before_its_actual_liquidation_close() -> None:
    engine, _ = core(model2_profile(fee="0"), collateral="11")
    engine.observe(frame(), book_sequence=500)
    entry = order(engine.profile)
    engine.accept(entry)
    income = engine.funding("funding-liquidation", D("0.11"), utc_ns=NOW)
    assert income.fill_count_at_income == 1
    assert len(engine.fills) == 2
    assert engine.fills[-1].liquidation
    assert engine.quantity == 0
    actual_close = engine.orders[engine.fills[-1].order_id].request
    assert actual_close.dispatch_key == entry.dispatch_key
    result = core_fast_projection(
        {engine.profile.key: engine},
        inputs(engine, ((entry, True),)),
        root=ROOT,
    )
    # Funding=-11, actual101->100 close=-1, liquidation commission=1.25.
    assert result.fast_realized_pnl_usd[0][1].fraction() == Fraction(-53, 4)


def test_genuine_zero_fill_prefix_is_retained_without_a_missing_value_default() -> None:
    engine, _ = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    income = engine.funding("flat-prefix", D("0.001"), utc_ns=NOW)
    assert income.fill_count_at_income == 0
    assert income.amount == 0
    result = core_fast_projection({engine.profile.key: engine}, inputs(engine), root=ROOT)
    assert result.fast_realized_pnl_usd[0][1].fraction() == 0


def test_old_model2_missing_prefix_stays_unavailable_after_original_restore() -> None:
    engine, clock = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    entry = order(engine.profile)
    engine.accept(entry)
    income = engine.funding("old-ambiguous-income", D("0.001"), utc_ns=NOW)
    old = replace(engine.export_state(), income=(replace(income, fill_count_at_income=None),))
    restored = VenueCore.restore_snapshot(
        old,
        clock,
        initial_wallet=D(100000),
        initial_collateral=D(10000),
        initial_leverage=10,
    )
    with pytest.raises(FinancialError, match="CORE_FAST_INCOME_PREFIX_UNAVAILABLE"):
        core_fast_projection(
            {restored.profile.key: restored}, inputs(restored, ((entry, True),)), root=ROOT
        )


def test_original_v1_funding_wire_is_unchanged_and_missing_prefix_roundtrips() -> None:
    engine, _ = core()
    engine.observe(frame())
    engine.accept(order(engine.profile))
    income = engine.funding("legacy-funding", D("0.001"), utc_ns=NOW)
    assert income.model_version == 1
    assert income.fill_count_at_income is None
    adapter = TypeAdapter(CoreIncome)
    raw = adapter.dump_json(income)
    assert raw == (
        b'{"transaction_id":"legacy-funding","amount":"-0.100",'
        b'"utc_ns":1800000000000000000,"income_type":"FUNDING_FEE",'
        b'"model_version":1,"calibration":"UNCALIBRATED"}'
    )
    restored = adapter.validate_json(raw, strict=True)
    assert restored.fill_count_at_income is None
    assert adapter.dump_json(restored) == raw


@pytest.mark.parametrize("prefix", [-1, True, 2])
def test_original_snapshot_refuses_non_native_or_out_of_range_income_prefix(prefix: int) -> None:
    engine, _ = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    engine.accept(order(engine.profile))
    income = engine.funding("prefix-bound", D("0.001"), utc_ns=NOW)
    with pytest.raises(ValueError, match="snapshot funding original fill prefix is out of range"):
        replace(engine.export_state(), income=(replace(income, fill_count_at_income=prefix),))


@pytest.mark.parametrize("prefix", [0, 2])
def test_original_snapshot_refuses_income_prefix_before_or_after_its_actual_time(
    prefix: int,
) -> None:
    engine, clock = core(model2_profile())
    engine.observe(frame(), book_sequence=500)
    engine.accept(order(engine.profile))
    clock.advance_ns(1)
    income = engine.funding("prefix-time", D("0.001"), utc_ns=NOW + 1)
    clock.advance_ns(1)
    engine.accept(order(engine.profile, serial=2, side=Side.SELL, reduce_only=True))
    with pytest.raises(ValueError, match="snapshot funding original fill prefix time changed"):
        replace(engine.export_state(), income=(replace(income, fill_count_at_income=prefix),))


def test_empty_history_mapping_and_invalid_root_are_not_replaced_with_defaults() -> None:
    engine, _ = core()
    with pytest.raises(FinancialError, match="CORE_FAST_OWNED_HISTORY_REQUIRED"):
        core_fast_projection({}, inputs(engine), root=ROOT)
    with pytest.raises(ValidationError):
        core_fast_projection({engine.profile.key: engine}, inputs(engine), root="")


@pytest.mark.parametrize("value", [-1, True])
def test_input_cut_requires_original_nonnegative_native_time(value: int) -> None:
    with pytest.raises(ValidationError):
        CoreFastInputs(
            utc_ns=value, source="actual-cut", max_price_age_ns=100, prices=(), intents=()
        )


def test_price_age_bound_is_explicit_and_nonnegative() -> None:
    with pytest.raises(ValidationError):
        CoreFastInputs.model_validate(
            {"utc_ns": NOW, "source": "actual-cut", "prices": (), "intents": ()}, strict=True
        )
    with pytest.raises(ValidationError):
        CoreFastInputs(utc_ns=NOW, source="actual-cut", max_price_age_ns=-1, prices=(), intents=())

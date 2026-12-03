"""Synthetic original BBO snapshots; no order constructor, clock or runtime admission."""

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.input_support import NOW_UTC_NS, make_liquidity, make_market
from trader_domain.contract_family import ContractVenue
from trader_domain.crp3_entry import (
    Crp3EntryQuote,
    Crp3EntryUnavailable,
    Crp3EntryUnavailableReason,
    select_crp3_maker_entry,
)
from trader_domain.market_models import MAX_INT64
from trader_domain.risk_inputs import LiquiditySource, TopSample
from trader_domain.venues import InstrumentKey

FIRE = NOW_UTC_NS
KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
SOURCE_REF = "causal-publication:fixture-fire"


def test_crp3_entry_keeps_exact_original_bid_instead_of_last_or_ask() -> None:
    bid = Decimal("100.1234567890123456789012345678901234")
    top = TopSample(best_bid=bid, best_ask=Decimal(102), as_of_utc_ns=FIRE - 5)
    market = make_market(
        liquidity=make_liquidity(top=top),
        last_price=Decimal(104),
        last_price_as_of_utc_ns=FIRE,
    )
    maximum = entry_case()[5].book_terms.max_price_age_ns
    quote = select_crp3_maker_entry(
        market,
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=maximum,
        source_ref=SOURCE_REF,
    )
    assert isinstance(quote, Crp3EntryQuote)
    assert quote.top is top
    assert quote.entry_price is top.best_bid
    assert quote.entry_price == bid
    assert quote.entry_price != market.last_price
    assert quote.entry_price != top.best_ask
    assert quote.instrument is KEY
    assert quote.fire_available_ns == FIRE
    assert quote.source_ref == SOURCE_REF


def test_crp3_entry_missing_market_is_explicitly_unavailable() -> None:
    result = select_crp3_maker_entry(
        None,
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=10,
        source_ref=SOURCE_REF,
    )
    assert isinstance(result, Crp3EntryUnavailable)
    assert result.reason is Crp3EntryUnavailableReason.MARKET_MISSING
    assert result.top is None
    assert result.instrument is KEY
    assert result.fire_available_ns == FIRE
    assert result.source_ref == SOURCE_REF


def test_crp3_entry_missing_top_never_falls_back_to_the_available_last() -> None:
    market = make_market(
        liquidity=make_liquidity(top=None),
        last_price=Decimal(104),
        last_price_as_of_utc_ns=FIRE,
    )
    result = select_crp3_maker_entry(
        market,
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=10,
        source_ref=SOURCE_REF,
    )
    assert isinstance(result, Crp3EntryUnavailable)
    assert result.reason is Crp3EntryUnavailableReason.TOP_MISSING
    assert result.top is None


@pytest.mark.parametrize(
    ("age", "reason"),
    [
        (-1, Crp3EntryUnavailableReason.TOP_FUTURE),
        (0, None),
        (10, None),
        (11, Crp3EntryUnavailableReason.TOP_STALE),
    ],
)
def test_crp3_entry_uses_the_exact_original_freshness_interval(
    age: int,
    reason: Crp3EntryUnavailableReason | None,
) -> None:
    top = TopSample(best_bid=Decimal(100), best_ask=Decimal(101), as_of_utc_ns=FIRE - age)
    result = select_crp3_maker_entry(
        make_market(liquidity=make_liquidity(top=top)),
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=10,
        source_ref=SOURCE_REF,
    )
    if reason is None:
        assert isinstance(result, Crp3EntryQuote)
        assert result.entry_price == Decimal(100)
    else:
        assert isinstance(result, Crp3EntryUnavailable)
        assert result.reason is reason
    assert result.top is top


def test_crp3_entry_unknown_price_age_does_not_supply_a_default() -> None:
    result = select_crp3_maker_entry(
        make_market(),
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=None,
        source_ref=SOURCE_REF,
    )
    assert isinstance(result, Crp3EntryUnavailable)
    assert result.reason is Crp3EntryUnavailableReason.PRICE_AGE_UNKNOWN


@pytest.mark.parametrize(
    "instrument",
    [
        InstrumentKey(ContractVenue.USD_M, "ETHUSDT"),
        InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
    ],
)
def test_crp3_entry_requires_the_actual_listing_key(instrument: InstrumentKey) -> None:
    result = select_crp3_maker_entry(
        make_market(),
        instrument=instrument,
        fire_available_ns=FIRE,
        max_price_age_ns=10,
        source_ref=SOURCE_REF,
    )
    assert isinstance(result, Crp3EntryUnavailable)
    assert result.reason is Crp3EntryUnavailableReason.INSTRUMENT_MISMATCH


def test_crp3_entry_history_without_a_book_is_not_a_measured_maker_quote() -> None:
    result = select_crp3_maker_entry(
        make_market(liquidity=make_liquidity(source=LiquiditySource.LIQUIDITY_PROXY)),
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=10,
        source_ref=SOURCE_REF,
    )
    assert isinstance(result, Crp3EntryUnavailable)
    assert result.reason is Crp3EntryUnavailableReason.BBO_PROXY


def test_crp3_entry_zero_age_is_a_valid_explicit_policy_boundary() -> None:
    result = select_crp3_maker_entry(
        make_market(),
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=0,
        source_ref=SOURCE_REF,
    )
    assert isinstance(result, Crp3EntryQuote)


def test_crp3_entry_quote_stays_fixed_when_later_market_facts_change() -> None:
    original = TopSample(best_bid=Decimal(100), best_ask=Decimal(101), as_of_utc_ns=FIRE)
    quote = select_crp3_maker_entry(
        make_market(liquidity=make_liquidity(top=original)),
        instrument=KEY,
        fire_available_ns=FIRE,
        max_price_age_ns=10,
        source_ref=SOURCE_REF,
    )
    assert isinstance(quote, Crp3EntryQuote)
    later = make_market(
        liquidity=make_liquidity(
            top=TopSample(best_bid=Decimal(110), best_ask=Decimal(111), as_of_utc_ns=FIRE + 1)
        )
    )
    assert later.liquidity.top is not None
    assert quote.entry_price == Decimal(100)
    assert quote.entry_price != later.liquidity.top.best_bid
    assert quote.top is original
    with pytest.raises(FrozenInstanceError):
        quote.source_ref = "another-event"  # type: ignore[misc]  # Exercise real frozen assignment.


@pytest.mark.parametrize("moment", [-1, True, MAX_INT64 + 1])
def test_crp3_entry_external_fire_moment_uses_the_original_time_domain(moment: int) -> None:
    with pytest.raises(ValueError, match="FIRE availability"):
        select_crp3_maker_entry(
            make_market(),
            instrument=KEY,
            fire_available_ns=moment,
            max_price_age_ns=10,
            source_ref=SOURCE_REF,
        )


@pytest.mark.parametrize("maximum", [-1, True])
def test_crp3_entry_external_age_preserves_the_book_terms_domain(maximum: int) -> None:
    with pytest.raises(ValueError, match="price age"):
        select_crp3_maker_entry(
            make_market(),
            instrument=KEY,
            fire_available_ns=FIRE,
            max_price_age_ns=maximum,
            source_ref=SOURCE_REF,
        )

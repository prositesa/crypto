"""Independent flat-genesis arithmetic and strict original graph boundaries.

R11 (C3): the optional static book, the account read at a caller's time and the
GR-1 PaperAccount of the current virtual state, each with an independent oracle.
"""

from dataclasses import fields, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.ctl.virtual_account_support import SECOND, config, pending_world
from tests.unit.risk.book_support import book_inputs, make_terms
from tests.unit.risk.input_support import (
    BTC_USD_M,
    NOW_UTC_NS,
    make_position,
    make_reservation,
    make_spec,
)
from tests.unit.risk.test_ceilings import _ceiling, _steps
from trader.risk.virtual_account import VirtualAccount
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_book import ExposureKind, RiskScope, book_exposures
from trader_domain.risk_ceilings import PaperAccount, paper_guard_snapshot
from trader_domain.risk_inputs import CanarySource, GuardOrigin
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    ReservationSpec,
    confirm_terminal,
    empty_ledger,
    mark_dispatched,
    reserve,
)
from trader_domain.risk_state import StateStatus
from trader_domain.venues import ContractVenue, VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualGenesis,
    VirtualSeedOrigin,
    VirtualStaticPosition,
    build_flat_virtual_genesis,
    copy_virtual_account_config,
    copy_virtual_genesis,
    paper_account_of,
    virtual_account_state,
)

D = Decimal
DAY = 86_400_000_000_000
CAPITAL = D(10_000)
FEE = Fraction(6, 10_000)  # _ceiling() f_v, independent of the engine's helpers
SLIP = Fraction(2, 1_000)  # _ceiling() slippage allowance


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST])
@pytest.mark.parametrize("capital", [D(10_000), D("12345.67890123")])
def test_one_scalar_creates_exactly_one_native_pool_and_two_independent_nav_bases(
    book: RiskBook, capital: Decimal
) -> None:
    genesis = build_flat_virtual_genesis(book=book, starting_equity_usd=capital, as_of_utc_ns=DAY)
    assert genesis.book is book
    assert genesis.starting_equity_usd == capital
    assert genesis.as_of_utc_ns == DAY
    account, paper = genesis.account, genesis.paper_account
    assert account.venue_id is VenueId.BINANCE
    assert account.as_of_utc_ns == paper.as_of_ns == DAY
    assert account.durable is False
    assert account.reconciled is True
    assert account.positions == ()
    assert account.working_entries == ()
    assert len(account.pools) == len(paper.venues) == 1
    pool = account.pools[0]
    assert (pool.venue, pool.asset) == (ContractVenue.USD_M, "USDT")
    assert Fraction(pool.wallet_balance) == Fraction(pool.margin_balance) == Fraction(capital)
    assert Fraction(pool.available_balance) == Fraction(capital)
    assert account.pool(ContractVenue.USD_M, "USDC") is None
    assert account.pool(ContractVenue.COIN_M, "BTC") is None
    assert paper.book is book
    assert paper.facts_seq == 0
    venue = paper.venues[0]
    assert venue.venue is VenueId.BINANCE
    assert venue.positions == ()
    assert venue.pending_entries == ()
    assert len(venue.pools) == 1
    assert venue.pools[0].pool_id == "USDT"
    assert Fraction(venue.pools[0].wallet_balance) == Fraction(capital)
    assert Fraction(venue.pools[0].margin_balance) == Fraction(capital)
    assert venue.pools[0].usd_price == 1
    assert venue.pools[0].coin_collateral is False
    assert venue.day_start_equity_usd == venue.reference_capital_usd == venue.nav_units == capital
    assert venue.hwm_nav == 1
    assert venue.fast_realized_pnl_usd == 0
    assert not venue.daily_latch
    assert not venue.fast_latch
    assert venue.drawdown_rest_until_ns is None
    assert paper.registered_authorities == {}
    assert {state.scope for state in genesis.states} == {
        RiskScope.aggregate(),
        RiskScope.of_venue(VenueId.BINANCE),
    }
    for state in genesis.states:
        assert state.book is book
        assert state.durable is False
        assert state.status is StateStatus.FRESH
        assert state.last_observed_ns == DAY
        assert (
            Fraction(state.ledger.equity)
            == Fraction(state.ledger.reference_capital)
            == Fraction(capital)
        )
        assert state.ledger.units.fraction == Fraction(capital)
        assert state.ledger.nav.fraction == state.ledger.hwm_nav.fraction == Fraction(1)
        assert state.day.day_key == 1
        assert state.day.start_nav.fraction == Fraction(1)
    assert genesis.states[0].ledger is not genesis.states[1].ledger


def test_tiny_native_capital_is_exact_under_hostile_decimal_context() -> None:
    capital = D("0.000000000000000000000001")
    with localcontext() as context:
        context.prec, context.Emax, context.Emin = 2, 2, -2
        for signal in context.traps:
            context.traps[signal] = True
        actual = build_flat_virtual_genesis(
            book=RiskBook.PAPER, starting_equity_usd=capital, as_of_utc_ns=0
        )
        assert Fraction(actual.account.pools[0].wallet_balance) == Fraction(1, 10**24)
        assert actual.states[0].ledger.units.fraction == Fraction(1, 10**24)
        assert actual.paper_account.venues[0].nav_units == capital


@pytest.mark.parametrize(("now", "day"), [(DAY - 1, 0), (DAY, 1), (DAY + 1, 1)])
def test_original_corrected_point_controls_day_without_an_uncertainty_day_rule(
    now: int, day: int
) -> None:
    actual = build_flat_virtual_genesis(
        book=RiskBook.PAPER, starting_equity_usd=D(10_000), as_of_utc_ns=now
    )
    assert actual.account.as_of_utc_ns == actual.paper_account.as_of_ns == now
    assert all(state.day.day_key == day for state in actual.states)


@pytest.mark.parametrize("value", [True, 1, 1.0, "10000", D(0), D(-1), D("NaN"), D("Infinity")])
def test_capital_never_coerces_or_defaults_invalid_originals(value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        build_flat_virtual_genesis(book=RiskBook.PAPER, starting_equity_usd=value, as_of_utc_ns=0)


@pytest.mark.parametrize("book", [RiskBook.LIVE, "PAPER", None])
def test_live_and_raw_book_labels_cannot_create_a_virtual_account(book: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        build_flat_virtual_genesis(book=book, starting_equity_usd=D(10_000), as_of_utc_ns=0)


@pytest.mark.parametrize("now", [True, -1, 0.0, "0", None])
def test_original_time_is_a_required_nonnegative_native_integer(now: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        build_flat_virtual_genesis(
            book=RiskBook.PAPER, starting_equity_usd=D(10_000), as_of_utc_ns=now
        )


@pytest.mark.parametrize(
    "name", ["book", "starting_equity_usd", "as_of_utc_ns", "account", "paper_account", "states"]
)
def test_every_genesis_field_is_required(name: str) -> None:
    actual = build_flat_virtual_genesis(
        book=RiskBook.PAPER, starting_equity_usd=D(10_000), as_of_utc_ns=0
    )
    supplied = {
        field.name: getattr(actual, field.name) for field in fields(actual) if field.name != name
    }
    with pytest.raises(TypeError):
        VirtualGenesis(**supplied)


@pytest.mark.parametrize(
    "attack",
    [
        "pool-bool",
        "pool-string",
        "missing-mode",
        "states-list",
        "missing-state",
        "foreign-paper",
        "paper-seq-bool",
    ],
)
def test_copy_revalidates_complete_original_nested_graph_before_reconstruction(attack: str) -> None:
    actual = build_flat_virtual_genesis(
        book=RiskBook.PAPER, starting_equity_usd=D(10_000), as_of_utc_ns=0
    )
    if attack == "pool-bool":
        actual.account.pools[0].__dict__["wallet_balance"] = True
    elif attack == "pool-string":
        actual.account.pools[0].__dict__["wallet_balance"] = "10000"
    elif attack == "missing-mode":
        del actual.account.modes.__dict__["one_way"]
        actual.account.modes.__pydantic_fields_set__.discard("one_way")
    elif attack == "states-list":
        object.__setattr__(actual, "states", list(actual.states))
    elif attack == "missing-state":
        actual.states[0].__dict__.pop("working")
        actual.states[0].__pydantic_fields_set__.discard("working")
    elif attack == "foreign-paper":
        object.__setattr__(actual.paper_account, "book", RiskBook.LIVE)
    else:
        object.__setattr__(actual.paper_account, "facts_seq", True)
    with pytest.raises((TypeError, ValueError)):
        copy_virtual_genesis(actual)


@pytest.mark.parametrize(
    "attack", ["book", "capital", "version", "missing-origin", "default-row", "key-whitespace"]
)
def test_original_pending_config_and_origin_cannot_be_silently_repaired(attack: str) -> None:
    actual = config()
    if attack == "book":
        object.__setattr__(actual, "book", "PAPER")
    elif attack == "capital":
        object.__setattr__(actual, "starting_equity_usd", 10_000)
    elif attack == "version":
        object.__setattr__(actual.origin, "version", True)
    elif attack == "missing-origin":
        object.__delattr__(actual.origin, "actor_kind")
    elif attack == "default-row":
        object.__setattr__(actual.origin, "version", 1)
    else:
        object.__setattr__(actual.origin, "key", " paper.seed")
    with pytest.raises((TypeError, ValueError)):
        copy_virtual_account_config(actual)


def test_copies_detach_both_bases_and_config_without_claiming_dto_authority() -> None:
    source = build_flat_virtual_genesis(
        book=RiskBook.PAPER, starting_equity_usd=D(10_000), as_of_utc_ns=0
    )
    first, second = copy_virtual_genesis(source), copy_virtual_genesis(source)
    first.account.pools[0].__dict__["wallet_balance"] = D(3)
    object.__setattr__(first.paper_account.venues[0], "nav_units", D(4))
    first.states[0].ledger.__dict__["reference_capital"] = D(5)
    assert source == second
    assert first != second
    assert second.account.pools[0].wallet_balance == 10_000
    assert second.paper_account.venues[0].nav_units == 10_000
    original = config()
    copied = copy_virtual_account_config(original)
    object.__setattr__(original.origin, "version", True)
    assert copied.origin.version == 0
    assert copied is not original
    assert copied.origin is not original.origin
    assert {field.name for field in fields(VirtualAccountConfig)} == {
        "book",
        "starting_equity_usd",
        "origin",
        "static_positions",
    }
    assert copied.static_positions == ()
    assert {field.name for field in fields(VirtualSeedOrigin)} == {
        "key",
        "version",
        "source",
        "row_timestamp_utc_ns",
        "actor_kind",
    }

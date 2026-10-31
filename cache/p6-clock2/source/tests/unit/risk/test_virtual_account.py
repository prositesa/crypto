"""Independent flat-genesis arithmetic and strict original graph boundaries.

R11 (C3): the optional static book, the account read at a caller's time and the
GR-1 PaperAccount of the current virtual state, each with an independent oracle.
"""

from collections.abc import Callable
from dataclasses import fields, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any, cast

import pytest

from tests.unit.ctl.virtual_account_support import MS, SECOND, config, pending_world
from tests.unit.risk.book_support import book_inputs, make_terms
from tests.unit.risk.family_support import family_spec
from tests.unit.risk.input_support import (
    BTC_USD_M,
    NOW_UTC_NS,
    make_position,
    make_reservation,
    make_spec,
)
from tests.unit.risk.test_ceilings import _ceiling, _steps
from trader.risk.virtual_account import VirtualAccount
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_book import ExposureKind, RiskScope, book_exposures, equity_marked
from trader_domain.risk_ceilings import PaperAccount, paper_guard_snapshot
from trader_domain.risk_inputs import (
    AccountState,
    CanarySource,
    GuardOrigin,
    HeldPosition,
    RiskInputs,
)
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
    assert type(venue.pools[0].wallet_balance) is Decimal
    assert Fraction(venue.pools[0].wallet_balance) == Fraction(capital)
    assert type(venue.pools[0].margin_balance) is Decimal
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


# R11 C3: static book and current-state projections
# ---------------------------------------------------------------------------------------------


def _usd_row(**overrides: Any) -> VirtualStaticPosition:
    """make_position(): ISOLATED BTCUSDT long 0.030 at 82,760 posting 1,241.4 USDT."""
    return VirtualStaticPosition(
        held=make_position(**overrides),
        contract_size=None,
        margin_usd_price=D(1),
        predicted_funding_rate=D("0.0001"),
        last_funding_rate=D("0.0002"),
    )


def _coin_row(**changes: Any) -> VirtualStaticPosition:
    """Three 100-USD BTCUSD_PERP contracts posting 0.0125 BTC bought at 60,000."""
    supplied: dict[str, Any] = {
        "held": make_position(
            symbol="BTCUSD_PERP",
            venue=ContractVenue.COIN_M,
            quantity=D(3),
            entry_price=D(60_000),
            liquidation_price=D(40_000),
            leverage=4,
            isolated_wallet=D("0.0125"),
            margin_asset="BTC",
            stop_price=D(57_000),
        ),
        "contract_size": D(100),
        "margin_usd_price": D(60_000),
        "predicted_funding_rate": D(0),
        "last_funding_rate": D(0),
    }
    supplied.update(changes)
    return VirtualStaticPosition(**supplied)


def _genesis(now: int = DAY) -> VirtualGenesis:
    return build_flat_virtual_genesis(
        book=RiskBook.PAPER, starting_equity_usd=CAPITAL, as_of_utc_ns=now
    )


def _facts(account: PaperAccount) -> tuple[GuardFacts, GuardOrigin]:
    return paper_guard_snapshot(
        account,
        _ceiling(),
        _steps(),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )


def _reserved() -> ReservationLedger:
    spec = ReservationSpec(make_reservation(), RiskScope.of_venue(VenueId.BINANCE))
    return reserve(empty_ledger(RiskBook.PAPER), spec).ledger


def _binding() -> OrderBinding:
    view = make_reservation()
    return OrderBinding(view.book, view.key, view.trade_ref, "static-client")


def _dispatched() -> ReservationLedger:
    event = ReservationEvent(ReservationEventKind.DISPATCH, "send", _binding(), None, "a" * 64)
    return mark_dispatched(_reserved(), make_reservation().reservation_id, event).ledger


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_empty_static_book_projections_are_the_genesis_graph_and_hashes(book: RiskBook) -> None:
    genesis = build_flat_virtual_genesis(book=book, starting_equity_usd=CAPITAL, as_of_utc_ns=DAY)
    account = virtual_account_state(genesis, (), DAY)
    paper = paper_account_of(genesis, (), empty_ledger(book), DAY)
    assert account == genesis.account
    assert account.model_dump_json() == genesis.account.model_dump_json()
    assert paper == genesis.paper_account
    derived, original = _facts(paper), _facts(genesis.paper_account)
    assert derived == original
    assert derived[1].virtual_account_hash == original[1].virtual_account_hash


def test_a_read_is_stamped_at_its_own_time_and_never_before_genesis() -> None:
    genesis = _genesis()
    later = virtual_account_state(genesis, (), DAY + 7)
    assert later.as_of_utc_ns == DAY + 7
    assert later.model_copy(update={"as_of_utc_ns": DAY}) == genesis.account
    paper = paper_account_of(genesis, (), empty_ledger(RiskBook.PAPER), DAY + 7)
    assert paper == replace(genesis.paper_account, as_of_ns=DAY + 7)
    assert _facts(paper)[0].as_of_ns == DAY + 7
    for read in (DAY - 1, -1, True):
        with pytest.raises((TypeError, ValueError)):
            virtual_account_state(genesis, (), read)
        with pytest.raises((TypeError, ValueError)):
            paper_account_of(genesis, (), empty_ledger(RiskBook.PAPER), read)


def test_facts_name_their_ledger_revision_and_leave_undispatched_reserves_to_r9() -> None:
    genesis = _genesis()
    flat = paper_account_of(genesis, (), empty_ledger(RiskBook.PAPER), DAY)
    ledger = _reserved()
    assert ledger.revision == 1
    held = paper_account_of(genesis, (), ledger, DAY)
    assert held.facts_seq == ledger.revision == 1
    assert held.venues[0].pending_entries == ()
    assert replace(held, facts_seq=0) == flat
    facts, origin = _facts(held)
    original, original_origin = _facts(flat)
    # R9 subtracts its own undispatched reservations (risk_evaluate._reservations);
    # counting them here as well would charge one reservation twice.
    assert facts.open_count == original.open_count == 0
    assert facts.gap_exposure_usd == original.gap_exposure_usd == 0
    assert facts.headroom_gap_usd == original.headroom_gap_usd
    assert facts.facts_seq == 1
    assert original.facts_seq == 0
    # Facts of another ledger are other facts: another sequence and account hash.
    assert facts != original
    assert origin.virtual_account_hash != original_origin.virtual_account_hash


def test_a_dispatched_reservation_has_no_phase4_projection_until_it_ends() -> None:
    genesis = _genesis()
    dispatched = _dispatched()
    with pytest.raises(ValueError, match="dispatched"):
        paper_account_of(genesis, (), dispatched, DAY)
    terminal = ReservationEvent(
        ReservationEventKind.TERMINAL, "end", _binding(), Fraction(0), "b" * 64
    )
    released = confirm_terminal(dispatched, make_reservation().reservation_id, terminal).ledger
    ended = paper_account_of(genesis, (), released, DAY)
    assert ended.facts_seq == released.revision
    assert replace(ended, facts_seq=0) == genesis.paper_account


@pytest.mark.parametrize("ledger", ["other-book", "list", "raw"])
def test_the_paper_account_reads_only_its_own_exact_ledger(ledger: str) -> None:
    supplied: Any = (
        empty_ledger(RiskBook.SIMULATION)
        if ledger == "other-book"
        else [empty_ledger(RiskBook.PAPER)]
        if ledger == "list"
        else (RiskBook.PAPER, 0, ())
    )
    with pytest.raises((TypeError, ValueError)):
        paper_account_of(_genesis(), (), supplied, DAY)


class _LookalikeGenesis:
    """Every VirtualGenesis attribute, but not the exact record."""

    def __init__(self, genesis: VirtualGenesis) -> None:
        for item in fields(genesis):
            setattr(self, item.name, getattr(genesis, item.name))


_FORGED_GENESES: dict[str, Callable[[VirtualGenesis], object]] = {
    "live": lambda genesis: replace(genesis, book=RiskBook.LIVE),
    "raw-book": lambda genesis: replace(genesis, book=cast("RiskBook", "PAPER")),
    "negative-capital": lambda genesis: replace(genesis, starting_equity_usd=D(-1)),
    "float-capital": lambda genesis: replace(genesis, starting_equity_usd=cast("Decimal", 1e4)),
    "bool-time": lambda genesis: replace(genesis, as_of_utc_ns=True),
    "lookalike": _LookalikeGenesis,
    "mapping": lambda genesis: {item.name: getattr(genesis, item.name) for item in fields(genesis)},
}


@pytest.mark.parametrize("forgery", sorted(_FORGED_GENESES))
def test_projections_refuse_a_forged_or_live_genesis(forgery: str) -> None:
    """LIVE stays refused (P4 PLAN:1141): only an exact non-live genesis projects."""
    forged: Any = _FORGED_GENESES[forgery](_genesis())
    with pytest.raises((TypeError, ValueError)):
        virtual_account_state(forged, (), DAY)
    with pytest.raises((TypeError, ValueError)):
        paper_account_of(forged, (), empty_ledger(RiskBook.PAPER), DAY)


def test_static_usd_m_row_appears_in_account_guard_facts_and_book_exposures() -> None:
    row = _usd_row()
    genesis = _genesis(NOW_UTC_NS - SECOND)
    account = virtual_account_state(genesis, (row,), NOW_UTC_NS)
    (pool,) = account.pools
    assert (pool.wallet_balance, pool.margin_balance) == (CAPITAL, CAPITAL)
    assert Fraction(pool.available_balance) == 10_000 - Fraction("1241.4")
    assert account.positions == (make_position(),)
    paper = paper_account_of(genesis, (row,), empty_ledger(RiskBook.PAPER), NOW_UTC_NS)
    facts, _origin = _facts(paper)
    venue = facts.venues[VenueId.BINANCE]
    # Independent GR-1 oracle: uncovered, so the whole posted margin plus 2 f_v N.
    notional = Fraction("0.030") * 82_760
    loss = Fraction("1241.4") + 2 * FEE * notional
    funding = notional * Fraction("0.0002")
    assert venue.equity_guard_usd == CAPITAL
    assert Fraction(venue.positions[0].x_pos_usd) == -loss
    # The published stop is the row's declared stop; no virtual cover credit.
    assert venue.positions[0].s_star == make_position().stop_price == D("81518.60")
    assert venue.positions[0].whole_cover is False
    assert Fraction(venue.open_at_risk_usd) == loss + funding
    assert Fraction(facts.gap_exposure_usd) == loss
    assert Fraction(facts.headroom_gap_usd) == 4_000 - loss
    assert Fraction(facts.headroom_total_usd) == 4_000 - loss - funding
    assert facts.open_count == 1
    assert dict(venue.leverage_in_force) == {"BTCUSDT": 2}
    inputs = book_inputs([make_spec()], accounts=(account,))
    rows = [
        item for item in book_exposures(inputs, make_terms()) if item.kind is ExposureKind.POSITION
    ]
    assert [(item.segment, item.symbol) for item in rows] == [(BTC_USD_M.segment, BTC_USD_M.symbol)]
    assert rows[0].side is PositionDirection.LONG


def _coin_inputs(account: AccountState) -> RiskInputs:
    """The account with the COIN-M BTC perpetual priced at the declared 60,000."""
    spec = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    assert (spec.symbol, spec.contract_size) == ("BTCUSD_PERP", D(100))
    return book_inputs([spec], accounts=(account,), prices={spec.key: D(60_000)})


def test_static_coin_m_row_buys_its_coin_pool_from_the_one_scalar() -> None:
    row = _coin_row()
    genesis = _genesis(NOW_UTC_NS - SECOND)
    account = virtual_account_state(genesis, (row,), NOW_UTC_NS)
    usdt, coin = account.pools
    bought = Fraction("0.0125") * 60_000
    assert Fraction(usdt.wallet_balance) == Fraction(usdt.available_balance) == 10_000 - bought
    # The scalar left the USDT pool to buy the coins: its margin is its wallet.
    assert Fraction(usdt.margin_balance) == 10_000 - bought
    # Independent E_v oracle: the marked pools at the declared coin price are the scalar.
    inputs = _coin_inputs(account)
    terms = make_terms()
    assert equity_marked(inputs, RiskScope.of_venue(VenueId.BINANCE), terms).value == CAPITAL
    rows = [item for item in book_exposures(inputs, terms) if item.kind is ExposureKind.POSITION]
    assert [(item.segment, item.symbol, item.side) for item in rows] == [
        (ContractVenue.COIN_M, "BTCUSD_PERP", PositionDirection.LONG)
    ]
    assert (coin.venue, coin.asset) == (ContractVenue.COIN_M, "BTC")
    assert (coin.wallet_balance, coin.margin_balance, coin.available_balance) == (
        D("0.0125"),
        D("0.0125"),
        D(0),
    )
    paper = paper_account_of(genesis, (row,), empty_ledger(RiskBook.PAPER), NOW_UTC_NS)
    pools = {item.pool_id: item for item in paper.venues[0].pools}
    assert type(pools["USDT"].margin_balance) is Decimal
    assert Fraction(pools["USDT"].margin_balance) == 10_000 - bought
    assert pools["BTC"].coin_collateral
    assert pools["BTC"].usd_price == D(60_000)
    (position,) = paper.venues[0].positions
    assert position.inverse
    assert Fraction(position.notional_usd) == 3 * 100
    facts, _origin = _facts(paper)
    venue = facts.venues[VenueId.BINANCE]
    loss = bought + 2 * FEE * 300
    # K_p: the coin pool loses USD down to the uncovered long's liquidation price.
    coin_k = Fraction("0.0125") * (60_000 - 40_000) * (1 + SLIP)
    assert venue.equity_guard_usd == CAPITAL
    assert Fraction(venue.open_at_risk_usd) == loss + coin_k
    assert Fraction(facts.gap_exposure_usd) == loss
    assert facts.open_count == 1


def test_one_scalar_funds_a_mixed_static_book_exactly() -> None:
    account = virtual_account_state(_genesis(), (_usd_row(), _coin_row()), DAY)
    usdt = account.pool(ContractVenue.USD_M, "USDT")
    assert usdt is not None
    assert Fraction(usdt.wallet_balance) == Fraction(usdt.margin_balance) == 10_000 - 750
    assert Fraction(usdt.available_balance) == 10_000 - 750 - Fraction("1241.4")
    assert {row.symbol for row in account.positions} == {"BTCUSDT", "BTCUSD_PERP"}
    # A delivery contract of the same coin posts that coin too.
    delivery = _coin_row(held=_coin_held(symbol="BTCUSD_250926"))
    assert delivery.held.margin_asset == "BTC"


def test_static_row_funding_reserve_takes_the_larger_signed_rate() -> None:
    """L0 reserves max(0, s x predicted, s x last); the oracle is written here in Fraction."""
    long = VirtualStaticPosition(
        held=make_position(),
        contract_size=None,
        margin_usd_price=D(1),
        predicted_funding_rate=D("0.0003"),
        last_funding_rate=D("0.0002"),
    )
    short = VirtualStaticPosition(
        held=_short_held(),
        contract_size=None,
        margin_usd_price=D(1),
        predicted_funding_rate=D("-0.0003"),
        last_funding_rate=D("-0.0001"),
    )
    paper = paper_account_of(_genesis(), (long, short), empty_ledger(RiskBook.PAPER), DAY)
    facts, _origin = _facts(paper)
    venue = facts.venues[VenueId.BINANCE]
    reserve = {item.symbol: Fraction(item.f_next_usd) for item in venue.positions}
    long_notional, short_notional = Fraction("0.030") * 82_760, Fraction(1) * 2_500
    assert reserve == {
        "BTCUSDT": long_notional * Fraction(3, 10_000),
        "ETHUSDT": short_notional * Fraction(3, 10_000),
    }
    loss = Fraction("1241.4") + 2 * FEE * long_notional + Fraction(1_250) + 2 * FEE * short_notional
    funding = (long_notional + short_notional) * Fraction(3, 10_000)
    assert Fraction(venue.open_at_risk_usd) == loss + funding
    assert Fraction(facts.headroom_total_usd) == 4_000 - loss - funding


def _coin_held(**update: Any) -> Any:
    return _coin_row().held.model_copy(update=update)


def _short_held(**overrides: Any) -> HeldPosition:
    """An ISOLATED ETHUSDT short of 1 at 2,500 posting 1,250 USDT, its stop above at 2,600."""
    fields: dict[str, Any] = {
        "symbol": "ETHUSDT",
        "direction": PositionDirection.SHORT,
        "quantity": D("1.000"),
        "entry_price": D(2_500),
        "liquidation_price": D(3_700),
        "isolated_wallet": D(1_250),
        "stop_price": D(2_600),
    }
    fields.update(overrides)
    return make_position(**fields)


def test_a_short_static_row_is_accepted_and_its_profit_side_stop_refused() -> None:
    row = VirtualStaticPosition(
        held=_short_held(),
        contract_size=None,
        margin_usd_price=D(1),
        predicted_funding_rate=D(0),
        last_funding_rate=D(0),
    )
    account = virtual_account_state(_genesis(), (row,), DAY)
    assert [(item.symbol, item.direction) for item in account.positions] == [
        ("ETHUSDT", PositionDirection.SHORT)
    ]
    assert Fraction(account.pools[0].available_balance) == 10_000 - 1_250
    paper = paper_account_of(_genesis(), (row,), empty_ledger(RiskBook.PAPER), DAY)
    (position,) = paper.venues[0].positions
    assert position.side is PositionDirection.SHORT
    facts, _origin = _facts(paper)
    (fact,) = facts.venues[VenueId.BINANCE].positions
    assert fact.s_star == D(2_600)
    assert Fraction(fact.x_pos_usd) == -(1_250 + 2 * FEE * 2_500)
    assert facts.open_count == 1
    for stop in (D(2_400), D(2_500)):
        with pytest.raises(ValueError, match="loss side"):
            VirtualStaticPosition(
                held=_short_held(stop_price=stop),
                contract_size=None,
                margin_usd_price=D(1),
                predicted_funding_rate=D(0),
                last_funding_rate=D(0),
            )


_UNSOUND_ROWS: dict[str, Callable[[], object]] = {
    "crossed": lambda: _usd_row(margin_type=MarginType.CROSSED, isolated_wallet=None),
    "isolated-zero": lambda: _usd_row(isolated_wallet=D(0)),
    "isolated-negative": lambda: _usd_row(isolated_wallet=D(-1)),
    "coin-m-foreign-margin": lambda: _coin_row(held=_coin_held(margin_asset="ETH")),
    "no-stop": lambda: _usd_row(stop_price=None),
    "stop-profit-side": lambda: _usd_row(stop_price=D(90_000)),
    "stop-at-entry": lambda: _usd_row(stop_price=D("82760.00")),
    "usd-m-coin-margin": lambda: _usd_row(margin_asset="USDC"),
    "usd-m-face": lambda: replace(_usd_row(), contract_size=D(100)),
    "usd-m-price": lambda: replace(_usd_row(), margin_usd_price=D(2)),
    "coin-m-no-face": lambda: _coin_row(contract_size=None),
    "coin-m-stable-margin": lambda: _coin_row(held=_coin_held(margin_asset="USDT")),
    "coin-m-long-no-liquidation": lambda: _coin_row(held=_coin_held(liquidation_price=None)),
    "rate-float": lambda: _coin_row(predicted_funding_rate=0.0),
    "price-zero": lambda: _coin_row(margin_usd_price=D(0)),
    "held-dict": lambda: _coin_row(held=dict(vars(make_position()))),
}


@pytest.mark.parametrize("attack", sorted(_UNSOUND_ROWS))
def test_static_rows_refuse_unsound_declarations(attack: str) -> None:
    build = _UNSOUND_ROWS[attack]
    with pytest.raises((TypeError, ValueError)):
        build()


@pytest.mark.parametrize("attack", ["overspend", "repeat", "price-mismatch", "list", "foreign"])
def test_the_static_book_is_one_funded_exact_tuple(attack: str) -> None:
    book: Any
    if attack == "overspend":
        book = (_usd_row(isolated_wallet=D(10_001)),)
    elif attack == "repeat":
        book = (_usd_row(), _usd_row())
    elif attack == "price-mismatch":
        other = _coin_row(held=_coin_held(symbol="BTCUSD_250926"))
        book = (_coin_row(), replace(other, margin_usd_price=D(61_000)))
    elif attack == "list":
        book = [_usd_row()]
    else:
        book = (make_position(),)
    with pytest.raises((TypeError, ValueError)):
        config(static=book)
    with pytest.raises((TypeError, ValueError)):
        virtual_account_state(_genesis(), book, DAY)


def test_a_funded_book_at_its_exact_limit_is_accepted() -> None:
    account = virtual_account_state(_genesis(), (_usd_row(isolated_wallet=CAPITAL),), DAY)
    assert account.pools[0].available_balance == 0


def test_static_rows_detach_and_never_coerce_their_account_row() -> None:
    row = _usd_row()
    copied = copy_virtual_account_config(config(static=(row,)))
    assert copied.static_positions == (row,)
    assert copied.static_positions[0] is not row
    assert copied.static_positions[0].held is not row.held
    row.held.__dict__["quantity"] = D(9)
    assert copied.static_positions[0].held.quantity == D("0.030")
    coerced = make_position()
    coerced.__dict__["quantity"] = "0.030"
    with pytest.raises((TypeError, ValueError)):
        VirtualStaticPosition(
            held=coerced,
            contract_size=None,
            margin_usd_price=D(1),
            predicted_funding_rate=D(0),
            last_funding_rate=D(0),
        )


def test_static_projection_is_exact_under_hostile_decimal_context() -> None:
    rows = (_usd_row(isolated_wallet=D("0.000000000000000000000001")), _coin_row())
    genesis = _genesis()
    with localcontext() as context:
        context.prec, context.Emax, context.Emin = 2, 2, -2
        for signal in context.traps:
            context.traps[signal] = True
        account = virtual_account_state(genesis, rows, DAY)
        paper = paper_account_of(genesis, rows, empty_ledger(RiskBook.PAPER), DAY)
    usdt = account.pool(ContractVenue.USD_M, "USDT")
    assert usdt is not None
    assert Fraction(usdt.available_balance) == 10_000 - 750 - Fraction(1, 10**24)
    usd_position = next(row for row in paper.venues[0].positions if not row.inverse)
    assert Fraction(usd_position.isolated_margin_usd) == Fraction(1, 10**24)


# The owned account read (DECISION D3) on the genuine pending repository
# ---------------------------------------------------------------------------------------------


def test_owned_account_is_stamped_by_the_owned_corrected_clock_with_its_static_book() -> None:
    world = pending_world(static=(_usd_row(), _coin_row()))
    owner = world.owner
    assert owner.account(RiskBook.PAPER, VenueId.BINANCE) is None
    receipt = world.initialize().receipt
    created = receipt.genesis.as_of_utc_ns
    first = owner.account(RiskBook.PAPER, VenueId.BINANCE)
    assert first is not None
    assert first.as_of_utc_ns == created
    world.clock.advance_ns(2 * SECOND)
    later = owner.account(RiskBook.PAPER, VenueId.BINANCE)
    assert later is not None
    assert later.as_of_utc_ns == created + 2 * SECOND
    assert later == virtual_account_state(
        receipt.genesis, world.config.static_positions, created + 2 * SECOND
    )
    assert {row.symbol for row in later.positions} == {"BTCUSDT", "BTCUSD_PERP"}
    assert owner.static_positions() == world.config.static_positions
    guard_owner = world.repo._paper_guards[RiskBook.PAPER]
    assert guard_owner._static_positions == owner.static_positions()
    # The historical capture keeps its original creation time and graph.
    assert owner.capture() == receipt
    assert owner.account(RiskBook.SIMULATION, VenueId.BINANCE) is None
    assert owner.account(RiskBook.PAPER, VenueId.OKX) is None


@pytest.mark.parametrize(
    "failure", ["invalidated", "expired", "stepped-back", "stepped-back-within-tolerance"]
)
def test_unusable_owned_clock_makes_the_account_unavailable(failure: str) -> None:
    world = pending_world()
    world.initialize()
    if failure == "invalidated":
        world.repo.clock_source().invalidate()
    elif failure == "expired":
        policy = world.repo.clock_source().capture().snapshot.policy
        world.clock.advance_ns((policy.max_sample_age_s + 1) * SECOND)
    elif failure == "stepped-back":
        world.clock.step_utc_ns(-SECOND)
    else:
        # The offset still projects, but to a moment before the genesis: never a past read.
        world.clock.step_utc_ns(-MS)
    root = world.repo._capture_root()
    assert world.owner.account(RiskBook.PAPER, VenueId.BINANCE) is None
    assert world.repo._capture_root() is root


def test_the_account_reader_refuses_raw_identities() -> None:
    world = pending_world()
    assert type(world.owner) is VirtualAccount
    with pytest.raises(TypeError):
        world.owner.account(RiskBook.PAPER, "BINANCE")  # type: ignore[arg-type]

"""Portfolio.metrics(): the read-only book of the risk engine (task R11-C9; P4:1139, H5-12).

The book is collected by the production collector (``collect_book``) from fixture ports that
answer the facts of ``test_collector``'s held book, with the statistics of the book's own Stage A
graph. Every expected metric is L0's ``book_metrics`` of the SAME facts built here from the
fixture (not from the collector), with the fixture's own terms; the amounts a reader can check
by hand are written out. The static book test runs the real VirtualAccount (task R11-C3) of a
genuine pending repository on its genesis clock.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import pytest

from tests.unit.ctl.virtual_account_support import pending_world
from tests.unit.risk.book_support import book_inputs
from tests.unit.risk.engine_support import mapped_inputs
from tests.unit.risk.fakes import (
    FakeAccountReader,
    FakeOperatingReader,
    FixedClock,
    venue_sources_of,
)
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_bybit_spec,
    make_fees,
    make_mark,
    make_market,
    make_position,
    make_spec,
)
from tests.unit.risk.test_collector import (
    BINANCE,
    BYBIT,
    ETH,
    SOL,
    XRP,
    _book_graph,
    _book_stage_a,
    _bybit_account,
    _collector,
    _expiring,
    _held_case,
    _repository,
    _terms,
)
from tests.unit.risk.test_engine_app import _unchanged, _witness, _world
from tests.unit.risk.test_owned_clock_source import ControlledClock, ControlledSource, _config
from tests.unit.risk.test_virtual_account import _coin_row, _usd_row
from trader.risk.inputs import CollectorUnavailable, RiskCollector, VenueSources
from trader.risk.memory_store import MemoryRiskRepository
from trader.risk.portfolio import Portfolio
from trader_domain.risk_inputs import AccountState
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_book import (
    BookError,
    BookMetrics,
    BookTerms,
    ExposureKind,
    RiskScope,
    book_exposures,
    book_metrics,
    equity_for_sizing,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.virtual_account import virtual_account_state

D = Decimal
POSITION, WORKING_ENTRY = ExposureKind.POSITION, ExposureKind.WORKING_ENTRY
RESERVATION, COLLATERAL = ExposureKind.RESERVATION, ExposureKind.COLLATERAL
BYBIT_ETH = InstrumentKey(ContractVenue.BYBIT_LINEAR, "ETHUSDT")


def _metrics(
    portfolio: Portfolio, scope: RiskScope, book: RiskBook = RiskBook.PAPER
) -> BookMetrics:
    return asyncio.run(portfolio.metrics(book, scope))


def _oracle(inputs: RiskInputs, terms: BookTerms, scope: RiskScope) -> BookMetrics:
    """L0 on ``inputs``: the rows, the sizing equity of ``scope`` and the metrics of ``scope``."""
    return book_metrics(
        scope=scope,
        equity=equity_for_sizing(inputs, scope, terms),
        exposures=book_exposures(inputs, terms),
    )


@pytest.mark.parametrize(
    "scope", [RiskScope.of_venue(BINANCE), RiskScope.aggregate()], ids=["binance", "aggregate"]
)
def test_metrics_are_the_l0_book_metrics_of_the_book_and_change_nothing(scope: RiskScope) -> None:
    """The metrics of the held book (an XRP position, a SOL working entry, an ETH reservation in
    the stored ledger) are L0's book_metrics of the same facts with the fixture's statistics
    (its graph is the producer's), and reading them changes nothing: the same root and book,
    no clock read, no id."""
    case, ledger = _held_case()
    repository, clock, time_source = _world(case, ledger=ledger)
    portfolio = Portfolio(
        repository, _collector(repository, case, book_stage_a=_book_stage_a(case))
    )
    before = _witness(repository, clock, time_source)
    metrics = _metrics(portfolio, scope)
    _unchanged(before, repository, clock, time_source)
    assert metrics == _oracle(case[1], case[5].book_terms, scope)
    assert [(row.kind, row.key) for row in metrics.exposures] == [
        (POSITION, XRP),
        (WORKING_ENTRY, SOL),
        (RESERVATION, ETH),
    ]
    assert metrics.scope == scope
    assert metrics.equity == D(10_000)
    assert metrics.gross == D(130)  # 1 XRP, 0.1 SOL and 0.2 ETH, each at 100
    assert metrics.counted == frozenset({ETH, SOL, XRP})
    # The same read again is the same answer (nothing was consumed).
    assert _metrics(portfolio, scope) == metrics


def test_metrics_use_the_statistics_of_the_books_own_graph_not_the_configured_ones() -> None:
    """The configured statistics (a move of 0.9 and one cluster of every coin) differ from the
    book's own graph (a move of 0.25; ETH with SOL): the metrics are L0's with the graph's terms,
    not with the configured ones. The ETH reservation and the SOL entry share one cluster, named
    by its first coin, with their 0.2 and 0.1 of risk to the stop beside XRP's 1; the stress is
    the 130 of gross at the graph's 0.25."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    base = case[5].book_terms
    configured = replace(
        base,
        stress_moves=dict.fromkeys(base.stress_moves, D(".9")),
        clusters=(("BTC", "ETH", "SOL", "XRP"),),
    )
    collector = _collector(
        repository,
        case,
        terms=_terms(replace(case[5], book_terms=configured)),
        book_stage_a=_book_stage_a(case, derived=_book_graph(case)),
    )
    scope = RiskScope.aggregate()
    metrics = _metrics(Portfolio(repository, collector), scope)
    own = replace(
        base,
        stress_moves=dict.fromkeys(base.stress_moves, D(".25")),
        clusters=(("BTC",), ("ETH", "SOL"), ("XRP",)),
    )
    assert metrics == _oracle(case[1], own, scope)
    assert metrics != _oracle(case[1], configured, scope)
    assert dict(metrics.clusters) == {"ETH": D(".3"), "XRP": D(1)}
    assert metrics.stress == D("32.5")


def _two_venues() -> tuple[FamilyCase, Any, RiskInputs, dict[VenueId, VenueSources]]:
    """The held Binance book and a Bybit account of 5,000 USDT that holds 1 ETH at 100: the
    facts of both venues and each venue's own ports."""
    case, ledger = _held_case()
    held = make_position(
        symbol="ETHUSDT",
        venue=ContractVenue.BYBIT_LINEAR,
        quantity=D(1),
        entry_price=D(100),
        liquidation_price=None,
        leverage=2,
        isolated_wallet=D(50),
        stop_price=D(95),
        trade_ref=None,
    )
    account = _bybit_account(NOW_UTC_NS).model_copy(update={"positions": (held,)})
    market = make_market(
        "ETHUSDT",
        ContractVenue.BYBIT_LINEAR,
        mark=make_mark(mark_price=D(100), index_price=D(100)),
        last_price=D(100),
    )
    facts = mapped_inputs(
        case[1].model_copy(
            update={
                "accounts": (*case[1].accounts, account),
                "instruments": (
                    *case[1].instruments,
                    make_bybit_spec(symbol="ETHUSDT", base_asset="ETH"),
                ),
                "markets": (*case[1].markets, market),
                "fees": (*case[1].fees, make_fees("ETHUSDT", ContractVenue.BYBIT_LINEAR)),
            }
        )
    )
    venues = {
        BINANCE: venue_sources_of(facts, BINANCE, case[5].funding),
        BYBIT: venue_sources_of(facts, BYBIT),
    }
    return case, ledger, facts, venues


def test_each_scope_holds_its_own_venues_rows_and_equity() -> None:
    """VENUE(Binance) holds the Binance rows on its 10,000, VENUE(Bybit) the Bybit position on
    its 5,000, AGGREGATE every row on 15,000 (ETH of both venues is one underlying); each is
    L0's book_metrics of the same facts. A venue without an account is refused CALC_FAILURE."""
    case, ledger, facts, venues = _two_venues()
    repository = _repository(case, ledger=ledger)
    stage = _book_stage_a(case, mappings=facts.coin_mappings)
    portfolio = Portfolio(
        repository, _collector(repository, case, venues=venues, book_stage_a=stage)
    )
    expected = {
        RiskScope.of_venue(BINANCE): (D(10_000), [XRP, SOL, ETH], {BINANCE}),
        RiskScope.of_venue(BYBIT): (D(5_000), [BYBIT_ETH], {BYBIT}),
        RiskScope.aggregate(): (D(15_000), [XRP, BYBIT_ETH, SOL, ETH], {BINANCE, BYBIT}),
    }
    for scope, (equity, keys, venue_set) in expected.items():
        metrics = _metrics(portfolio, scope)
        assert metrics == _oracle(facts, case[5].book_terms, scope)
        assert (metrics.equity, [row.key for row in metrics.exposures]) == (equity, keys)
        assert {row.venue for row in metrics.exposures} == venue_set
    whole = _metrics(portfolio, RiskScope.aggregate())
    assert whole.underlyings["ETH"].gross == D(120)  # 0.2 reserved on Binance, 1 held on Bybit
    with pytest.raises(BookError) as refused:
        _metrics(portfolio, RiskScope.of_venue(VenueId.OKX))
    assert refused.value.code is RiskCode.CALC_FAILURE


def test_the_static_book_of_a_virtual_account_appears_with_its_coin_collateral() -> None:
    """A PAPER virtual account whose static book (C3) holds the ISOLATED BTCUSDT long of 0.030
    and three BTCUSD_PERP contracts of 100 USD: both positions appear, and the COLLATERAL row
    of its BTC pool stays in the metrics (P4 AMENDMENT 9: R7 measures it; only the cap it is
    held against changes). At the 60,000 index E_size is the one scalar, 10,000 (9,250 USDT and
    0.0125 BTC). The collateral is the pool's 0.0125 BTC plus 300 / 60,000 BTC of the contracts,
    1,050 USD; the COIN-M position's own delta is carried by it (0), so the net is the BTCUSDT
    long's 1,800 plus 1,050. Reading changes nothing in the repository."""
    world = pending_world(static=(_usd_row(), _coin_row()))
    receipt = world.initialize().receipt
    repository, owner = world.repo, world.owner
    linear, inverse = make_spec(), family_spec("BTC", ContractFamily.COIN_M_PERPETUAL)
    price = D(60_000)
    prices = {linear.key: price, inverse.key: price}
    facts = mapped_inputs(book_inputs([linear, inverse], accounts=(), prices=prices))
    case = family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=price)
    collector = RiskCollector(
        repository,
        venues={BINANCE: replace(venue_sources_of(facts, BINANCE), account=owner)},
        operating=FakeOperatingReader(),
        clock=FixedClock((None,)),  # never read: the statistics pin the moment
        terms=_terms(case[5]),
        offline_limits=case[2],
        book_stage_a=_book_stage_a(case, mappings=facts.coin_mappings),
    )
    scope = RiskScope.of_venue(BINANCE)
    before = world.projection()
    metrics = _metrics(Portfolio(repository, collector), scope)
    assert world.projection() == before
    account = owner.account(RiskBook.PAPER, BINANCE)
    assert account is not None
    statics = world.config.static_positions
    assert account == virtual_account_state(receipt.genesis, statics, account.as_of_utc_ns)
    inputs = facts.model_copy(update={"accounts": (account,)})
    assert metrics == _oracle(inputs, case[5].book_terms, scope)
    assert metrics.equity == D(10_000)
    positions = {row.key for row in metrics.exposures if row.kind is POSITION}
    assert positions == {linear.key, inverse.key}
    (collateral,) = metrics.collateral_coins()
    assert collateral in metrics.exposures
    assert (collateral.kind, collateral.segment, collateral.symbol) == (
        COLLATERAL,
        ContractVenue.COIN_M,
        None,
    )
    assert (collateral.underlying, collateral.side) == ("BTC", PositionDirection.LONG)
    assert collateral.notional == collateral.delta == D(1050)
    coin_m = next(row for row in metrics.exposures if row.key == inverse.key)
    assert coin_m.delta == 0
    assert metrics.net == metrics.underlyings["BTC"].delta == D(1800) + D(1050)


def test_a_portfolio_reads_one_repository_through_its_own_exact_collector() -> None:
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    collector = _collector(repository, case, book_stage_a=_book_stage_a(case))
    with pytest.raises(ValueError, match="another repository"):
        Portfolio(_repository(case, ledger=ledger), collector)
    with pytest.raises(TypeError, match="exact"):
        Portfolio(cast("Any", object()), collector)
    with pytest.raises(TypeError, match="exact"):
        Portfolio(repository, cast("Any", object()))
    portfolio = Portfolio(repository, collector)
    with pytest.raises(TypeError, match="exact RiskBook and RiskScope"):
        _metrics(portfolio, cast("Any", ("VENUE", BINANCE)))
    with pytest.raises(TypeError, match="exact RiskBook and RiskScope"):
        asyncio.run(portfolio.metrics(cast("Any", "PAPER"), RiskScope.aggregate()))
    with pytest.raises(CollectorUnavailable, match="not configured"):
        _metrics(portfolio, RiskScope.aggregate(), RiskBook.SIMULATION)


def test_metrics_read_the_asked_book_only() -> None:
    """One repository holds two books: PAPER (the held book, with the ETH reservation) and
    SIMULATION (the XRP position alone, an empty ledger). The SIMULATION metrics are L0's of
    its own facts, with neither PAPER's reservation nor its SOL entry, and its statistics are
    collected for SIMULATION; PAPER's metrics still hold the reservation."""
    case, ledger = _held_case()
    paper = case[1].accounts[0]
    assert type(paper) is AccountState
    simulation = paper.model_copy(update={"working_entries": ()})
    clock = ControlledClock()
    time_source = ControlledSource(clock)
    repository = MemoryRiskRepository(
        states=(case[3], case[3].model_copy(update={"book": RiskBook.SIMULATION})),
        ledgers=(ledger, empty_ledger(RiskBook.SIMULATION)),
        clock_config=_config(clock, time_source),
    )
    clock.forbid = time_source.forbid = True
    accounts = FakeAccountReader(
        {(RiskBook.PAPER, BINANCE): paper, (RiskBook.SIMULATION, BINANCE): simulation}
    )
    sources = replace(venue_sources_of(case[1], BINANCE, case[5].funding), account=accounts)
    stage = _book_stage_a(case)
    collector = _collector(repository, case, venues={BINANCE: sources}, book_stage_a=stage)
    portfolio = Portfolio(repository, collector)
    scope = RiskScope.aggregate()
    metrics = _metrics(portfolio, scope, RiskBook.SIMULATION)
    facts = case[1].model_copy(
        update={"book": RiskBook.SIMULATION, "accounts": (simulation,), "reservations": ()}
    )
    assert metrics == _oracle(facts, case[5].book_terms, scope)
    assert [(row.kind, row.key) for row in metrics.exposures] == [(POSITION, XRP)]
    assert stage.books == [RiskBook.SIMULATION]
    held = _metrics(portfolio, scope)
    assert [(row.kind, row.key) for row in held.exposures] == [
        (POSITION, XRP),
        (WORKING_ENTRY, SOL),
        (RESERVATION, ETH),
    ]
    assert stage.books == [RiskBook.SIMULATION, RiskBook.PAPER]


def test_metrics_refuse_a_book_that_moves_during_the_collection() -> None:
    """The held ETH reservation expires during the collection's awaited reads: the metrics are
    refused (CollectorUnavailable), never computed from the older ledger with the later facts.
    Read again, they are L0's of the book without the reservation."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    venues = {BINANCE: _expiring(case, repository, [])}
    collector = _collector(repository, case, venues=venues, book_stage_a=_book_stage_a(case))
    portfolio = Portfolio(repository, collector)
    scope = RiskScope.aggregate()
    with pytest.raises(CollectorUnavailable, match="moved during the collection"):
        _metrics(portfolio, scope)
    metrics = _metrics(portfolio, scope)
    facts = case[1].model_copy(update={"reservations": ()})
    assert metrics == _oracle(facts, case[5].book_terms, scope)
    assert [(row.kind, row.key) for row in metrics.exposures] == [
        (POSITION, XRP),
        (WORKING_ENTRY, SOL),
    ]
    assert metrics.gross == D(110)  # 1 XRP and 0.1 SOL at 100


def test_metrics_refuse_a_book_without_its_statistics_and_never_drop_a_row() -> None:
    """Without a producer of the book's statistics (none is wired yet) the read is refused; a
    graph without XRP's stress moves refuses the book STATS_UNAVAILABLE instead of dropping
    the XRP position or pricing it at a configured move."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    with pytest.raises(CollectorUnavailable, match="no statistics source"):
        _metrics(Portfolio(repository, _collector(repository, case)), RiskScope.aggregate())
    moves = {key: move for key, move in case[4].stress_moves.items() if key[0] != "XRP"}
    stage = _book_stage_a(case, derived=replace(case[4], stress_moves=moves))
    portfolio = Portfolio(repository, _collector(repository, case, book_stage_a=stage))
    with pytest.raises(BookError) as refused:
        _metrics(portfolio, RiskScope.aggregate())
    assert refused.value.code is RiskCode.STATS_UNAVAILABLE

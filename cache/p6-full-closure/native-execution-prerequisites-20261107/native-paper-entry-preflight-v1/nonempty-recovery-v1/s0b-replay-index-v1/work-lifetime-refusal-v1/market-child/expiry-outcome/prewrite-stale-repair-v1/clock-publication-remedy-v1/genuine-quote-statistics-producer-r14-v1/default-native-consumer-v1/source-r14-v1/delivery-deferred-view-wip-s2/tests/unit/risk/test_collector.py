"""The production risk collector (task R11-C5; P4:1124, AMENDMENT 5 R11 at P4:1602).

``RiskCollector`` gathers the inputs of the candidate and of every instrument of the book from
every connected venue with their original source times, the limits, the policy, Stage A and the
guard, and pins the decision moment once, after every read. The fixture ports answer exactly
the facts the existing dry-run tests hand the engine directly (``fakes.venue_sources_of``), so
the collector must recompose them; every expected value is stated here or taken from those
fixtures, never computed by the collector. The owned projections (``OwnedInstruments``,
``SyntheticBrackets``, ``RepositoryClock``) run on the real repository, its native risk
listing and its genesis clock. The last test runs the production owners (VirtualAccount,
PaperConfigurationOwner, PaperGuardOwner) of the native factory's SIMULATION runtime; that
factory imports fcntl, so that one test runs on Linux only (no platform skip hides it).
"""

import asyncio
import inspect
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from types import MappingProxyType
from typing import Any, cast

import pytest

from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.ctl.market_source_support import native_world
from tests.unit.ctl.test_risk_instrument_source import _read, _serve
from tests.unit.ctl.virtual_account_support import MS, GenesisClock, GenesisWorld, config
from tests.unit.risk.engine_support import entry_case, management_case
from tests.unit.risk.fakes import (
    FakeAccountReader,
    FakeFundingReader,
    FakeInstrumentSource,
    FakeLiveAuthorization,
    FakeOperatingReader,
    FakeOutcomeReader,
    FakeQuoteReader,
    FakeSessionCalendar,
    FakeVenueStatus,
    FixedClock,
    FixedVirtualGuard,
    StaticGuard,
    StaticLeverage,
    StaticVirtualGuard,
    quote_of,
    venue_sources_of,
)
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_outcome,
    make_pool,
    make_position,
    make_reservation,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.state_support import guard as quiet_guard
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID, make_intent
from tests.unit.risk.test_engine_aggregate import agg_policy as aggregate_policy
from tests.unit.risk.test_engine_aggregate import btc_long as aggregate_btc_long
from tests.unit.risk.test_engine_aggregate import slot as aggregate_slot
from tests.unit.risk.test_engine_aggregate import world as aggregate_world
from tests.unit.risk.test_engine_app import Source, _preview, _world
from tests.unit.risk.test_engine_rules import protective
from tests.unit.risk.test_guard_selection import STEPS, _account, _active_canary, _live
from tests.unit.risk.test_memory_store import _close_case
from tests.unit.risk.test_paper_config_source import _selection
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.risk import inputs as collector_module
from trader.risk.engine import PreviewPacket, PreviewSource, RiskEngine
from trader.risk.inputs import (
    AggregateFactsReader,
    CollectorUnavailable,
    DecisionClock,
    FundingReader,
    GuardRead,
    GuardSources,
    LeverageBoundSource,
    LiveAuthorizationSource,
    MarketQuote,
    NativeStageA,
    NativeStageAUnavailable,
    OperatingReader,
    OwnedInstruments,
    PolicyTerms,
    QuoteReader,
    RepositoryClock,
    RiskCollector,
    SyntheticBrackets,
    VenueSources,
    VenueStatusReader,
    VirtualGuardSource,
)
from trader.risk.memory_store import AdmissionStamp, BookSnapshot, MemoryRiskRepository
from trader.risk.paper_config import PaperConfigurationOwner
from trader.risk.paper_guard import PaperGuardOwner
from trader.risk.virtual_account import VirtualAccount
from trader_domain.candles import Timeframe, parse_timeframe
from trader_domain.clock import ClockOffsetPolicy
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.guard_wire import CeilingKey, GuardFacts
from trader_domain.market_ports import MarketRestError
from trader_domain.paper_config import (
    PaperConfigActivation,
    PaperConfigAvailability,
    PaperConfigCoordinate,
    PaperConfigView,
    PaperFeeSelection,
)
from trader_domain.risk_aggregate import AggregatePolicy, CoinHolding, FastBudget, FastUse
from trader_domain.risk_book import BookTerms, RiskScope, ScopeKind, equity_for_sizing
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import AggregateContext, DerivedInputs, EvaluationPolicy
from trader_domain.risk_inputs import (
    AccountState,
    CanaryOtherVenues,
    CanarySource,
    CoinMappingFacts,
    GuardLeverageBound,
    GuardSource,
    InstrumentRiskListing,
    IntegrityFact,
    synthetic_paper_table,
)
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_ports import (
    AccountReader,
    BracketReader,
    FeeSource,
    GateAnswer,
    InstrumentSource,
    OutcomeReader,
)
from trader_domain.risk_reservations import (
    ReservationSpec,
    empty_ledger,
    reservation_views,
    reserve,
)
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import BarClock
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
BINANCE, BYBIT = VenueId.BINANCE, VenueId.BYBIT
USD = ContractVenue.USD_M
CRYPTO = ContractFamily.CRYPTO_PERPETUAL
ALL_BOOKS = (RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER, RiskBook.LIVE)


# --- the rig ----------------------------------------------------------------------------------


@dataclass
class FixedStageA:
    """A Stage A producer that retains the fixture's derived graph and coin mappings at its own
    owned-clock moment (a reading of ``clock`` when one is given), and logs its calls."""

    derived: DerivedInputs
    mappings: tuple[CoinMappingFacts, ...]
    method: RiskMethod
    now_utc_ns: int
    log: list[str] = field(default_factory=list)
    clock: DecisionClock | None = None
    unavailable: bool = False

    def __call__(self, intent: TradeIntent) -> NativeStageA:
        self.log.append("stage-a")
        if self.unavailable:
            raise NativeStageAUnavailable("the fixture producer is unavailable")
        timeframe = parse_timeframe(intent.timeframe)
        assert timeframe is not None
        now = self.now_utc_ns
        if self.clock is not None:
            read = self.clock.now_utc_ns()
            assert read is not None
            now = read
        return NativeStageA(
            series=(),
            decision_bars=(),
            instrument_references=(),
            mappings=self.mappings,
            bar_clock=BarClock(exchange_now_ms=now // 1_000_000, uncertainty_ms=0),
            timeframe=timeframe,
            method=self.method,
            derived=self.derived,
            now_utc_ns=now,
        )


class LoggedClock:
    """A DecisionClock that logs each read into a shared event log."""

    def __init__(self, log: list[str], readings: tuple[int | None, ...]) -> None:
        self.log, self.inner = log, FixedClock(readings)

    def now_utc_ns(self) -> int | None:
        self.log.append("pin")
        return self.inner.now_utc_ns()


class LoggedGuard:
    """A VirtualGuardSource that logs its snapshot reads into a shared event log."""

    def __init__(self, log: list[str], inner: VirtualGuardSource) -> None:
        self.log, self.inner = log, inner

    def ceilings(self) -> Any:
        return self.inner.ceilings()

    def guard_snapshot(self, canary: Any, canary_other_venues: Any) -> Any:
        self.log.append("guard")
        return self.inner.guard_snapshot(canary, canary_other_venues)


class LoggedLeverage:
    """A LeverageBoundSource that logs its reads into a shared event log."""

    def __init__(self, log: list[str], inner: LeverageBoundSource) -> None:
        self.log, self.inner = log, inner

    def leverage_bound(self, key: InstrumentKey) -> GuardLeverageBound:
        self.log.append("bound")
        return self.inner.leverage_bound(key)


class StampingLeverage:
    """A LeverageBoundSource that stamps its bound at a read of the decision clock, as a
    virtual producer deriving it at its own owned-clock read would."""

    def __init__(self, bound: GuardLeverageBound, clock: DecisionClock) -> None:
        self.bound, self.clock = bound, clock

    def leverage_bound(self, key: InstrumentKey) -> GuardLeverageBound:
        now = self.clock.now_utc_ns()
        assert now is not None
        assert key == self.bound.key
        return self.bound.model_copy(update={"as_of_utc_ns": now})


class _Forbidden:
    """Every port a reduction must never read: any call fails the test."""

    def _fail(self, name: str) -> Any:
        raise AssertionError(f"a reduction read {name}")

    def account(self, *args: object) -> Any:
        return self._fail(f"account {args}")

    def instrument(self, *args: object) -> Any:
        return self._fail(f"instrument {args}")

    def bracket_tables(self, *args: object) -> Any:
        return self._fail(f"bracket_tables {args}")

    def fee_rates(self, *args: object) -> Any:
        return self._fail(f"fee_rates {args}")

    def closed_bars(self, *args: object) -> Any:
        return self._fail(f"closed_bars {args}")

    def completeness(self, *args: object) -> Any:
        return self._fail(f"completeness {args}")

    async def depth(self, *args: object) -> Any:
        return self._fail(f"depth {args}")

    def segments(self, *args: object) -> Any:
        return self._fail(f"segments {args}")

    def as_of_utc_ns(self, *args: object) -> Any:
        return self._fail(f"as_of_utc_ns {args}")

    def quote(self, *args: object) -> Any:
        return self._fail(f"quote {args}")

    def funding(self, *args: object) -> Any:
        return self._fail(f"funding {args}")

    def operating(self, *args: object) -> Any:
        return self._fail(f"operating {args}")

    def activation(self, *args: object) -> Any:
        return self._fail(f"activation {args}")

    def global_quality(self, *args: object) -> Any:
        return self._fail(f"global_quality {args}")

    def integrity(self, *args: object) -> Any:
        return self._fail(f"integrity {args}")

    def outcomes(self, *args: object) -> Any:
        return self._fail(f"outcomes {args}")

    def live_authorization(self, *args: object) -> Any:
        return self._fail(f"live_authorization {args}")

    def venue_authorization(self, *args: object) -> Any:
        return self._fail(f"venue_authorization {args}")

    def ceilings(self, *args: object) -> Any:
        return self._fail(f"ceilings {args}")

    def facts(self, *args: object) -> Any:
        return self._fail(f"facts {args}")

    def guard_snapshot(self, *args: object) -> Any:
        return self._fail(f"guard_snapshot {args}")

    def leverage_bound(self, *args: object) -> Any:
        return self._fail(f"leverage_bound {args}")

    def __call__(self, *args: object) -> Any:
        return self._fail(f"Stage A {args}")


def _terms(policy: EvaluationPolicy, **changes: Any) -> PolicyTerms:
    """The settings-derived part of a fixture policy."""
    return PolicyTerms(
        method=policy.method,
        book_terms=policy.book_terms,
        intent_ttl_ns=policy.intent_ttl_ns,
        verdict_max_age_ns=policy.verdict_max_age_ns,
        max_guard_age_ns=policy.max_guard_age_ns,
        authority_margin_ns=policy.authority_margin_ns,
        stop_slippage_bps=policy.stop_slippage_bps,
        entry_slippage_bps=policy.entry_slippage_bps,
        funding_intervals=policy.funding_intervals,
        live_stage=policy.live_stage,
        downward_multipliers=policy.downward_multipliers,
        fence_margin=policy.fence_margin,
        fast=policy.fast,
        engine_version=policy.engine_version,
        gate_policy=policy.gate_policy,
        venue_terms=policy.venue_terms,
        **changes,
    )


def _stage_a(case: FamilyCase, **changes: Any) -> FixedStageA:
    return FixedStageA(
        derived=case[4],
        mappings=case[1].coin_mappings,
        method=case[5].method,
        now_utc_ns=case[1].now_utc_ns,
        **changes,
    )


def _virtual(case: FamilyCase) -> FixedVirtualGuard:
    policy = case[5]
    assert policy.ceiling is not None
    assert policy.guard is not None
    assert policy.guard_origin is not None
    assert type(policy.guard) is GuardFacts
    return FixedVirtualGuard(policy.ceiling, policy.guard, policy.guard_origin)


def _bounds(case: FamilyCase) -> StaticLeverage:
    bound = case[5].guard_leverage
    assert bound is not None
    return StaticLeverage({bound.key: bound})


def _guards(
    case: FamilyCase,
    virtual: VirtualGuardSource | None = None,
    leverage: LeverageBoundSource | None = None,
) -> GuardSources:
    book = case[0].book
    return GuardSources(
        virtual={book: _virtual(case) if virtual is None else virtual},
        virtual_leverage={book: _bounds(case) if leverage is None else leverage},
    )


def _collector(  # noqa: PLR0913 - one fixture rig with its optional replacements
    repository: MemoryRiskRepository,
    case: FamilyCase,
    *,
    venues: Mapping[VenueId, VenueSources] | None = None,
    clock: DecisionClock | None = None,
    stage_a: Callable[[TradeIntent], NativeStageA] | None = None,
    guards: GuardSources | None = None,
    authorization: FakeLiveAuthorization | None = None,
    terms: PolicyTerms | None = None,
    outcomes: OutcomeReader | None = None,
    book_stage_a: Callable[[RiskBook], NativeStageA] | None = None,
    quote_refresh: Callable[[InstrumentKey], Awaitable[None]] | None = None,
) -> RiskCollector:
    """The collector over the ports that answer ``case``'s facts (``book_stage_a``: the
    statistics producer of collect_book, none unless given)."""
    inputs, policy = case[1], case[5]
    return RiskCollector(
        repository,
        venues={BINANCE: venue_sources_of(inputs, BINANCE, policy.funding)}
        if venues is None
        else venues,
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=FixedClock((inputs.now_utc_ns,)) if clock is None else clock,
        terms=_terms(policy) if terms is None else terms,
        offline_limits=case[2],
        guards=_guards(case) if guards is None else guards,
        stage_a=_stage_a(case) if stage_a is None else stage_a,
        outcomes=outcomes,
        authorization=authorization,
        book_stage_a=book_stage_a,
        quote_refresh=quote_refresh,
    )


def _collect(
    repository: MemoryRiskRepository, collector: RiskCollector, intent: TradeIntent
) -> PreviewPacket:
    snapshot = repository.read(intent.book)
    assert snapshot is not None
    return asyncio.run(collector.collect(intent, snapshot.stamp))


def _referenced(case: FamilyCase) -> FamilyCase:
    """``case`` with the reference equity the collector supplies (F-R7-3: the stored state's
    reference capital, 10,000, when the book has no virtual account)."""
    return (*case[:5], replace(case[5], reference_equity=D(10_000)))


def _repository(case: FamilyCase, **changes: Any) -> MemoryRiskRepository:
    return _world(case, **changes)[0]


def _notes(answer: GateAnswer) -> tuple[str, ...]:
    """The gate notes of an answer (a collection fault is labelled DRY_RUN_FAULT/<stage>)."""
    gates = answer.verdict.gates
    assert gates is not None
    return gates.notes


# --- the ports --------------------------------------------------------------------------------


def _as_source(collector: RiskCollector) -> PreviewSource:
    return collector


def _as_account(owner: VirtualAccount) -> AccountReader:
    return owner


def _as_fees(owner: PaperConfigurationOwner) -> FeeSource:
    return owner


def _as_guard(owner: PaperGuardOwner) -> VirtualGuardSource:
    return owner


@pytest.mark.parametrize(
    ("protocol", "double"),
    [
        (QuoteReader, FakeQuoteReader()),
        (FundingReader, FakeFundingReader()),
        (VenueStatusReader, FakeVenueStatus()),
        (OperatingReader, FakeOperatingReader()),
        (LiveAuthorizationSource, FakeLiveAuthorization()),
        (DecisionClock, FixedClock((NOW_UTC_NS,))),
        (VirtualGuardSource, _virtual(entry_case())),
    ],
    ids=["quotes", "funding", "status", "operating", "authorization", "clock", "virtual"],
)
def test_each_collector_double_satisfies_its_protocol_with_the_same_parameters(
    protocol: type, double: object
) -> None:
    assert isinstance(double, protocol)
    for name, member in vars(protocol).items():
        if inspect.isfunction(member) and not name.startswith("_"):
            expected = list(inspect.signature(member).parameters)
            assert list(inspect.signature(getattr(type(double), name)).parameters) == expected


def test_the_collector_doubles_satisfy_their_ports_for_mypy_and_answer_what_they_hold() -> None:
    case = entry_case()
    market = case[1].markets[0]
    quotes: QuoteReader = FakeQuoteReader({market.key: quote_of(market)})
    funding: FundingReader = FakeFundingReader({row.key: row for row in case[5].funding})
    status: VenueStatusReader = FakeVenueStatus(case[1].venue_operating[0])
    operating: OperatingReader = FakeOperatingReader(case[1].operating, case[1].global_quality)
    consent: LiveAuthorizationSource = FakeLiveAuthorization()
    clock: DecisionClock = FixedClock((NOW_UTC_NS, None))
    virtual: VirtualGuardSource = _virtual(case)
    assert quotes.quote(market.key) == quote_of(market)
    assert quotes.quote(ETH) is None
    assert funding.funding(market.key) == case[5].funding[0]
    assert status.operating(BINANCE) == case[1].venue_operating[0]
    assert status.activation(BINANCE) is None
    assert (operating.operating(), operating.global_quality()) == (
        case[1].operating,
        case[1].global_quality,
    )
    assert (consent.live_authorization(), consent.venue_authorization(BINANCE)) == (None, None)
    assert (clock.now_utc_ns(), clock.now_utc_ns(), clock.now_utc_ns()) == (NOW_UTC_NS, None, None)
    assert virtual.guard_snapshot(None, None) == (case[5].guard, case[5].guard_origin)


def test_the_owned_sources_serve_their_ports_as_they_are() -> None:
    """The plan's projections: VirtualAccount is an AccountReader (C3), the configured paper
    fees a FeeSource, the paper guard a VirtualGuardSource (C3), the native risk listing an
    InstrumentSource, the synthetic tables a BracketReader, the owned clock a DecisionClock.
    The typed functions above prove the same for mypy."""
    for kind, port in (
        (VirtualAccount, AccountReader),
        (PaperConfigurationOwner, FeeSource),
        (PaperGuardOwner, VirtualGuardSource),
        (OwnedInstruments, InstrumentSource),
        (SyntheticBrackets, BracketReader),
        (RepositoryClock, DecisionClock),
    ):
        assert issubclass(kind, port), (kind, port)


def test_venue_sources_and_guard_sources_refuse_a_wrong_port() -> None:
    sources = venue_sources_of(entry_case()[1], BINANCE)
    with pytest.raises(TypeError, match="quotes is not the read port"):
        replace(sources, quotes=FakeFundingReader())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="integrity is not"):
        replace(sources, integrity=FakeQuoteReader())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="non-LIVE book"):
        GuardSources(virtual={RiskBook.LIVE: _virtual(entry_case())})
    with pytest.raises(TypeError, match="safe-box source"):
        GuardSources(live_facts=FakeQuoteReader())  # type: ignore[arg-type]
    quote = quote_of(entry_case()[1].markets[0])
    with pytest.raises(TypeError, match="exact L0 parts"):
        replace(quote, top=quote.volume)  # type: ignore[arg-type]


def test_policy_terms_refuse_values_the_evaluation_policy_refuses() -> None:
    terms = _terms(entry_case()[5])
    with pytest.raises(ValueError, match="nonnegative integer"):
        replace(terms, intent_ttl_ns=-1)
    with pytest.raises(ValueError, match="fence margin"):
        replace(terms, fence_margin=D(1))
    with pytest.raises(TypeError, match="exact settings-derived"):
        replace(terms, canary_other_venues="PAUSE")  # type: ignore[arg-type]


# --- the Binance-only answer ------------------------------------------------------------------


def _with_integrity(case: FamilyCase) -> FamilyCase:
    """The entry fixture whose market carries an integrity verdict (AMENDMENT 2)."""
    market = case[1].markets[0]
    fact = IntegrityFact(symbol=market.symbol, flagged=False, as_of_utc_ns=NOW_UTC_NS)
    inputs = case[1].model_copy(
        update={"markets": (market.model_copy(update={"integrity": fact}),)}
    )
    return (case[0], inputs, *case[2:])


@pytest.mark.parametrize("kind", ["entry", "protection", "integrity"])
def test_binance_only_answer_equals_the_existing_dry_run_on_the_same_fixtures(kind: str) -> None:
    """With Binance alone the collector recomposes exactly the packet the existing dry-run
    fixture hands the engine (MV:1406), so the answers are equal, field for field."""
    if kind == "protection":
        case = _referenced(management_case())
    else:
        case = _referenced(entry_case() if kind == "entry" else _with_integrity(entry_case()))
    baseline = _preview(_repository(case), Source(case), case[0])
    assert baseline.verdict.decision in APPROVED
    repository = _repository(case)
    clock, stage = FixedClock((case[1].now_utc_ns,)), _stage_a(case)
    collector = _collector(repository, case, clock=clock, stage_a=stage)
    assert _preview(repository, collector, case[0]) == baseline
    packet = _collect(repository, collector, case[0])
    assert packet.inputs == case[1]
    assert packet.policy == case[5]
    assert packet.limits is case[2]
    assert packet.derived is None
    assert packet.stage_a is not None
    assert packet.stage_a.derived is case[4]
    # Stage A's own owned-clock reading pins the moment: the decision clock is never read.
    assert (clock.reads, len(stage.log)) == (0, 2)


# --- every instrument of the book -------------------------------------------------------------

BTC, ETH, SOL, XRP = (InstrumentKey(USD, f"{coin}USDT") for coin in ("BTC", "ETH", "SOL", "XRP"))


def _held_case() -> tuple[FamilyCase, Any]:
    """A BTC entry on a book that holds an XRP position, a SOL working entry and an ETH
    reservation; the stored ledger holds the reservation."""
    btc = family_spec("BTC", CRYPTO)
    others = tuple(family_spec(coin, CRYPTO) for coin in ("ETH", "SOL", "XRP"))
    held = make_position(
        symbol="XRPUSDT",
        quantity=D(1),
        entry_price=D(100),
        stop_price=D(99),
        leverage=1,
        isolated_wallet=D(100),
        liquidation_price=D(".5"),
        trade_ref=None,
    )
    case = family_case(
        btc,
        price=D(100),
        extra_specs=others,
        prices={"ETH": D(100), "SOL": D(100), "XRP": D(100)},
        positions=(held,),
    )
    working = make_working_entry(symbol="SOLUSDT", quantity=D(".1"), price=D(100), stop_price=D(99))
    account = case[1].accounts[0].model_copy(update={"working_entries": (working,)})
    original = make_reservation(
        symbol="ETHUSDT",
        quantity=D(".2"),
        entry_price=D(100),
        stop_price=D(99),
        margin=D(10),
        trade_ref=None,
        valid_until_utc_ns=NOW_UTC_NS + 1_000_000_000,
    )
    ledger = reserve(
        empty_ledger(original.book), ReservationSpec(original, RiskScope.of_venue(BINANCE))
    ).ledger
    views = reservation_views(ledger).views
    assert {row.key for row in views} == {ETH}
    inputs = case[1].model_copy(update={"accounts": (account,), "reservations": views})
    return _referenced((case[0], inputs, *case[2:])), ledger


def test_the_candidate_and_every_held_instrument_are_collected_from_their_own_ports() -> None:
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    collector = _collector(repository, case, venues={BINANCE: sources})
    packet = _collect(repository, collector, case[0])
    candidate = case[0].instrument_key
    keys = sorted({candidate, ETH, SOL, XRP})
    quotes = sources.quotes
    assert isinstance(quotes, FakeQuoteReader)
    assert quotes.asked == keys
    inputs = packet.inputs
    for rows in (inputs.instruments, inputs.fees, inputs.markets, inputs.brackets):
        assert sorted(row.key for row in rows) == keys
    assert packet.policy is not None
    assert sorted(row.key for row in packet.policy.funding) == keys
    assert inputs.reservations == case[1].reservations
    assert inputs == case[1]
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes


@pytest.mark.parametrize(
    ("held", "missing", "codes"),
    [
        (ETH, "quote", (RiskCode.CALC_FAILURE,)),
        (ETH, "instrument", (RiskCode.INSTRUMENT_UNMAPPED,)),
        (SOL, "instrument", (RiskCode.INSTRUMENT_UNMAPPED,)),
        (XRP, "quote", (RiskCode.STALE_MARKET_DATA,)),
        (XRP, "instrument", (RiskCode.INSTRUMENT_UNMAPPED,)),
    ],
    ids=["reserved-quote", "reserved-instrument", "working-instrument", "held-quote",
         "held-instrument"],
)  # fmt: skip
def test_a_held_instrument_without_its_facts_rejects_the_entry_and_is_not_dropped(
    held: InstrumentKey, missing: str, codes: tuple[RiskCode, ...]
) -> None:
    """A book instrument whose facts cannot be read stays in the book; L0 then refuses the
    entry for that missing fact (its own code, an L0 verdict, not a collection or evaluation
    fault) rather than size it against a book that silently lost an instrument. (A resting
    entry is measured at its own order price, so only its filters are needed: see below.)"""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    if missing == "quote":
        quotes = sources.quotes
        assert isinstance(quotes, FakeQuoteReader)
        sources = replace(
            sources,
            quotes=FakeQuoteReader({k: v for k, v in quotes.quotes.items() if k != held}),
        )
    else:
        specs = tuple(spec for spec in case[1].instruments if spec.key != held)
        sources = replace(sources, instruments=FakeInstrumentSource(specs))
    collector = _collector(repository, case, venues={BINANCE: sources})
    packet = _collect(repository, collector, case[0])
    rows = packet.inputs.markets if missing == "quote" else packet.inputs.instruments
    assert held not in {row.key for row in rows}
    assert packet.inputs.accounts == case[1].accounts
    assert packet.inputs.reservations == case[1].reservations
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == codes
    assert not any(note.startswith("DRY_RUN_FAULT") for note in _notes(answer))
    assert answer.approval is None


def test_a_reservation_on_a_venue_that_is_not_connected_rejects_the_entry() -> None:
    """A reservation the stored ledger holds on Bybit, which is not connected: it stays in the
    book with no facts at all (no port of that venue exists to ask), so L0 refuses the entry;
    the account set stays Binance's and nothing of Bybit is synthesized."""
    case = _referenced(entry_case())
    original = make_reservation(
        symbol="ETHUSDT",
        venue=ContractVenue.BYBIT_LINEAR,
        quantity=D(".2"),
        entry_price=D(100),
        stop_price=D(99),
        margin=D(10),
        trade_ref=None,
        valid_until_utc_ns=NOW_UTC_NS + 1_000_000_000,
    )
    ledger = reserve(
        empty_ledger(original.book), ReservationSpec(original, RiskScope.of_venue(BYBIT))
    ).ledger
    views = reservation_views(ledger).views
    bybit = InstrumentKey(ContractVenue.BYBIT_LINEAR, "ETHUSDT")
    assert {row.key for row in views} == {bybit}
    repository = _repository(case, ledger=ledger)
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    collector = _collector(repository, case, venues={BINANCE: sources})
    packet = _collect(repository, collector, case[0])
    assert packet.inputs.reservations == views
    assert packet.inputs.accounts == case[1].accounts
    for rows in (packet.inputs.instruments, packet.inputs.fees, packet.inputs.markets):
        assert bybit not in {row.key for row in rows}
    quotes = sources.quotes
    assert isinstance(quotes, FakeQuoteReader)
    assert quotes.asked == [case[0].instrument_key]
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.INSTRUMENT_UNMAPPED,)
    assert answer.approval is None


def test_a_resting_entry_without_a_quote_stays_in_the_book_at_its_own_price() -> None:
    """L0 measures a working entry at its own order price, so an absent SOL quote does not
    refuse the BTC entry; the working entry is still in the book and still counted: the same
    entry on a book without it answers differently."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    quotes = sources.quotes
    assert isinstance(quotes, FakeQuoteReader)
    rest = {key: quote for key, quote in quotes.quotes.items() if key != SOL}
    sources = replace(sources, quotes=FakeQuoteReader(rest))
    collector = _collector(repository, case, venues={BINANCE: sources})
    packet = _collect(repository, collector, case[0])
    assert SOL not in {row.key for row in packet.inputs.markets}
    assert packet.inputs.accounts[0].working_entries == case[1].accounts[0].working_entries
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    account = case[1].accounts[0].model_copy(update={"working_entries": ()})
    assert type(account) is AccountState
    sources = replace(sources, account=FakeAccountReader({(RiskBook.PAPER, BINANCE): account}))
    without = _preview(repository, _collector(repository, case, venues={BINANCE: sources}), case[0])
    assert without.verdict.utilization != answer.verdict.utilization


@pytest.mark.parametrize("schedule", ["read", "never-read"])
def test_a_tradfi_instrument_carries_its_own_schedule_and_closes_without_a_reopening_move(
    schedule: str,
) -> None:
    """A TradFi instrument's market facts carry the segments of its own session group with
    the moment the schedule was read (both unknown when it never was, and L0 then closes the
    session). The reopening move has no producer yet, so even with its schedule the entry is
    refused STATS_UNAVAILABLE (fail closed)."""
    spec = family_spec("XAU", ContractFamily.TRADIFI_PERPETUAL)
    case = _referenced(family_case(spec, price=D(2000)))
    market = case[1].markets[0]
    assert market.sessions is not None
    repository = _repository(case)
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    if schedule == "never-read":
        sources = replace(sources, sessions=FakeSessionCalendar())
    collector = _collector(repository, case, venues={BINANCE: sources})
    packet = _collect(repository, collector, case[0])
    collected = packet.inputs.markets[0]
    if schedule == "read":
        assert collected == market
        assert collected.sessions_as_of_utc_ns == NOW_UTC_NS
    else:
        assert (collected.sessions, collected.sessions_as_of_utc_ns) == (None, None)
    assert packet.policy is not None
    assert packet.policy.open_move is None
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    closed = RiskCode.STATS_UNAVAILABLE if schedule == "read" else RiskCode.SESSION_CLOSED
    assert answer.verdict.reason_codes == (closed,)


# --- every connected venue (MV-0) -------------------------------------------------------------


def _bybit_account(as_of_utc_ns: int) -> AccountState:
    return AccountState(
        as_of_utc_ns=as_of_utc_ns,
        venue_id=BYBIT,
        durable=False,
        reconciled=True,
        pools=(make_pool(venue=ContractVenue.BYBIT_LINEAR, wallet_balance=D(5_000),
                         margin_balance=D(5_000), available_balance=D(5_000)),),
        positions=(),
        working_entries=(),
        modes=make_account().modes,
    )  # fmt: skip


def _bybit(account: AccountState) -> VenueSources:
    """A second connected venue whose only fact is its account."""
    empty = venue_sources_of(entry_case()[1].model_copy(update={"accounts": ()}), BYBIT)
    return replace(empty, account=FakeAccountReader({(RiskBook.PAPER, BYBIT): account}))


def _book_slots(case: FamilyCase) -> tuple[RiskState, ...]:
    """The state slots of ``case``'s book with Bybit connected: Binance's (the case's own),
    Bybit's (5,000) and the AGGREGATE slot (15,000), each fresh."""
    return (
        case[3],
        aggregate_slot(case, BYBIT, D(5_000)),
        aggregate_slot(case, None, D(15_000)),
    )


@pytest.mark.parametrize(
    ("age_s", "aggregate"), [(3600, D(10_000)), (0, D(15_000))], ids=["stale", "fresh"]
)
def test_a_stale_second_venue_contributes_nothing_and_the_entry_stays_binance_only(
    age_s: int, aggregate: Decimal
) -> None:
    """A Bybit account read an hour ago is carried as read (never dropped, never zeroed) and
    L0's rule MV-0 gives it 0 in the aggregate equity; a fresh one counts (the control). With
    Bybit connected the entry is decided on both layers (task MV14b: the aggregate keys, the
    book's Bybit and AGGREGATE slots, Bybit's operating row); a flat Bybit binds nothing, so the
    Binance entry's economics are the Binance-only answer either way. Without the aggregate keys
    the entry is not collected (fail closed)."""
    case = _referenced(entry_case())
    repository = _repository(case, states=_book_slots(case))
    alone = _preview(repository, _collector(repository, case), case[0])
    stale = _bybit_account(NOW_UTC_NS - age_s * 1_000_000_000)
    bybit = replace(_bybit(stale), status=FakeVenueStatus(make_venue_operating(venue_id=BYBIT)))
    venues = {BINANCE: venue_sources_of(case[1], BINANCE, case[5].funding), BYBIT: bybit}
    collector = _scoped(repository, case, venues=venues, aggregate=aggregate_policy())
    packet = _collect(repository, collector, case[0])
    assert packet.inputs.accounts == (*case[1].accounts, stale)
    terms = case[5].book_terms
    assert equity_for_sizing(packet.inputs, RiskScope.aggregate(), terms) == aggregate
    assert equity_for_sizing(case[1], RiskScope.aggregate(), terms) == D(10_000)
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision in APPROVED
    economics = (
        "decision",
        "reason_codes",
        "approved_quantity",
        "approved_notional_usd",
        "effective_leverage",
        "binding_constraint",
        "binding_scope",
    )
    assert all(getattr(answer.verdict, name) == getattr(alone.verdict, name) for name in economics)
    assert [
        use for use in answer.verdict.utilization if use.binding_scope is ScopeKind.VENUE
    ] == list(alone.verdict.utilization)
    unkeyed = _collector(repository, case, venues=venues)
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    with pytest.raises(CollectorUnavailable, match="aggregate keys"):
        asyncio.run(unkeyed.collect(case[0], snapshot.stamp))
    assert _preview(repository, unkeyed, case[0]).verdict.reason_codes == (RiskCode.CALC_FAILURE,)


def test_a_connected_venue_without_an_account_contributes_nothing() -> None:
    """MV-0: a connected Bybit whose account reader answers None (unknown) adds no account,
    never a synthesized zero one: the packet's accounts and the aggregate equity are the
    Binance-only ones. Bybit stays named in the AGGREGATE scope (task MV14b), so what it holds
    is unknown and the entry is refused NTC.VENUE_STATE_UNKNOWN, never sized as if Bybit were
    flat. (A venue that is not connected is never asked at all: the Binance-only rig above.)"""
    case = _referenced(entry_case())
    repository = _repository(case, states=_book_slots(case))
    silent = replace(_bybit(_bybit_account(NOW_UTC_NS)), account=FakeAccountReader({}))
    venues = {BINANCE: venue_sources_of(case[1], BINANCE, case[5].funding), BYBIT: silent}
    collector = _scoped(repository, case, venues=venues, aggregate=aggregate_policy())
    packet = _collect(repository, collector, case[0])
    assert packet.inputs.accounts == case[1].accounts
    assert {row.venue_id for row in packet.inputs.venue_operating} == {BINANCE}
    terms = case[5].book_terms
    assert equity_for_sizing(packet.inputs, RiskScope.aggregate(), terms) == D(10_000)
    assert packet.aggregate is not None
    assert packet.aggregate.venues == (BINANCE, BYBIT)
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.VENUE_STATE_UNKNOWN,)


# --- reductions (INV-20) ----------------------------------------------------------------------


REDUCTIONS = ("CLOSE", "REDUCE", "MOVE_PROTECTION", "CANCEL_ENTRY")


def _reduction(book: RiskBook, action: str) -> FamilyCase:
    """A reduction on ``book`` of ``_close_case``'s held .001 BTC long (stop 82,000): a CLOSE,
    a REDUCE of half, a protective stop move up to 82,500 (risk-reducing only because the own
    account holds that stop, so the collector's own-account view decides it), or the
    cancellation of a resting BTC entry the account holds."""
    case = _close_case(book)
    if action == "CLOSE":
        return case
    inputs = case[1]
    if action == "REDUCE":
        intent = make_intent(
            book=book,
            action="REDUCE",
            reduce_fraction="0.5",
            trade_ref=TRADE_ID,
            order_kind="MARKET",
            entry_price=None,
            time_in_force=None,
            sizing=None,
            protection=None,
            invalidation_price=None,
            leverage_request=None,
            margin_type_pref=None,
            timeframe=None,
        )
    elif action == "MOVE_PROTECTION":
        intent = make_intent(
            book=book,
            origin="MANUAL",
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
            action="MOVE_PROTECTION",
            trade_ref=TRADE_ID,
            order_kind=None,
            entry_price=None,
            time_in_force=None,
            sizing=None,
            invalidation_price=None,
            leverage_request=None,
            margin_type_pref=None,
            protection={
                "stop": {"trigger_price": "82500.00", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        )
    else:
        intent = protective("CANCEL_ENTRY", book=book)
        working = make_working_entry(symbol="BTCUSDT", client_order_id=CLIENT_ORDER_ID)
        account = inputs.accounts[0].model_copy(update={"working_entries": (working,)})
        inputs = inputs.model_copy(update={"accounts": (account,)})
    return (intent, inputs, *case[2:])


@dataclass
class Spies:
    calls: list[str] = field(default_factory=list)


@pytest.fixture
def spies(monkeypatch: pytest.MonkeyPatch) -> Spies:
    """Count every selection and composition call, keeping the originals."""
    found = Spies()
    for name in ("read_guard", "select_guard", "assemble_limits"):
        original = getattr(collector_module, name)

        def spy(*args: Any, _name: str = name, _original: Any = original, **kwargs: Any) -> Any:
            found.calls.append(_name)
            return _original(*args, **kwargs)

        monkeypatch.setattr(collector_module, name, spy)
    select = GuardRead.select

    def selected(self: GuardRead, **kwargs: Any) -> Any:
        found.calls.append("select")
        return select(self, **kwargs)

    monkeypatch.setattr(GuardRead, "select", selected)
    return found


def _never(what: str) -> Callable[..., Any]:
    def refuse(*args: object, **kwargs: object) -> Any:
        raise AssertionError(f"a reduction {what} {args} {kwargs}")

    return refuse


def _reducing_collector(
    repository: MemoryRiskRepository,
    case: FamilyCase,
    clock: DecisionClock,
    *,
    quote_refresh: Callable[[InstrumentKey], Awaitable[None]] | None = None,
) -> RiskCollector:
    """The collector of a reduction whose every port but its own venue's account is forbidden,
    with a second connected venue that must not be read at all."""
    book = case[0].book
    forbidden: Any = _Forbidden()
    ports: dict[str, Any] = dict.fromkeys(
        ("instruments", "brackets", "fees", "candles", "depth", "sessions", "quotes"), forbidden
    )
    ports.update(funding=forbidden, status=forbidden, integrity=forbidden)
    assert type(case[1].accounts[0]) is AccountState
    account = FakeAccountReader({(book, BINANCE): case[1].accounts[0]})
    sources = VenueSources(account=account, **ports)
    elsewhere = VenueSources(account=forbidden, **ports)
    virtual: dict[RiskBook, Any] = {} if book is RiskBook.LIVE else {book: forbidden}
    guards = GuardSources(
        live_ceilings=forbidden,
        live_facts=forbidden,
        live_leverage=forbidden,
        virtual=virtual,
        virtual_leverage=virtual,
    )
    return RiskCollector(
        repository,
        venues={BINANCE: sources, BYBIT: elsewhere},
        operating=forbidden,
        clock=clock,
        terms=_terms(case[5]),
        offline_limits=case[2],
        guards=guards,
        stage_a=forbidden,
        outcomes=forbidden,
        authorization=forbidden,
        quote_refresh=quote_refresh,
    )


@pytest.mark.parametrize("action", REDUCTIONS)
@pytest.mark.parametrize("book", ALL_BOOKS)
def test_a_reduction_reads_the_accounts_only_and_never_selects_a_guard_or_limits(
    book: RiskBook, action: str, spies: Spies, monkeypatch: pytest.MonkeyPatch
) -> None:
    """C4 open item E, re-proven on the production collector: with every market, guard,
    Stage A, operating and authorization port forbidden, a second venue that must not be read
    at all, and the stored book and its ledger forbidden too (P4:268: the position and
    reduce-only validity only), a CLOSE, REDUCE, protective stop move or CANCEL_ENTRY on every
    book is APPROVED and neither read_guard, select_guard, GuardRead.select nor
    assemble_limits runs."""
    case = _reduction(book, action)
    repository = _repository(case)
    snapshot = repository.read(book)
    assert snapshot is not None
    clock = FixedClock((NOW_UTC_NS,))
    collector = _reducing_collector(repository, case, clock)
    monkeypatch.setattr(repository, "read", _never("read the stored book"))
    monkeypatch.setattr(collector_module, "reservation_views", _never("read the ledger"))
    packet = asyncio.run(collector.collect(case[0], snapshot.stamp))
    assert (packet.limits, packet.policy, packet.derived, packet.stage_a) == (None,) * 4
    assert packet.inputs.accounts == case[1].accounts
    assert packet.inputs.now_utc_ns == NOW_UTC_NS
    # Nothing else was read: the global facts are explicitly UNKNOWN, never a favorable
    # default, and the packet claims no reservation, market or instrument.
    assert packet.inputs.operating.db_ok is None
    assert packet.inputs.reservations == ()
    assert packet.inputs.markets == ()
    assert packet.inputs.instruments == ()
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert spies.calls == []
    assert clock.reads == 2


@pytest.mark.parametrize("action", REDUCTIONS)
def test_a_reduction_is_answered_without_a_usable_owned_clock(action: str) -> None:
    """INV-20: L0 decides a reduction from the position alone, so an owned clock without a
    usable time does not refuse it (an entry is refused: see below). Its packet carries the
    unread moment 0, never host time."""
    case = _reduction(RiskBook.PAPER, action)
    repository = _repository(case)
    clock = FixedClock((None,))
    collector = _reducing_collector(repository, case, clock)
    packet = _collect(repository, collector, case[0])
    assert packet.inputs.now_utc_ns == 0
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert clock.reads == 2


def test_an_entry_reads_the_guard_and_composes_the_limits_once(spies: Spies) -> None:
    """The positive control of the reduction test: the same spies see an entry."""
    case = _referenced(entry_case())
    repository = _repository(case)
    answer = _preview(repository, _collector(repository, case), case[0])
    assert answer.verdict.decision in APPROVED
    assert spies.calls == ["read_guard", "select", "assemble_limits"]


# --- the moment -------------------------------------------------------------------------------


def _logged(case: FamilyCase, log: list[str]) -> VenueSources:
    """Ports that log the awaited depth read into ``log``."""
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    depth = sources.depth

    class LoggedDepth:
        async def depth(self, key: InstrumentKey) -> Any:
            log.append("depth")
            return await depth.depth(key)

    return replace(sources, depth=LoggedDepth())


@pytest.mark.parametrize("stage", ["stage-a", "own-clock"])
def test_the_moment_is_pinned_once_after_every_read(stage: str) -> None:
    """Stage A's own owned-clock reading pins the moment when Stage A is collected; without
    it the decision clock is read exactly once. Either way the pin follows the awaited depth
    read, the guard read (a virtual guard derives its facts at its own clock read) and the
    read of the candidate's leverage bound."""
    case = _referenced(entry_case())
    repository = _repository(case)
    log: list[str] = []
    later = NOW_UTC_NS + 1_000_000_000
    clock = LoggedClock(log, (later,))
    producer = _stage_a(case, log=log, unavailable=stage == "own-clock")
    collector = _collector(
        repository,
        case,
        venues={BINANCE: _logged(case, log)},
        clock=clock,
        stage_a=producer,
        guards=_guards(case, LoggedGuard(log, _virtual(case)), LoggedLeverage(log, _bounds(case))),
    )
    packet = _collect(repository, collector, case[0])
    if stage == "stage-a":
        assert log == ["depth", "guard", "bound", "stage-a"]
        assert packet.inputs.now_utc_ns == NOW_UTC_NS
    else:
        assert log == ["depth", "guard", "bound", "stage-a", "pin"]
        assert packet.inputs.now_utc_ns == later
        assert packet.stage_a is None
        assert packet.inputs.coin_mappings == ()
    assert packet.policy is not None
    assert packet.policy.guard_leverage == case[5].guard_leverage
    # Source times are kept as read, never restamped to the moment.
    assert packet.inputs.accounts[0].as_of_utc_ns == NOW_UTC_NS
    assert packet.inputs.markets == case[1].markets
    assert packet.policy is not None
    assert packet.policy.guard is not None
    assert packet.policy.guard.as_of_ns == NOW_UTC_NS


def test_a_leverage_bound_stamped_at_its_own_read_is_judged_at_the_later_pin() -> None:
    """A producer that stamps its bound at its own read of the advancing owned clock: read
    before the pin, the bound is current at the moment and selected; read after it, it would
    lie in the decision's future and be refused (guard_leverage None closes the entry)."""
    case = _referenced(entry_case())
    repository = _repository(case)
    later = NOW_UTC_NS + 1_000_000
    clock = FixedClock((NOW_UTC_NS, later))
    bound = case[5].guard_leverage
    assert bound is not None
    collector = _collector(
        repository,
        case,
        clock=clock,
        stage_a=_stage_a(case, unavailable=True),
        guards=_guards(case, leverage=StampingLeverage(bound, clock)),
    )
    packet = _collect(repository, collector, case[0])
    assert clock.reads == 2
    assert packet.inputs.now_utc_ns == later
    assert packet.policy is not None
    assert packet.policy.guard_leverage == bound  # stamped NOW_UTC_NS, 1 ms before the pin
    selection = collector_module.select_guard(
        RiskBook.PAPER,
        live_ceilings=None,
        live_facts=None,
        virtual_guard=_virtual(case),
        virtual_leverage=StampingLeverage(bound, FixedClock((later + 1,))),
        now_utc_ns=later,
        max_age_ns=case[5].max_guard_age_ns,
    )
    assert selection.guard is not None
    assert selection.leverage_bound(bound.key, now_utc_ns=later, max_age_ns=10**12) is None


def test_a_guard_derived_after_a_pinned_moment_would_be_refused() -> None:
    """Why the pin follows the guard read: facts derived later than the moment lie in the
    decision's future and are not selected (the collector never pins first)."""
    case = entry_case()
    read = collector_module.read_guard(
        RiskBook.PAPER, live_ceilings=None, live_facts=None, virtual_guard=_virtual(case)
    )
    assert read.select(now_utc_ns=NOW_UTC_NS, max_age_ns=3_000_000_000).guard is not None
    early = read.select(now_utc_ns=NOW_UTC_NS - 1, max_age_ns=3_000_000_000)
    assert (early.guard, early.note) == (None, "guard facts: PAPER unavailable (stale)")


def test_a_moved_book_or_an_unusable_clock_is_refused() -> None:
    case = _referenced(entry_case())
    repository = _repository(case)
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    moved = AdmissionStamp(RiskBook.PAPER, snapshot.stamp.revision + 1, snapshot.stamp.audit_head)
    collector = _collector(repository, case)
    with pytest.raises(CollectorUnavailable, match="moved"):
        asyncio.run(collector.collect(case[0], moved))
    no_time = _collector(
        repository, case, clock=FixedClock((None,)), stage_a=_stage_a(case, unavailable=True)
    )
    with pytest.raises(CollectorUnavailable, match="moment"):
        _collect(repository, no_time, case[0])
    answer = _preview(repository, no_time, case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)


@dataclass
class _Answering:
    """A read port that answers one fixed row (of another instrument) whatever key it is asked:
    an InstrumentSource, BracketReader, FeeSource or FundingReader."""

    row: Any

    def instrument(self, key: InstrumentKey) -> Any:
        del key
        return self.row

    def bracket_tables(self, key: InstrumentKey) -> Any:
        del key
        return (self.row,)

    def fee_rates(self, key: InstrumentKey) -> Any:
        del key
        return self.row

    def funding(self, key: InstrumentKey) -> Any:
        del key
        return self.row


def _as_eth(row: Any) -> Any:
    return row.model_copy(update={"symbol": "ETHUSDT"})


def _foreign_entry(port: str) -> tuple[FamilyCase, VenueSources, FakeLiveAuthorization | None]:
    """The PAPER entry (the LIVE one for the two LIVE switches) with ``port`` answering a row
    of ETHUSDT for the BTC candidate, or a fact of Bybit for Binance."""
    if port in ("activation", "authorization"):
        case = _referenced(_live())
    else:
        case = _referenced(entry_case())
    inputs, policy = case[1], case[5]
    sources = venue_sources_of(inputs, BINANCE, policy.funding)
    consent = None
    if port == "instrument":
        sources = replace(sources, instruments=_Answering(_as_eth(inputs.instruments[0])))
    elif port == "brackets":
        sources = replace(sources, brackets=_Answering(_as_eth(inputs.brackets[0])))
    elif port == "fees":
        sources = replace(sources, fees=_Answering(_as_eth(inputs.fees[0])))
    elif port == "funding":
        sources = replace(sources, funding=_Answering(_as_eth(policy.funding[0])))
    elif port == "account":
        bybit = _bybit_account(NOW_UTC_NS)
        sources = replace(sources, account=FakeAccountReader({(RiskBook.PAPER, BINANCE): bybit}))
    elif port == "operating":
        operating = inputs.venue_operating[0].model_copy(update={"venue_id": BYBIT})
        sources = replace(sources, status=FakeVenueStatus(operating))
    elif port == "activation":
        activation = inputs.venue_activations[0].model_copy(update={"venue_id": BYBIT})
        sources = replace(sources, status=FakeVenueStatus(inputs.venue_operating[0], activation))
    else:
        assert inputs.live_authorization is not None
        granted = inputs.venue_authorizations[0].model_copy(update={"venue_id": BYBIT})
        consent = FakeLiveAuthorization(inputs.live_authorization, {BINANCE: granted})
    return case, sources, consent


@pytest.mark.parametrize(
    ("port", "message"),
    [
        ("instrument", "another instrument"),
        ("brackets", "another instrument"),
        ("fees", "another instrument"),
        ("funding", "another instrument"),
        ("account", "another venue"),
        ("operating", "another venue"),
        ("activation", "another venue"),
        ("authorization", "another venue"),
    ],
)
def test_a_port_answering_another_instrument_or_venue_is_refused(port: str, message: str) -> None:
    """A port's answer must name what it was asked: a row of another instrument, or a fact of
    another venue, is refused rather than filed under the asked key (the engine then answers
    CALC_FAILURE), never silently dropped or kept."""
    case, sources, consent = _foreign_entry(port)
    repository = _repository(case)
    guards = None
    if case[0].book is RiskBook.LIVE:
        assert case[5].guard is None or type(case[5].guard) is GuardFacts
        live = StaticGuard(view=case[5].ceiling, snapshot=case[5].guard)
        guards = GuardSources(live_ceilings=live, live_facts=live, live_leverage=_bounds(case))
    collector = _collector(
        repository, case, venues={BINANCE: sources}, guards=guards, authorization=consent
    )
    with pytest.raises(CollectorUnavailable, match=message):
        _collect(repository, collector, case[0])
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert any("DRY_RUN_FAULT/collection" in note for note in _notes(answer))


# --- limits, codes and the reference equity ---------------------------------------------------


def test_a_working_value_above_his_ceiling_is_routed_into_the_verdict() -> None:
    """C4 open item D: assemble_limits' SYS.CLASS_VIOLATION reaches the verdict through
    EvaluationPolicy.gate_codes, with the offline set as a carrier that never approves."""
    case = _referenced(entry_case())
    assert case[5].ceiling is not None
    cap = case[5].ceiling.values[CeilingKey.RISK_PER_TRADE]
    assert type(cap) is Decimal
    state = case[3].model_copy(
        update={"working": case[3].working.model_copy(update={"risk_per_trade": cap * 2})}
    )
    case = (*case[:3], state, *case[4:])
    repository = _repository(case)
    collector = _collector(repository, case)
    packet = _collect(repository, collector, case[0])
    assert packet.policy is not None
    assert packet.policy.gate_codes == (RiskCode.CLASS_VIOLATION,)
    assert packet.limits is case[2]
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CLASS_VIOLATION in answer.verdict.reason_codes


def test_the_outcomes_of_the_book_are_collected_from_their_reader() -> None:
    """The closed trades the re-entry, loss-streak and Kelly rules read come from the injected
    OutcomeReader, asked for the intent's book (a SIMULATION trade is not PAPER's), in the
    reader's order. Two recent BTC losses risking less than the entry would make it a loss
    chase (INV_LOSS_CHASING); without them it is APPROVED. An answer of another type is
    refused."""
    case = _referenced(entry_case())
    intent, inputs = case[0], case[1]
    repository = _repository(case)
    alone = _preview(repository, _collector(repository, case), intent)
    assert alone.verdict.decision in APPROVED
    losses = tuple(
        make_outcome(
            trade_ref=f"trd_{index:026d}",
            symbol=intent.symbol,
            venue=intent.venue,
            quantity=D("0.0005"),
            risk_fraction=D("0.00001"),
            r_net=D(-1),
            pnl_net=D("-0.1"),
            opened_utc_ns=inputs.now_utc_ns - 120 * 1_000_000_000 + index,
            closed_utc_ns=inputs.now_utc_ns - 60 * 1_000_000_000 + index,
        )
        for index in (2, 1)
    )
    elsewhere = make_outcome(trade_ref=f"trd_{9:026d}", book=RiskBook.SIMULATION)
    reader = FakeOutcomeReader((losses[0], elsewhere, losses[1]))
    collector = _collector(repository, case, outcomes=reader)
    packet = _collect(repository, collector, intent)
    assert packet.inputs.outcomes == losses
    answer = _preview(repository, collector, intent)
    assert answer.verdict.reason_codes == (RiskCode.INV_LOSS_CHASING,)
    foreign = _collector(repository, case, outcomes=FakeOutcomeReader([cast("Any", intent)]))
    with pytest.raises(CollectorUnavailable, match="another type"):
        _collect(repository, foreign, intent)


def test_the_reference_equity_is_the_stored_state_reference_without_a_virtual_account() -> None:
    case = entry_case()
    ledger = case[3].ledger.model_copy(update={"reference_capital": D(12_345)})
    case = (*case[:3], case[3].model_copy(update={"ledger": ledger}), *case[4:])
    repository = _repository(case)
    packet = _collect(repository, _collector(repository, case), case[0])
    assert packet.policy is not None
    assert packet.policy.reference_equity == D(12_345)


@dataclass(frozen=True)
class _Payload:
    """The one field of a PaperConfigActivationPayload the collector reads."""

    selection: PaperFeeSelection


@dataclass(frozen=True)
class _FinalTime:
    """The one field of a PaperConfigFinalTime the collector reads."""

    activation_utc_ns: int


@dataclass
class _Configuration:
    """A registered paper configuration whose capture is ``view``; it records the captures.
    Only the Linux native factory can activate a real one (the native end-to-end test below),
    so the evidence shell holds stand-ins for the fields the collector does not read."""

    view: PaperConfigView
    captures: int = 0

    def capture(self) -> PaperConfigView:
        self.captures += 1
        return self.view


def _configuration(
    book: RiskBook,
    at: int,
    availability: PaperConfigAvailability = PaperConfigAvailability.ACTIVE,
) -> _Configuration:
    activation = PaperConfigActivation(
        payload=cast("Any", _Payload(_selection())), final_time=cast("Any", _FinalTime(at))
    )
    return _Configuration(
        PaperConfigView(
            book=book,
            availability=availability,
            activation=activation,
            unavailable_reason=None,
            closure=None,
            current_coordinate=PaperConfigCoordinate(book=book, revision=0, audit_head="0" * 64),
        )
    )


def _configured_world(
    case: FamilyCase, configuration: _Configuration, monkeypatch: pytest.MonkeyPatch
) -> tuple[MemoryRiskRepository, list[RiskBook]]:
    """``case``'s repository whose paper configuration is ``configuration`` for every book it
    is asked about (the books asked are recorded)."""
    repository = _repository(case)
    asked: list[RiskBook] = []

    def registered(book: RiskBook) -> Any:
        asked.append(book)
        return configuration

    monkeypatch.setattr(repository, "paper_configuration", registered)
    return repository, asked


def _model_terms(case: FamilyCase) -> PolicyTerms:
    """The terms of a configured fee model: no observation age on fees (EvaluationPolicy)."""
    gates = case[5].gate_policy
    assert gates is not None
    return replace(_terms(case[5]), gate_policy=replace(gates, fee_max_age_ns=None))


@pytest.mark.parametrize("rows", ["configured", "observed"])
def test_a_virtual_book_carries_its_configured_fee_model_and_l0_checks_each_fee_row(
    rows: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The selection its ACTIVE paper configuration activated, with that activation's original
    time, is bound into a PAPER policy (the commit requires it), so L0's model_fees_match checks
    every collected fee row against it: rows of that model at that time are APPROVED, rows of
    another time (the fixture's own observed rows) are refused CALC_FAILURE."""
    case = _referenced(entry_case())
    at = NOW_UTC_NS - 3_600 * 1_000_000_000
    configuration = _configuration(RiskBook.PAPER, at)
    repository, asked = _configured_world(case, configuration, monkeypatch)
    inputs = case[1]
    if rows == "configured":
        fees = tuple(row.model_copy(update={"as_of_utc_ns": at}) for row in inputs.fees)
        inputs = inputs.model_copy(update={"fees": fees})
    sources = venue_sources_of(inputs, BINANCE, case[5].funding)
    terms = _model_terms(case)
    collector = _collector(repository, case, venues={BINANCE: sources}, terms=terms)
    packet = _collect(repository, collector, case[0])
    assert packet.policy is not None
    assert packet.policy.paper_fee_selection == _selection()
    assert packet.policy.paper_fee_effective_at_utc_ns == at
    assert packet.inputs.fees == inputs.fees
    assert (asked, configuration.captures) == ([RiskBook.PAPER], 1)
    answer = _preview(repository, collector, case[0])
    if rows == "configured":
        assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
        assert not any(note.startswith("DRY_RUN_FAULT") for note in _notes(answer))


@pytest.mark.parametrize("state", ["UNAVAILABLE", "CLOSED", "another-book"])
def test_a_configuration_that_is_not_active_binds_no_fee_model(
    state: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only an ACTIVE capture of the book's own configuration is bound; an UNAVAILABLE or
    CLOSED one, or a capture of another book, leaves the policy without a fee model (and the
    configured rows then have no usable age, so L0 refuses an entry on them)."""
    case = _referenced(entry_case())
    if state == "another-book":
        configuration = _configuration(RiskBook.SIMULATION, NOW_UTC_NS)
    else:
        configuration = _configuration(RiskBook.PAPER, NOW_UTC_NS, PaperConfigAvailability(state))
    repository, asked = _configured_world(case, configuration, monkeypatch)
    packet = _collect(repository, _collector(repository, case), case[0])
    assert packet.policy is not None
    assert (packet.policy.paper_fee_selection, packet.policy.paper_fee_effective_at_utc_ns) == (
        None,
        None,
    )
    assert packet.policy == case[5]
    assert asked == [RiskBook.PAPER]


def test_live_never_reads_a_paper_fee_model(monkeypatch: pytest.MonkeyPatch) -> None:
    case, repository, collector, _status = _live_rig(None)
    configuration = _configuration(RiskBook.LIVE, NOW_UTC_NS)
    asked: list[RiskBook] = []

    def registered(book: RiskBook) -> Any:
        asked.append(book)
        return configuration

    monkeypatch.setattr(repository, "paper_configuration", registered)
    packet = _collect(repository, collector, case[0])
    assert packet.policy is not None
    assert packet.policy.paper_fee_selection is None
    assert (asked, configuration.captures) == ([], 0)


def test_terms_that_age_fees_by_observation_cannot_carry_a_configured_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The fixture terms age fees by observation (gate_policy.fee_max_age_ns): with a configured
    model bound, EvaluationPolicy refuses the pair, so the collection fails and the engine
    answers CALC_FAILURE; the model is never dropped to let the observation rule pass."""
    case = _referenced(entry_case())
    assert case[5].gate_policy is not None
    assert case[5].gate_policy.fee_max_age_ns is not None
    repository, _asked = _configured_world(
        case, _configuration(RiskBook.PAPER, NOW_UTC_NS), monkeypatch
    )
    collector = _collector(repository, case)
    with pytest.raises(ValueError, match="observation-age"):
        _collect(repository, collector, case[0])
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert any("DRY_RUN_FAULT/collection" in note for note in _notes(answer))


@pytest.mark.parametrize(
    "policy", [CanaryOtherVenues.PAUSE, CanaryOtherVenues.TRADE_AT_CAP, None], ids=str
)
def test_the_canary_policy_of_the_terms_scopes_the_canary_paper_copies(
    policy: CanaryOtherVenues | None,
) -> None:
    """C4 open item F: the collector hands SI28's canary.other_venues policy (PolicyTerms) to
    the guard read; PAPER copies the active live canary with exactly that scope, and reads
    the safe box for nothing else (no ceiling, no leverage bound)."""
    case = _referenced(entry_case())
    assert case[5].ceiling is not None
    repository = _repository(case)
    venues = dict(quiet_guard().venues)
    venues[BINANCE] = replace(venues[BINANCE], canary=_active_canary())
    copied = MappingProxyType({venue: facts.canary for venue, facts in venues.items()})
    live = StaticGuard(snapshot=quiet_guard(venues=venues))
    forbidden: Any = _Forbidden()
    virtual = StaticVirtualGuard(account=_account(), view=case[5].ceiling, steps=STEPS)
    guards = GuardSources(
        live_ceilings=forbidden,
        live_facts=live,
        live_leverage=forbidden,
        virtual={RiskBook.PAPER: virtual},
        virtual_leverage={RiskBook.PAPER: _bounds(case)},
    )
    terms = _terms(case[5], canary_other_venues=policy)
    collector = _collector(repository, case, guards=guards, terms=terms)
    packet = _collect(repository, collector, case[0])
    assert virtual.scopes == [policy]
    assert virtual.canaries == [copied]
    assert copied[BINANCE] == _active_canary()
    assert (live.facts_reads, live.ceiling_reads) == (1, 0)
    assert packet.policy is not None
    origin = packet.policy.guard_origin
    assert origin is not None
    assert (origin.canary_source, origin.canary_other_venues) == (CanarySource.SBOX_LAST, policy)


# --- LIVE -------------------------------------------------------------------------------------


def _live_rig(
    authorization: FakeLiveAuthorization | None,
) -> tuple[FamilyCase, MemoryRiskRepository, RiskCollector, FakeVenueStatus]:
    case = _referenced(_live())
    inputs, policy = case[1], case[5]
    repository = _repository(case)
    sources = venue_sources_of(inputs, BINANCE, policy.funding)
    status = sources.status
    assert isinstance(status, FakeVenueStatus)
    assert policy.guard is None or type(policy.guard) is GuardFacts
    live = StaticGuard(view=policy.ceiling, snapshot=policy.guard)
    guards = GuardSources(live_ceilings=live, live_facts=live, live_leverage=_bounds(case))
    collector = _collector(
        repository,
        case,
        venues={BINANCE: sources},
        guards=guards,
        authorization=authorization,
    )
    return case, repository, collector, status


def test_live_reads_its_switches_and_his_consent_from_their_own_sources() -> None:
    case, repository, collector, status = _live_rig(None)
    inputs = case[1]
    assert inputs.live_authorization is not None
    consent = FakeLiveAuthorization(
        inputs.live_authorization, {BINANCE: inputs.venue_authorizations[0]}
    )
    case, repository, collector, status = _live_rig(consent)
    packet = _collect(repository, collector, case[0])
    assert packet.inputs.live_authorization == inputs.live_authorization
    assert packet.inputs.venue_authorizations == inputs.venue_authorizations
    assert packet.inputs.venue_activations == inputs.venue_activations
    assert status.activation_reads == 1
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes


def test_live_without_his_consent_or_without_the_safe_box_is_refused() -> None:
    case, repository, collector, _status = _live_rig(None)
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIVE_NOT_AUTHORIZED in answer.verdict.reason_codes
    blind = _collector(repository, case, guards=GuardSources())
    packet = _collect(repository, blind, case[0])
    assert packet.policy is not None
    assert packet.policy.gate_codes == (RiskCode.GUARD_UNAVAILABLE,)
    assert (packet.policy.ceiling, packet.policy.guard) == (None, None)
    answer = _preview(repository, blind, case[0])
    assert RiskCode.GUARD_UNAVAILABLE in answer.verdict.reason_codes


def test_a_virtual_book_never_reads_the_live_switches() -> None:
    case = _referenced(entry_case())
    repository = _repository(case)
    sources = venue_sources_of(case[1], BINANCE, case[5].funding)
    status = sources.status
    assert isinstance(status, FakeVenueStatus)
    consent = FakeLiveAuthorization()
    collector = _collector(repository, case, venues={BINANCE: sources}, authorization=consent)
    _collect(repository, collector, case[0])
    assert (status.activation_reads, consent.reads) == (0, 0)


# --- collect_book (for Portfolio, task R11-C9) ------------------------------------------------


@dataclass
class FixedBookStageA:
    """A Stage A producer of a whole book (no candidate): the given derived graph and coin
    mappings at its own owned-clock moment (a reading of ``clock`` when one is given). It logs
    its calls and the books it was asked for."""

    derived: DerivedInputs
    mappings: tuple[CoinMappingFacts, ...]
    method: RiskMethod
    now_utc_ns: int
    log: list[str] = field(default_factory=list)
    books: list[RiskBook] = field(default_factory=list)
    clock: DecisionClock | None = None
    unavailable: bool = False

    def __call__(self, book: RiskBook) -> NativeStageA:
        self.log.append("book-stage-a")
        self.books.append(book)
        if self.unavailable:
            raise NativeStageAUnavailable("the fixture producer is unavailable")
        now = self.now_utc_ns
        if self.clock is not None:
            read = self.clock.now_utc_ns()
            assert read is not None
            now = read
        return NativeStageA(
            series=(),
            decision_bars=(),
            instrument_references=(),
            mappings=self.mappings,
            bar_clock=BarClock(exchange_now_ms=now // 1_000_000, uncertainty_ms=0),
            timeframe=Timeframe.H1,
            method=self.method,
            derived=self.derived,
            now_utc_ns=now,
        )


def _book_stage_a(case: FamilyCase, **changes: Any) -> FixedBookStageA:
    """The whole-book producer of ``case``: its derived graph and coin mappings at its moment."""
    supplied: dict[str, Any] = {
        "derived": case[4],
        "mappings": case[1].coin_mappings,
        "method": case[5].method,
        "now_utc_ns": case[1].now_utc_ns,
    }
    supplied.update(changes)
    return FixedBookStageA(**supplied)


def _book_graph(case: FamilyCase) -> DerivedInputs:
    """``case``'s derived graph with statistics of its own: a stress move of 0.25 for every coin
    and side (the fixture terms say 0.3) and ETH and SOL fully correlated (one cluster)."""
    derived = case[4]
    matrix = derived.cvar_model.matrix
    values = {pair: D(1) if pair == ("ETH", "SOL") else rho for pair, rho in matrix.values.items()}
    model = replace(derived.cvar_model, matrix=replace(matrix, values=values))
    moves = dict.fromkeys(derived.stress_moves, D(".25"))
    return replace(derived, cvar_model=model, stress_moves=moves)


@pytest.mark.parametrize("configured", ["none", "other"])
def test_collect_book_reads_every_book_instrument_with_the_statistics_of_an_entry(
    spies: Spies, configured: str
) -> None:
    """Every instrument of the book is read without a candidate, guard or limits, and the book
    terms carry the statistics of the book's own Stage A graph: its stress moves (0.25) and its
    clusters at the method's cluster_rho (ETH with SOL), with the configured ages. The
    configured statistics (none, as the composition root configures them, or other ones) are
    never returned; an entry collected over the same graph carries the same book terms."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    base = case[5].book_terms
    statistics = replace(base, stress_moves={}, clusters=())
    if configured == "other":
        everything = (("BTC", "ETH", "SOL", "XRP"),)
        statistics = replace(base, stress_moves=dict.fromkeys(base.stress_moves, D(".9")))
        statistics = replace(statistics, clusters=everything)
    graph = _book_graph(case)
    clock = FixedClock((NOW_UTC_NS,))
    entry = FixedStageA(
        derived=graph,
        mappings=case[1].coin_mappings,
        method=case[5].method,
        now_utc_ns=case[1].now_utc_ns,
    )
    stage = _book_stage_a(case, derived=graph)
    collector = _collector(
        repository,
        case,
        clock=clock,
        stage_a=entry,
        terms=_terms(replace(case[5], book_terms=statistics)),
        book_stage_a=stage,
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    inputs, terms = asyncio.run(collector.collect_book(RiskBook.PAPER, snapshot.stamp))
    assert terms == BookTerms(
        max_account_age_ns=base.max_account_age_ns,
        max_price_age_ns=base.max_price_age_ns,
        stress_moves=dict.fromkeys(base.stress_moves, D(".25")),
        clusters=(("BTC",), ("ETH", "SOL"), ("XRP",)),
    )
    assert len(terms.stress_moves) == 8  # BTC, ETH, SOL and XRP, each side
    assert sorted(row.key for row in inputs.markets) == [ETH, SOL, XRP]
    # The coin mappings are Stage A's own, as on an entry (the fixture maps every instrument).
    assert inputs == case[1].model_copy(
        update={
            "instruments": tuple(row for row in case[1].instruments if row.key != BTC),
            "brackets": tuple(row for row in case[1].brackets if row.key != BTC),
            "fees": tuple(row for row in case[1].fees if row.key != BTC),
            "markets": tuple(row for row in case[1].markets if row.key != BTC),
        }
    )
    assert inputs.coin_mappings == case[1].coin_mappings != ()
    assert (clock.reads, entry.log, stage.books, spies.calls) == (0, [], [RiskBook.PAPER], [])
    packet = _collect(repository, collector, case[0])
    assert packet.policy is not None
    assert packet.policy.book_terms == terms


def test_collect_book_pins_at_its_statistics_after_its_reads_and_refuses_a_moved_book() -> None:
    """The statistics are read after the awaited depth read of each book instrument with a
    quote (ETH, SOL, XRP), and their own owned-clock reading pins the moment, as on an entry:
    the decision clock is not read. A stamp the book has moved past is refused before any
    read."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    log: list[str] = []
    later = NOW_UTC_NS + 1_000_000_000
    clock = FixedClock((NOW_UTC_NS,))
    stage = _book_stage_a(case, log=log, clock=LoggedClock(log, (later,)))
    collector = _collector(
        repository, case, venues={BINANCE: _logged(case, log)}, clock=clock, book_stage_a=stage
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    inputs, _terms_of_book = asyncio.run(collector.collect_book(RiskBook.PAPER, snapshot.stamp))
    read = ["depth", "depth", "depth", "book-stage-a", "pin"]
    assert log == read
    assert (inputs.now_utc_ns, clock.reads) == (later, 0)
    stamp = snapshot.stamp
    moved = AdmissionStamp(RiskBook.PAPER, stamp.revision + 1, stamp.audit_head)
    with pytest.raises(CollectorUnavailable, match="moved"):
        asyncio.run(collector.collect_book(RiskBook.PAPER, moved))
    assert log == read


def _expiring(case: FamilyCase, repository: MemoryRiskRepository, log: list[str]) -> VenueSources:
    """``_logged`` ports whose first awaited depth read lets the held ETH reservation reach its
    TTL: the repository's own expiry tombstones it and moves the book by one revision."""
    sources = _logged(case, log)
    depth = sources.depth
    expiries: list[object] = []

    class ExpiringDepth:
        async def depth(self, key: InstrumentKey) -> Any:
            if not expiries:
                expiries.append(repository.expire_due(RiskBook.PAPER, NOW_UTC_NS + 1_000_000_000))
                assert expiries[0] is not None
            return await depth.depth(key)

    return replace(sources, depth=ExpiringDepth())


def test_collect_book_refuses_a_book_that_moves_during_its_reads() -> None:
    """The ledger and the accounts are read at the stamp before the awaited reads; when the
    book moves during them (the ETH reservation expires) the collection is refused after every
    read, never answered with the older ledger joined to the later facts and statistics.
    Collected again at the new stamp, the book no longer holds the reservation."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    log: list[str] = []
    stage = _book_stage_a(case, log=log)
    venues = {BINANCE: _expiring(case, repository, log)}
    collector = _collector(repository, case, venues=venues, book_stage_a=stage)
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    with pytest.raises(CollectorUnavailable, match="moved during the collection"):
        asyncio.run(collector.collect_book(RiskBook.PAPER, snapshot.stamp))
    assert log == ["depth", "depth", "depth", "book-stage-a"]
    moved = repository.read(RiskBook.PAPER)
    assert moved is not None
    assert moved.stamp.revision == snapshot.stamp.revision + 1
    inputs, _terms_of_book = asyncio.run(collector.collect_book(RiskBook.PAPER, moved.stamp))
    assert inputs.reservations == ()
    assert sorted(row.key for row in inputs.markets) == [SOL, XRP]


class _LookalikeStageA:
    """Every attribute of a retained Stage A, but not the exact record."""

    def __init__(self, retained: NativeStageA) -> None:
        for item in fields(retained):
            setattr(self, item.name, getattr(retained, item.name))


_BOOK_STATISTICS_FAULTS = {
    "no-source": "no statistics source",
    "unavailable": "statistics of the book are unavailable",
    "other-method": "statistics are of another method",
    "other-graph-method": "statistics graph is of another method",
    "lookalike": "another type",
}


@pytest.mark.parametrize("fault", sorted(_BOOK_STATISTICS_FAULTS))
def test_collect_book_refuses_a_book_without_its_own_statistics(fault: str) -> None:
    """No producer of the book's statistics (none is wired yet), an unavailable one, a record
    of another method, a graph built under another method while its record names the
    configured one (its clusters would be cut at another cluster_rho; L0 refuses that graph on
    an entry) or a record that only looks like Stage A: the collection is refused, never
    answered with the configured terms. Without a producer nothing is read at all."""
    case, ledger = _held_case()
    repository = _repository(case, ledger=ledger)
    log: list[str] = []
    stage = _book_stage_a(case, unavailable=fault == "unavailable")
    producer: Callable[[RiskBook], NativeStageA] | None = stage
    other = case[5].method.model_copy(update={"cluster_rho": D("0.95")})
    assert other != case[5].method == case[4].cvar_model.method
    if fault == "no-source":
        producer = None
    elif fault == "other-method":
        producer = _book_stage_a(case, method=other)
    elif fault == "other-graph-method":
        graph = replace(case[4], cvar_model=replace(case[4].cvar_model, method=other))
        producer = _book_stage_a(case, derived=graph)
    elif fault == "lookalike":

        def lookalike(book: RiskBook) -> NativeStageA:
            return cast("NativeStageA", _LookalikeStageA(stage(book)))

        producer = lookalike
    collector = _collector(
        repository, case, venues={BINANCE: _logged(case, log)}, book_stage_a=producer
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    with pytest.raises(CollectorUnavailable, match=_BOOK_STATISTICS_FAULTS[fault]):
        asyncio.run(collector.collect_book(RiskBook.PAPER, snapshot.stamp))
    assert log == ([] if fault == "no-source" else ["depth", "depth", "depth"])


def test_the_book_statistics_producer_is_callable_or_absent() -> None:
    case = entry_case()
    repository = _repository(case)
    with pytest.raises(TypeError, match="read ports"):
        _collector(repository, case, book_stage_a=cast("Any", "stage-a"))


# --- the owned projections --------------------------------------------------------------------


def _listed(world: Any) -> InstrumentRiskListing:
    """One real native risk read of the USD-M listing through the bundle's own client."""
    _serve(world)
    listing = _read(world)
    assert type(listing) is InstrumentRiskListing
    return listing


def test_owned_instruments_serve_the_retained_native_filters_while_their_scope_is_open() -> None:
    world = native_world()
    owned = OwnedInstruments(world.bundle.repository.market_source())
    assert owned.instrument(BTC) is None  # nothing was read yet
    listing = _listed(world)
    spec = owned.instrument(BTC)
    assert spec is not None
    assert spec == listing.spec("BTCUSDT")
    assert spec.as_of_utc_ns == listing.as_of_utc_ns  # the original time, never restamped
    assert owned.instrument(InstrumentKey(USD, "NOPEUSDT")) is None
    assert owned.instrument(InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")) is None
    # A failed refresh keeps the history but closes the scope: the projection says unknown.
    world.http.on("/fapi/v1/exchangeInfo", response({"symbols": "wrong-native-shape"}))
    with pytest.raises(MarketRestError):
        _read(world)
    assert world.source.reader.capture_risk_listing(USD) is not None
    assert owned.instrument(BTC) is None
    again = _listed(world).spec("BTCUSDT")
    assert again is not None
    assert again.as_of_utc_ns > spec.as_of_utc_ns
    assert owned.instrument(BTC) == again
    with pytest.raises(TypeError, match="market controller"):
        OwnedInstruments(world.bundle.repository)  # type: ignore[arg-type]


def test_synthetic_brackets_follow_each_instrument_family_and_carry_no_time() -> None:
    spec = family_spec("BTC", CRYPTO)
    brackets = SyntheticBrackets(FakeInstrumentSource((spec,)))
    assert brackets.bracket_tables(spec.key) == (synthetic_paper_table(spec.key, CRYPTO),)
    assert brackets.bracket_tables(spec.key)[0].as_of_utc_ns is None
    assert brackets.bracket_tables(InstrumentKey(USD, "ETHUSDT")) == ()


def _genesis(book: RiskBook = RiskBook.SIMULATION) -> GenesisWorld:
    """One real pending repository of ``book`` on the genesis clock (virtual_account_support's
    pending world, for another book)."""
    clock = GenesisClock()
    http = ScriptedTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS)
    http.respond_time()
    settings = BinanceReadSettings(
        futures_origin="https://genesis.example.invalid",
        clock_policy=ClockOffsetPolicy(sample_count=3),
        sync_clock_on_connect=False,
    )
    chosen = config(book=book)
    bundle = BinanceClockBundle(
        settings=settings,
        transport=http,
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=(),
        ledgers=(empty_ledger(book),),
        pending_virtual=(chosen,),
    )
    return GenesisWorld(clock, http, bundle, chosen, None)


def test_the_repository_clock_is_the_corrected_point_of_the_ephemeral_account() -> None:
    world = _genesis()
    clock = RepositoryClock(world.repo)
    assert clock.now_utc_ns() is None  # no sample yet: no corrected time
    world.initialize()
    account = world.owner.account(RiskBook.SIMULATION, BINANCE)
    assert account is not None
    assert clock.now_utc_ns() == account.as_of_utc_ns
    world.repo.clock_source().invalidate()
    assert clock.now_utc_ns() is None


# --- end to end on SIMULATION -----------------------------------------------------------------


@dataclass(frozen=True)
class SimulationRig:
    world: GenesisWorld
    collector: RiskCollector
    intent: TradeIntent
    account: AccountState


def _simulation() -> SimulationRig:
    """A real SIMULATION genesis behind the production collector: the ephemeral
    VirtualAccount is the account port, the synthetic tables the bracket port, the repository
    clock the moment, and a Stage A producer reads that same owned clock. The other ports
    answer the entry fixture retimed to the account's own corrected time."""
    world = _genesis()
    world.initialize()
    repository, owner = world.repo, world.owner
    account = owner.account(RiskBook.SIMULATION, BINANCE)
    assert account is not None
    moment = account.as_of_utc_ns
    paper = retimed_entry_case(entry_case(), now_utc_ns=moment - moment % 1_000_000)
    intent = paper[0].model_copy(update={"book": RiskBook.SIMULATION})
    inputs = paper[1].model_copy(update={"book": RiskBook.SIMULATION})
    sources = venue_sources_of(inputs, BINANCE, paper[5].funding)
    sources = replace(sources, account=owner, brackets=SyntheticBrackets(sources.instruments))
    clock = RepositoryClock(repository)
    case: FamilyCase = (intent, inputs, *paper[2:])
    assert paper[5].ceiling is not None
    virtual = StaticVirtualGuard(
        account=_account(RiskBook.SIMULATION, as_of_ns=moment),
        view=paper[5].ceiling,
        steps=STEPS,
    )
    bound = paper[5].guard_leverage
    assert bound is not None
    collector = RiskCollector(
        repository,
        venues={BINANCE: sources},
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=clock,
        terms=_terms(paper[5]),
        offline_limits=paper[2],
        guards=GuardSources(
            virtual={RiskBook.SIMULATION: virtual},
            virtual_leverage={RiskBook.SIMULATION: StaticLeverage({bound.key: bound})},
        ),
        stage_a=_stage_a(case, clock=clock),
    )
    return SimulationRig(world, collector, intent, account)


def test_dry_run_with_the_collector_end_to_end_on_simulation() -> None:
    """RiskEngine.dry_run over the production collector on a real SIMULATION genesis: the
    entry is APPROVED on the account's own corrected time and its starting equity."""
    rig = _simulation()
    repository = rig.world.repo
    packet = _collect(repository, rig.collector, rig.intent)
    assert packet.inputs.now_utc_ns == rig.account.as_of_utc_ns
    assert packet.inputs.accounts == (rig.account,)
    assert packet.policy is not None
    assert packet.policy.reference_equity == rig.world.config.starting_equity_usd == D(10_000)
    assert packet.policy.guard_origin is not None
    assert packet.policy.guard_origin.book is RiskBook.SIMULATION
    answer = asyncio.run(RiskEngine(repository, rig.collector).dry_run(rig.intent))
    assert answer.verdict.book is RiskBook.SIMULATION
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    assert answer.approval is None
    assert type(answer) is GateAnswer


def test_an_ephemeral_book_takes_its_virtual_starting_equity_as_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F-R7-3: the virtual starting equity of an ephemeral book is its reference, whatever its
    stored state says (here a stored reference that differs on purpose)."""
    rig = _simulation()
    repository = rig.world.repo
    read = repository.read

    def other_reference(book: RiskBook) -> BookSnapshot | None:
        snapshot = read(book)
        assert snapshot is not None
        states = tuple(
            state.model_copy(
                update={"ledger": state.ledger.model_copy(update={"reference_capital": D(12_345)})}
            )
            for state in snapshot.states
        )
        return replace(snapshot, states=states)

    monkeypatch.setattr(repository, "read", other_reference)
    packet = _collect(repository, rig.collector, rig.intent)
    assert packet.policy is not None
    assert packet.policy.reference_equity == rig.world.config.starting_equity_usd == D(10_000)


def test_dry_run_on_the_native_simulation_runtime_binds_its_own_guard_and_configured_fees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The production owners end to end on the native factory's SIMULATION runtime (Linux: the
    factory imports fcntl, and no platform skip hides that). The account port is its
    VirtualAccount, the fee port its PaperConfigurationOwner, the virtual guard its
    PaperGuardOwner (facts derived at its own owned-clock read, before the pin) and the moment
    its RepositoryClock. The guard selects at that moment, and the policy carries the active
    configuration's fee selection and activation time, which every collected fee row matches,
    so the entry is APPROVED. Without that binding the same configured rows have no
    observation age and are refused CALC_FAILURE. The virtual leverage-bound producer has no
    owner yet (HANDOFF), so the bound is the fixture's."""
    from tests.unit.ctl import test_paper_config_wiring as wiring  # noqa: PLC0415 - Linux only
    from trader.admin.ctl import virtual_account as native  # noqa: PLC0415 - Linux only

    book = RiskBook.SIMULATION
    args, _transport = wiring._args(book=book)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    repository = runtime.clock_bundle.repository
    configuration = repository.paper_configuration(book)
    guard = repository.paper_guard(book)
    assert configuration is not None
    assert guard is not None
    activation = configuration.capture().activation
    assert activation is not None
    selection, effective = activation.payload.selection, activation.final_time.activation_utc_ns
    clock = RepositoryClock(repository)
    moment = clock.now_utc_ns()
    assert moment is not None
    paper = retimed_entry_case(entry_case(), now_utc_ns=moment - moment % 1_000_000)
    intent = paper[0].model_copy(update={"book": book})
    inputs = paper[1].model_copy(update={"book": book})
    sources = venue_sources_of(inputs, BINANCE, paper[5].funding)
    sources = replace(
        sources,
        account=runtime.account,
        fees=configuration,
        brackets=SyntheticBrackets(sources.instruments),
    )
    case: FamilyCase = (intent, inputs, *paper[2:])
    bound = paper[5].guard_leverage
    assert bound is not None
    collector = RiskCollector(
        repository,
        venues={BINANCE: sources},
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=clock,
        terms=_model_terms(paper),
        offline_limits=paper[2],
        guards=GuardSources(
            virtual={book: guard}, virtual_leverage={book: StaticLeverage({bound.key: bound})}
        ),
        stage_a=_stage_a(case, clock=clock),
    )
    packet = _collect(repository, collector, intent)
    now = packet.inputs.now_utc_ns
    assert now >= moment
    policy = packet.policy
    assert policy is not None
    assert (policy.paper_fee_selection, policy.paper_fee_effective_at_utc_ns) == (
        selection,
        effective,
    )
    assert packet.inputs.fees
    for row in packet.inputs.fees:
        assert (row.maker_rate, row.taker_rate, row.as_of_utc_ns) == (
            selection.maker_rate,
            selection.taker_rate,
            effective,
        )
    assert policy.guard is not None
    assert policy.guard_origin is not None
    assert (policy.guard_origin.book, policy.guard_origin.source) == (
        book,
        GuardSource.VIRTUAL_ACCOUNT,
    )
    assert policy.ceiling == guard.ceilings()
    assert effective <= policy.guard.as_of_ns <= now
    answer = asyncio.run(RiskEngine(repository, collector).dry_run(intent))
    assert answer.verdict.book is book
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    monkeypatch.setattr(repository, "paper_configuration", lambda _book: None)
    unbound = asyncio.run(RiskEngine(repository, collector).dry_run(intent))
    assert unbound.verdict.reason_codes == (RiskCode.CALC_FAILURE,)


# --- the AGGREGATE scope of every connected venue (task MV14b) ---------------------------------


@dataclass
class FixedAggregateFacts:
    """An AggregateFactsReader answering fixed facts, logging each read."""

    holdings: tuple[CoinHolding, ...] = ()
    budget: FastBudget | None = None
    cleared: tuple[VenueId, ...] = ()
    log: list[str] = field(default_factory=list)

    def manual(self, book: RiskBook) -> tuple[CoinHolding, ...]:
        self.log.append(f"manual {book.value}")
        return self.holdings

    def fast_budget(self, book: RiskBook) -> FastBudget | None:
        self.log.append(f"fast {book.value}")
        return self.budget

    def pause_cleared(self, book: RiskBook) -> tuple[VenueId, ...]:
        self.log.append(f"cleared {book.value}")
        return self.cleared


def _two_venues(case: FamilyCase) -> dict[VenueId, VenueSources]:
    """Binance and Bybit connected, each answering its own part of ``case``."""
    inputs, funding = case[1], case[5].funding
    return {
        BINANCE: venue_sources_of(inputs, BINANCE, funding),
        BYBIT: venue_sources_of(inputs, BYBIT, funding),
    }


def _scoped(
    repository: MemoryRiskRepository,
    case: FamilyCase,
    *,
    venues: Mapping[VenueId, VenueSources],
    aggregate: AggregatePolicy | None,
    facts: FixedAggregateFacts | None = None,
) -> RiskCollector:
    """The rig's collector over ``venues``, with the aggregate keys and their facts reader."""
    inputs, policy = case[1], case[5]
    return RiskCollector(
        repository,
        venues=venues,
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=FixedClock((inputs.now_utc_ns,)),
        terms=_terms(policy),
        offline_limits=case[2],
        guards=_guards(case),
        stage_a=_stage_a(case),
        aggregate=aggregate,
        aggregate_facts=facts,
    )


def _aggregate_world(coin: str = "BTC", **changes: Any) -> tuple[FamilyCase, MemoryRiskRepository]:
    """A Binance entry in ``coin`` beside a connected Bybit (``aggregate_world``), in a
    repository holding the Binance, Bybit and AGGREGATE state slots."""
    case = aggregate_world(coin, **changes)
    slots = (
        case[3],
        aggregate_slot(case, BYBIT, D(1_000)),
        aggregate_slot(case, None, D(11_000)),
    )
    return case, _world(case, states=slots)[0]


def test_with_one_connected_venue_the_aggregate_keys_add_no_scope() -> None:
    """Binance alone: no scope, so the packet and the answer are the P4 ones byte for byte."""
    case = _referenced(entry_case())
    repository = _repository(case)
    facts = FixedAggregateFacts()
    venues = {BINANCE: venue_sources_of(case[1], BINANCE, case[5].funding)}
    scoped = _scoped(repository, case, venues=venues, aggregate=aggregate_policy(), facts=facts)
    packet = _collect(repository, scoped, case[0])
    assert packet.aggregate is None
    assert facts.log == []
    plain = _collector(repository, case)
    assert packet == _collect(repository, plain, case[0])
    assert _preview(repository, scoped, case[0]) == _preview(repository, plain, case[0])


def test_every_connected_venue_and_the_book_slots_form_the_scope_of_an_entry() -> None:
    case, repository = _aggregate_world()
    holdings = (CoinHolding(InstrumentKey(ContractVenue.BYBIT_LINEAR, "ETHUSDT"), "ETH"),)
    budget = FastBudget(
        max_trades=2,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(11_000),
        uses=(FastUse(venue=BYBIT, trades=1, day_loss_usd=D(1)),),
    )
    facts = FixedAggregateFacts(holdings, budget, (BYBIT,))
    policy = aggregate_policy()
    collector = _scoped(repository, case, venues=_two_venues(case), aggregate=policy, facts=facts)
    packet = _collect(repository, collector, case[0])
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    assert packet.aggregate == AggregateContext(
        policy=policy,
        venues=(BINANCE, BYBIT),
        states=snapshot.states,
        manual=holdings,
        fast=budget,
        pause_cleared=(BYBIT,),
    )
    assert facts.log == ["manual PAPER", "fast PAPER", "cleared PAPER"]
    assert {account.venue_id for account in packet.inputs.accounts} == {BINANCE, BYBIT}
    # Without a facts reader: no manual trade, an unknown FAST budget, nothing cleared.
    bare = _scoped(repository, case, venues=_two_venues(case), aggregate=policy)
    scope_of_bare = _collect(repository, bare, case[0]).aggregate
    assert scope_of_bare is not None
    assert (scope_of_bare.manual, scope_of_bare.fast, scope_of_bare.pause_cleared) == (
        (),
        None,
        (),
    )
    # Without the aggregate keys two connected venues fail closed: no entry is collected (the
    # VENUE layer alone never decides it), and no aggregate fact is read.
    facts.log.clear()
    unkeyed = _scoped(repository, case, venues=_two_venues(case), aggregate=None, facts=facts)
    with pytest.raises(CollectorUnavailable, match="aggregate keys"):
        asyncio.run(unkeyed.collect(case[0], snapshot.stamp))
    assert facts.log == []


def test_the_collector_decides_both_layers_through_the_engine() -> None:
    """RiskEngine.dry_run end to end with the RiskCollector on two venues: Bybit holds BTC, so
    the scoped collector's Binance BTC entry is refused by the one-bet rule and its ETH entry is
    approved; without the aggregate keys the entry is refused CALC_FAILURE (the collection
    fails closed), never the venue's own P4 approval."""
    case, repository = _aggregate_world(held=(aggregate_btc_long(D(1)),))
    venues = _two_venues(case)
    refused = _preview(
        repository, _scoped(repository, case, venues=venues, aggregate=aggregate_policy()), case[0]
    )
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert refused.verdict.reason_codes == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    eth, eth_repository = _aggregate_world("ETH", held=(aggregate_btc_long(D(1)),))
    scoped = _scoped(eth_repository, eth, venues=_two_venues(eth), aggregate=aggregate_policy())
    assert _preview(eth_repository, scoped, eth[0]).verdict.decision in APPROVED
    unkeyed = _preview(
        repository, _scoped(repository, case, venues=venues, aggregate=None), case[0]
    )
    assert unkeyed.verdict.decision is VerdictDecision.REJECTED
    assert unkeyed.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert _notes(unkeyed) == (
        "DRY_RUN_FAULT/collection: fault identity hash, not source evidence",
    )


def test_an_unreadable_connected_venue_stays_in_the_scope_and_refuses_the_entry() -> None:
    """Bybit connected with its operating row but an account reader that answers None: its
    account is not synthesized (the packet holds Binance's alone) and it stays named in the
    scope, so what it holds is unknown and the entry is refused NTC.VENUE_STATE_UNKNOWN, never
    sized as if Bybit were flat. Read, the same Bybit lets the entry pass (the control)."""
    case, repository = _aggregate_world()
    venues = _two_venues(case)
    read = _scoped(repository, case, venues=venues, aggregate=aggregate_policy())
    assert _preview(repository, read, case[0]).verdict.decision in APPROVED
    silent = {**venues, BYBIT: replace(venues[BYBIT], account=FakeAccountReader({}))}
    collector = _scoped(repository, case, venues=silent, aggregate=aggregate_policy())
    packet = _collect(repository, collector, case[0])
    assert packet.aggregate is not None
    assert packet.aggregate.venues == (BINANCE, BYBIT)
    assert {account.venue_id for account in packet.inputs.accounts} == {BINANCE}
    assert {row.venue_id for row in packet.inputs.venue_operating} == {BINANCE, BYBIT}
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.VENUE_STATE_UNKNOWN,)


def test_a_reduction_reads_no_aggregate_fact_and_carries_no_scope() -> None:
    case = _close_case(RiskBook.PAPER)
    repository = _repository(case)
    facts = FixedAggregateFacts()
    venues = {
        BINANCE: venue_sources_of(case[1], BINANCE, case[5].funding),
        BYBIT: _bybit(_bybit_account(NOW_UTC_NS)),
    }
    collector = _scoped(repository, case, venues=venues, aggregate=aggregate_policy(), facts=facts)
    close = protective("CLOSE")
    packet = _collect(repository, collector, close)
    assert packet.aggregate is None
    assert facts.log == []


@pytest.mark.parametrize(
    "facts",
    [
        FixedAggregateFacts(cleared=(VenueId.OKX,)),
        FixedAggregateFacts(holdings=cast("Any", ("BTC",))),
        FixedAggregateFacts(budget=cast("Any", D(2))),
        FixedAggregateFacts(cleared=cast("Any", [BYBIT])),
    ],
    ids=["unconnected-venue-cleared", "holding-not-a-coin-holding", "budget-of-a-type", "list"],
)
def test_aggregate_facts_that_do_not_form_a_scope_fail_the_collection(
    facts: FixedAggregateFacts,
) -> None:
    case, repository = _aggregate_world()
    collector = _scoped(
        repository, case, venues=_two_venues(case), aggregate=aggregate_policy(), facts=facts
    )
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    with pytest.raises(CollectorUnavailable):
        asyncio.run(collector.collect(case[0], snapshot.stamp))
    answer = asyncio.run(RiskEngine(repository, collector).dry_run(case[0]))
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == ("DRY_RUN_FAULT/collection: fault identity hash, not source evidence",)


def test_the_collector_refuses_aggregate_ports_of_another_type() -> None:
    case, repository = _aggregate_world()
    venues = _two_venues(case)
    with pytest.raises(TypeError, match="read ports their slots name"):
        _scoped(repository, case, venues=venues, aggregate=cast("Any", {"one": True}))
    with pytest.raises(TypeError, match="read ports their slots name"):
        _scoped(
            repository,
            case,
            venues=venues,
            aggregate=aggregate_policy(),
            facts=cast("Any", object()),
        )
    assert isinstance(FixedAggregateFacts(), AggregateFactsReader)


@pytest.mark.parametrize("action", REDUCTIONS)
@pytest.mark.parametrize("book", ALL_BOOKS)
def test_native_quote_refresh_is_never_entered_for_any_reduction(
    book: RiskBook, action: str
) -> None:
    """Collector MODEL seam: INV20 does not borrow any quote/Hub read."""
    case = _reduction(book, action)
    repository = _repository(case)
    snapshot = repository.read(book)
    assert snapshot is not None
    calls: list[InstrumentKey] = []

    async def forbidden(key: InstrumentKey) -> None:
        calls.append(key)
        raise AssertionError("INV20 must return before native refresh")

    collector = _reducing_collector(
        repository, case, FixedClock((NOW_UTC_NS,)), quote_refresh=forbidden
    )
    packet = asyncio.run(collector.collect(case[0], snapshot.stamp))
    assert calls == []
    assert packet.inputs.accounts == case[1].accounts
    assert packet.inputs.markets == packet.inputs.instruments == ()
    assert (packet.limits, packet.policy, packet.derived, packet.stage_a) == (None,) * 4


@pytest.mark.parametrize("cancelled", [False, True], ids=["read-error", "cancelled"])
def test_native_quote_refresh_failure_preserves_original_before_quote_or_depth(
    cancelled: bool,
) -> None:
    """Collector MODEL seam: a failed awaited refresh never reads a favorable cache.

    This controls sequencing and firstcause only; no MODEL callback issues a Hub
    record or qualifies the native Source/financial graph.
    """
    case = _referenced(entry_case())
    repository = _repository(case)
    key = case[0].instrument_key
    calls: list[object] = []
    error = (
        asyncio.CancelledError("original refresh cancellation")
        if cancelled
        else RuntimeError("original refresh failure")
    )
    original = venue_sources_of(case[1], BINANCE, case[5].funding)

    class MustNotRead:
        def quote(self, actual: InstrumentKey) -> MarketQuote | None:
            calls.append(actual)
            raise AssertionError("quote ran after failed refresh")

    async def refresh(actual: InstrumentKey) -> None:
        calls.append("refresh")
        assert actual == key
        raise error

    collector = _collector(
        repository,
        case,
        venues={BINANCE: replace(original, quotes=MustNotRead())},
        quote_refresh=refresh,
    )
    with pytest.raises(type(error)) as caught:
        asyncio.run(collector._instrument(key))
    assert caught.value is error
    assert calls == ["refresh"]


def test_native_quote_refresh_finishes_before_original_quote_and_keeps_source_times() -> None:
    """Collector MODEL seam: actual source fields are copied without restamping."""
    case = _referenced(entry_case())
    repository = _repository(case)
    key = case[0].instrument_key
    expected = quote_of(case[1].markets[0])
    calls: list[str] = []
    original = venue_sources_of(case[1], BINANCE, case[5].funding)

    class CompletedQuote:
        def quote(self, actual: InstrumentKey) -> MarketQuote:
            assert actual == key
            assert calls == ["refresh-enter", "refresh-complete"]
            calls.append("quote")
            return expected

    async def refresh(actual: InstrumentKey) -> None:
        assert actual == key
        calls.append("refresh-enter")
        await asyncio.sleep(0)
        calls.append("refresh-complete")

    collector = _collector(
        repository,
        case,
        venues={BINANCE: replace(original, quotes=CompletedQuote())},
        quote_refresh=refresh,
    )
    market = asyncio.run(collector._instrument(key))[3]
    assert market is not None
    assert market.last_price == expected.last_price
    assert market.last_price_as_of_utc_ns == expected.last_price_as_of_utc_ns
    assert market.liquidity.volume == expected.volume
    assert calls == ["refresh-enter", "refresh-complete", "quote"]


def test_new_refresh_function_code_donation_refuses_before_donor_and_restores() -> None:
    """MODEL metadata control on the original collector seam, not Hub issuance."""
    case = _referenced(entry_case())
    repository = _repository(case)
    key = case[0].instrument_key
    calls: list[str] = []

    async def refresh(_key: InstrumentKey) -> None:
        calls.append("refresh")

    async def donor(_key: InstrumentKey) -> None:
        calls.append("donor")

    collector = _collector(repository, case, quote_refresh=refresh)
    code = refresh.__code__
    try:
        refresh.__code__ = donor.__code__
        with pytest.raises(CollectorUnavailable, match="NATIVE_QUOTE_CALLBACK_CHANGED"):
            asyncio.run(collector._instrument(key))
        assert calls == []
    finally:
        refresh.__code__ = code
    assert asyncio.run(collector._instrument(key))[3] is not None
    assert calls == ["refresh"]

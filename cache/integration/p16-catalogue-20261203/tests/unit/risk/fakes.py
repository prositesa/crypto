"""In-memory fakes of every port of the risk engine (Phase 4, task R3; reused by later tasks).

Each fake holds what a test gives it and answers from it; nothing is computed. Per-instrument
answers are keyed by ``InstrumentKey`` and the account by book and venue (multi-venue task MV1),
as the ports are. The memory store
and the audit sink can be told to fail, so the engine's fault paths can be driven (plan tasks R8
and R11). ``tests/unit/risk/test_inputs.py`` proves that each fake satisfies its Protocol, both
for mypy (a typed assignment) and at run time (``isinstance`` and the parameter names).

The guard doubles of task R11-C4 (``StaticGuard``, ``StaticVirtualGuard``, ``StaticLeverage``,
``StaticAuthorities``) are proven against their Protocols in ``test_guard_selection.py``.
``StaticGuard`` is the R11 stand-in for SI6's frozen FakeGuard (decision D2): it answers from a
fixed view and snapshot, by default the quiet SI0 builders of ``state_support.guard`` and
``test_ceilings._ceiling``, which cite the same ceiling set.

The collector doubles of task R11-C5 (``FakeQuoteReader``, ``FakeFundingReader``,
``FakeVenueStatus``, ``FakeOperatingReader``, ``FakeLiveAuthorization``, ``FixedClock``,
``FixedVirtualGuard``) and ``venue_sources_of``, which splits one RiskInputs fixture into the
read ports of one venue, are proven against their Protocols in ``test_collector.py``.

The evaluate doubles of task R11-C7 (``CountingReservationIds``, ``TapSpy``) are proven
against their Protocols in ``test_engine_evaluate.py``.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from tests.unit.risk.state_support import guard as quiet_guard
from tests.unit.risk.test_ceilings import _ceiling as quiet_ceiling
from trader.risk.engine import DerivedReservationIds
from trader.risk.inputs import MarketQuote, VenueSources
from trader.risk.memory_store import AdmissionStamp
from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import SessionGroup
from trader_domain.guard_wire import CanaryFacts, CeilingView, GuardFacts, RegisteredAuthority
from trader_domain.risk_ceilings import PaperAccount, PaperSteps, paper_guard_snapshot
from trader_domain.risk_inputs import (
    AccountState,
    BracketTable,
    CanaryOtherVenues,
    CanarySource,
    DepthSample,
    FeeRates,
    FundingSample,
    GlobalQuality,
    GuardLeverageBound,
    GuardOrigin,
    InstrumentRiskSpec,
    IntegrityFact,
    LiveAuthorization,
    MarketFacts,
    OperatingFacts,
    RiskInputs,
    SeriesCompleteness,
    SessionSegment,
    TradeOutcome,
    VenueActivationFacts,
    VenueAuthorization,
    VenueOperatingFacts,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError, GateAnswer, GuardUnavailable, RiskStoreError
from trader_domain.risk_records import GENESIS_HASH, ChainedRecord, JsonObject, ScenarioSetRecord
from trader_domain.risk_verdict import FeasibilityAnswer
from trader_domain.venues import InstrumentKey, VenueId, venue_of


@dataclass
class FakeAccountReader:
    """``AccountReader`` over a mapping of (book, venue) to account (a missing pair reads as
    None)."""

    accounts: Mapping[tuple[RiskBook, VenueId], AccountState] = field(default_factory=dict)

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        """The account given for ``book`` on ``venue``, or None."""
        return self.accounts.get((book, venue))


@dataclass
class FakeInstrumentSource:
    """``InstrumentSource`` over a list of specs."""

    specs: Sequence[InstrumentRiskSpec] = ()

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The spec of the instrument ``key``, or None."""
        return next((spec for spec in self.specs if spec.key == key), None)


@dataclass
class FakeBracketReader:
    """``BracketReader`` over a list of tables."""

    tables: Sequence[BracketTable] = ()

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """Every table of the instrument ``key``."""
        return tuple(table for table in self.tables if table.key == key)


@dataclass
class FakeFeeSource:
    """``FeeSource`` over a list of fee rates."""

    rates: Sequence[FeeRates] = ()

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """The fees of the instrument ``key``, or None."""
        return next((item for item in self.rates if item.key == key), None)


@dataclass
class FakeCandleReader:
    """``CandleReader`` over closed bars and completeness records keyed by instrument and
    frame."""

    bars: Mapping[tuple[InstrumentKey, Timeframe], Sequence[Candle]] = field(default_factory=dict)
    series: Mapping[tuple[InstrumentKey, Timeframe], SeriesCompleteness] = field(
        default_factory=dict
    )

    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        """The newest ``limit`` bars given for the series, oldest first."""
        given = tuple(self.bars.get((key, timeframe), ()))
        return given[-limit:] if limit > 0 else ()

    def completeness(self, key: InstrumentKey, timeframe: Timeframe) -> SeriesCompleteness | None:
        """The completeness given for the series, or None."""
        return self.series.get((key, timeframe))


@dataclass
class FakeDepthSource:
    """``DepthSource`` over samples keyed by instrument; it counts the calls."""

    samples: Mapping[InstrumentKey, DepthSample] = field(default_factory=dict)
    calls: int = 0

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        """The sample of the instrument ``key``, or None."""
        self.calls += 1
        return self.samples.get(key)


@dataclass
class FakeSessionCalendar:
    """``SessionCalendar`` over segments by group and the moment of the schedule."""

    by_group: Mapping[SessionGroup, tuple[SessionSegment, ...]] = field(default_factory=dict)
    read_utc_ns: int | None = None

    def segments(self, group: SessionGroup) -> tuple[SessionSegment, ...] | None:
        """The segments of ``group``, or None when the schedule was never read or lacks it."""
        if self.read_utc_ns is None:
            return None
        return self.by_group.get(group)

    def as_of_utc_ns(self) -> int | None:
        """When the schedule was read."""
        return self.read_utc_ns


@dataclass
class FakeOutcomeReader:
    """``OutcomeReader`` over a list of outcomes of any book."""

    items: Sequence[TradeOutcome] = ()

    def outcomes(self, book: RiskBook) -> tuple[TradeOutcome, ...]:
        """The outcomes of ``book``, in the order given."""
        return tuple(item for item in self.items if item.book is book)


@dataclass
class FakeIntegritySource:
    """``IntegritySource`` over facts keyed by instrument."""

    facts: Mapping[InstrumentKey, IntegrityFact] = field(default_factory=dict)

    def integrity(self, key: InstrumentKey) -> IntegrityFact | None:
        """The fact of the instrument ``key``, or None."""
        return self.facts.get(key)


@dataclass
class MemoryRiskStore:
    """``RiskStore`` in memory (never durable); ``failing`` makes every call raise."""

    states: dict[RiskBook, JsonObject] = field(default_factory=dict)
    scenario_sets: dict[str, ScenarioSetRecord] = field(default_factory=dict)
    failing: bool = False

    def _check(self) -> None:
        if self.failing:
            raise RiskStoreError("the memory store is told to fail")

    def is_durable(self) -> bool:
        """A memory store does not survive a restart."""
        return False

    def load(self, book: RiskBook) -> JsonObject | None:
        """The state saved for ``book``, or None."""
        self._check()
        return self.states.get(book)

    def save(self, book: RiskBook, state: JsonObject) -> None:
        """Keep ``state`` for ``book``."""
        self._check()
        self.states[book] = state

    def scenario_set(self, scenario_set_hash: str) -> ScenarioSetRecord | None:
        """The scenario set kept under the hash, or None."""
        self._check()
        return self.scenario_sets.get(scenario_set_hash)

    def keep_scenario_set(self, record: ScenarioSetRecord) -> None:
        """Keep a scenario set once under its hash."""
        self._check()
        self.scenario_sets.setdefault(record.scenario_set_hash, record)


@dataclass
class MemoryAuditSink:
    """``AuditSink`` in memory: appends sealed records that link to the head; ``failing`` makes
    every append raise."""

    records: list[ChainedRecord] = field(default_factory=list)
    failing: bool = False

    def head_hash(self) -> str:
        """The hash of the last record, or the genesis hash."""
        return self.records[-1].record_hash if self.records else GENESIS_HASH

    def append(self, record: ChainedRecord) -> None:
        """Append ``record`` if it is sealed and links to the head."""
        if self.failing:
            raise AuditWriteError("the memory sink is told to fail")
        try:
            record.verify()
        except ValueError:
            raise AuditWriteError("the record does not match its hash") from None
        if record.prev_hash != self.head_hash():
            raise AuditWriteError("the record does not link to the head")
        self.records.append(record)


@dataclass
class FakeRiskGate:
    """``RiskGate`` that answers with what it was given and records the intents it saw."""

    answer: GateAnswer
    feasible: FeasibilityAnswer
    seen: list[str] = field(default_factory=list)

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        """The given answer."""
        self.seen.append(f"evaluate {intent.intent_id}")
        return self.answer

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        """The given answer."""
        self.seen.append(f"dry_run {intent.intent_id}")
        return self.answer

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        """The prior answer."""
        self.seen.append(f"recheck {intent.intent_id}")
        return prior

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        """The given feasibility answer."""
        self.seen.append(f"feasibility {intent.intent_id}")
        return self.feasible


@dataclass
class StaticGuard:
    """``CeilingSource`` and ``GuardFactsSource`` over one view and one snapshot (decision D2).

    A field set to None makes its read raise ``GuardUnavailable``; every read is counted, so a
    test can prove which books read the safe box at all.
    """

    view: CeilingView | None = field(default_factory=quiet_ceiling)
    snapshot: GuardFacts | None = field(default_factory=quiet_guard)
    ceiling_reads: int = 0
    facts_reads: int = 0

    def ceilings(self) -> CeilingView:
        """The given view, or GuardUnavailable."""
        self.ceiling_reads += 1
        if self.view is None:
            raise GuardUnavailable("the static guard has no ceiling view")
        return self.view

    def facts(self) -> GuardFacts:
        """The given snapshot, or GuardUnavailable."""
        self.facts_reads += 1
        if self.snapshot is None:
            raise GuardUnavailable("the static guard has no facts")
        return self.snapshot


@dataclass
class StaticVirtualGuard:
    """``VirtualGuardSource`` over one virtual account, view and steps.

    Each snapshot is derived with the L0 ``paper_guard_snapshot``; the canary blocks it was
    given are recorded in order, and so are the canary.other_venues policies that scope them.
    ``available`` False makes every read raise.
    """

    account: PaperAccount
    view: CeilingView
    steps: PaperSteps
    available: bool = True
    canaries: list[Mapping[VenueId, CanaryFacts] | None] = field(default_factory=list)
    scopes: list[CanaryOtherVenues | None] = field(default_factory=list)

    def ceilings(self) -> CeilingView:
        """The view the facts are derived with, or GuardUnavailable."""
        if not self.available:
            raise GuardUnavailable("the static virtual guard is unavailable")
        return self.view

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        """The facts of the account with ``canary``, and their origin, which records both the
        canary's source and ``canary_other_venues`` as given."""
        self.canaries.append(canary)
        self.scopes.append(canary_other_venues)
        if not self.available:
            raise GuardUnavailable("the static virtual guard is unavailable")
        return paper_guard_snapshot(
            self.account,
            self.view,
            self.steps,
            canary,
            canary_source=CanarySource.UNAVAILABLE if canary is None else CanarySource.SBOX_LAST,
            canary_other_venues=canary_other_venues,
        )


@dataclass
class StaticLeverage:
    """``LeverageBoundSource`` over bounds keyed by instrument; a missing key raises
    ``GuardUnavailable``. It counts the reads."""

    bounds: Mapping[InstrumentKey, GuardLeverageBound] = field(default_factory=dict)
    reads: int = 0

    def leverage_bound(self, key: InstrumentKey) -> GuardLeverageBound:
        """The bound given for ``key``, or GuardUnavailable."""
        self.reads += 1
        bound = self.bounds.get(key)
        if bound is None:
            raise GuardUnavailable("no leverage bound for this instrument")
        return bound


@dataclass
class StaticAuthorities:
    """``AuthoritySource`` over a mapping of reference to registered authority."""

    authorities: Mapping[str, RegisteredAuthority] = field(default_factory=dict)

    def registered_authorities(self) -> Mapping[str, RegisteredAuthority]:
        """The given authorities."""
        return self.authorities


# --- the collector doubles (task R11-C5) ------------------------------------------------------


@dataclass
class FakeQuoteReader:
    """``QuoteReader`` over quotes keyed by instrument; it records every key it was asked."""

    quotes: Mapping[InstrumentKey, MarketQuote] = field(default_factory=dict)
    asked: list[InstrumentKey] = field(default_factory=list)

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        """The quote given for ``key``, or None."""
        self.asked.append(key)
        return self.quotes.get(key)


@dataclass
class FakeFundingReader:
    """``FundingReader`` over funding observations keyed by instrument."""

    samples: Mapping[InstrumentKey, FundingSample] = field(default_factory=dict)

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        """The observation given for ``key``, or None."""
        return self.samples.get(key)


@dataclass
class FakeVenueStatus:
    """``VenueStatusReader`` answering the given facts of its venue; it counts the activation
    reads (the LIVE switch)."""

    facts: VenueOperatingFacts | None = None
    activation_facts: VenueActivationFacts | None = None
    activation_reads: int = 0

    def operating(self, venue: VenueId) -> VenueOperatingFacts | None:
        """The given operating facts (``venue`` is not consulted)."""
        del venue
        return self.facts

    def activation(self, venue: VenueId) -> VenueActivationFacts | None:
        """The given activation (``venue`` is not consulted)."""
        del venue
        self.activation_reads += 1
        return self.activation_facts


@dataclass
class FakeOperatingReader:
    """``OperatingReader`` answering the given global facts."""

    facts: OperatingFacts | None = None
    quality: GlobalQuality | None = None

    def operating(self) -> OperatingFacts | None:
        """The given operating facts."""
        return self.facts

    def global_quality(self) -> GlobalQuality | None:
        """The given feed verdict."""
        return self.quality


@dataclass
class FakeLiveAuthorization:
    """``LiveAuthorizationSource`` over one consent and the venues' authorizations; it counts
    every read."""

    consent: LiveAuthorization | None = None
    venues: Mapping[VenueId, VenueAuthorization] = field(default_factory=dict)
    reads: int = 0

    def live_authorization(self) -> LiveAuthorization | None:
        """The given consent."""
        self.reads += 1
        return self.consent

    def venue_authorization(self, venue: VenueId) -> VenueAuthorization | None:
        """The authorization given for ``venue``, or None."""
        self.reads += 1
        return self.venues.get(venue)


@dataclass
class FixedClock:
    """``DecisionClock`` answering the given readings in order (the last one repeats); it
    counts the reads."""

    readings: Sequence[int | None]
    reads: int = 0

    def now_utc_ns(self) -> int | None:
        """The next given reading."""
        value = self.readings[min(self.reads, len(self.readings) - 1)]
        self.reads += 1
        return value


@dataclass
class FixedVirtualGuard:
    """``VirtualGuardSource`` answering one fixed view, facts and origin, whatever canary it is
    given (nothing is derived); it counts the snapshot reads."""

    view: CeilingView
    facts: GuardFacts
    origin: GuardOrigin
    reads: int = 0

    def ceilings(self) -> CeilingView:
        """The given view."""
        return self.view

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        """The given facts and origin (``canary`` and its scope are not consulted)."""
        del canary, canary_other_venues
        self.reads += 1
        return self.facts, self.origin


def quote_of(market: MarketFacts) -> MarketQuote:
    """The hub quote that, with the depth, series, sessions and integrity of ``market``,
    recomposes it."""
    liquidity = market.liquidity
    return MarketQuote(
        mark=market.mark,
        last_price=market.last_price,
        last_price_as_of_utc_ns=market.last_price_as_of_utc_ns,
        quality=market.quality,
        source=liquidity.source,
        volume=liquidity.volume,
        top=liquidity.top,
        impact=liquidity.impact,
    )


def venue_sources_of(
    inputs: RiskInputs, venue: VenueId, funding: Sequence[FundingSample] = ()
) -> VenueSources:
    """The read ports of ``venue`` answering exactly its part of ``inputs`` (and of
    ``funding``): the decomposition the collector recomposes."""

    def own(key: InstrumentKey) -> bool:
        return venue_of(key.segment) is venue

    account = inputs.account(venue)
    if account is not None and not isinstance(account, AccountState):
        raise TypeError("the legacy fake reader does not provide native PAPER source custody")
    markets = tuple(market for market in inputs.markets if own(market.key))
    specs = tuple(spec for spec in inputs.instruments if own(spec.key))
    groups = {spec.key: spec.session_group for spec in specs}
    sessions = tuple(market for market in markets if market.sessions is not None)
    return VenueSources(
        account=FakeAccountReader({} if account is None else {(inputs.book, venue): account}),
        instruments=FakeInstrumentSource(specs),
        brackets=FakeBracketReader(tuple(item for item in inputs.brackets if own(item.key))),
        fees=FakeFeeSource(tuple(item for item in inputs.fees if own(item.key))),
        candles=FakeCandleReader(
            series={
                (market.key, Timeframe.H1): market.series
                for market in markets
                if market.series is not None
            }
        ),
        depth=FakeDepthSource(
            {
                market.key: market.liquidity.depth
                for market in markets
                if market.liquidity.depth is not None
            }
        ),
        sessions=FakeSessionCalendar(
            by_group={
                groups[market.key]: market.sessions
                for market in sessions
                if market.sessions is not None
            },
            read_utc_ns=sessions[0].sessions_as_of_utc_ns if sessions else None,
        ),
        quotes=FakeQuoteReader({market.key: quote_of(market) for market in markets}),
        funding=FakeFundingReader({item.key: item for item in funding if own(item.key)}),
        status=FakeVenueStatus(inputs.operating_of(venue), inputs.activation_of(venue)),
        integrity=FakeIntegritySource(
            {market.key: market.integrity for market in markets if market.integrity is not None}
        ),
    )


# --- the evaluate doubles (task R11-C7) -------------------------------------------------------


@dataclass
class CountingReservationIds:
    """``ReservationIds`` naming each reservation as ``DerivedReservationIds`` does; it records
    every (intent id, stamp) it was asked, so a test can prove when an id is named at all."""

    calls: list[tuple[str, AdmissionStamp]] = field(default_factory=list)

    def next_id(self, intent: TradeIntent, stamp: AdmissionStamp) -> str:
        """The derived id of ``intent`` at ``stamp``."""
        self.calls.append((intent.intent_id, stamp))
        return DerivedReservationIds().next_id(intent, stamp)


@dataclass
class TapSpy:
    """``AuditSink`` for the memory repository's audit tap: it keeps every record handed to it,
    in order. ``probe`` runs first at each append (inside the repository's publication section,
    so it must not call back into the repository); ``failing`` makes every append raise
    AuditWriteError after the probe."""

    records: list[ChainedRecord] = field(default_factory=list)
    failing: bool = False
    probe: Callable[[ChainedRecord], None] | None = None

    def head_hash(self) -> str:
        """The hash of the last record kept, or the genesis hash."""
        return self.records[-1].record_hash if self.records else GENESIS_HASH

    def append(self, record: ChainedRecord) -> None:
        """Run the probe, then keep ``record`` or raise when told to fail."""
        if self.probe is not None:
            self.probe(record)
        if self.failing:
            raise AuditWriteError("the tap spy is told to fail")
        self.records.append(record)

"""In-memory fakes of every port of the risk engine (Phase 4, task R3; reused by later tasks).

Each fake holds what a test gives it and answers from it; nothing is computed. Per-instrument
answers are keyed by ``InstrumentKey`` and the account by book and venue (multi-venue task MV1),
as the ports are. The memory store
and the audit sink can be told to fail, so the engine's fault paths can be driven (plan tasks R8
and R11). ``tests/unit/risk/test_inputs.py`` proves that each fake satisfies its Protocol, both
for mypy (a typed assignment) and at run time (``isinstance`` and the parameter names).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import SessionGroup
from trader_domain.risk_inputs import (
    AccountState,
    BracketTable,
    DepthSample,
    FeeRates,
    InstrumentRiskSpec,
    IntegrityFact,
    SeriesCompleteness,
    SessionSegment,
    TradeOutcome,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError, GateAnswer, RiskStoreError
from trader_domain.risk_records import GENESIS_HASH, ChainedRecord, JsonObject, ScenarioSetRecord
from trader_domain.risk_verdict import FeasibilityAnswer
from trader_domain.venues import InstrumentKey, VenueId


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

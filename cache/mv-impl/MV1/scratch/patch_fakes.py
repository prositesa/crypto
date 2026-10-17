"""MV1 scratch: rekey the in-memory fakes of the risk ports (exact replacements, LF kept)."""

from pathlib import Path

p = Path("tests/unit/risk/fakes.py")
s = p.read_bytes().decode("utf-8")
reps = [
    (
        '''"""In-memory fakes of every port of the risk engine (Phase 4, task R3; reused by later tasks).

Each fake holds what a test gives it and answers from it; nothing is computed. The memory store''',
        '''"""In-memory fakes of every port of the risk engine (Phase 4, task R3; reused by later tasks).

Each fake holds what a test gives it and answers from it; nothing is computed. Per-instrument
answers are keyed by ``InstrumentKey`` and the account by book and venue (multi-venue task MV1),
as the ports are. The memory store''',
    ),
    (
        """from trader_domain.risk_verdict import FeasibilityAnswer
""",
        """from trader_domain.risk_verdict import FeasibilityAnswer
from trader_domain.venues import InstrumentKey, VenueId
""",
    ),
    (
        '''class FakeAccountReader:
    """``AccountReader`` over a mapping of book to account (a missing book reads as None)."""

    accounts: Mapping[RiskBook, AccountState] = field(default_factory=dict)

    def account(self, book: RiskBook) -> AccountState | None:
        """The account given for ``book``, or None."""
        return self.accounts.get(book)''',
        '''class FakeAccountReader:
    """``AccountReader`` over a mapping of (book, venue) to account (a missing pair reads as
    None)."""

    accounts: Mapping[tuple[RiskBook, VenueId], AccountState] = field(default_factory=dict)

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        """The account given for ``book`` on ``venue``, or None."""
        return self.accounts.get((book, venue))''',
    ),
    (
        '''    def instrument(self, symbol: str) -> InstrumentRiskSpec | None:
        """The spec of ``symbol``, or None."""
        return next((spec for spec in self.specs if spec.symbol == symbol), None)''',
        '''    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The spec of the instrument ``key``, or None."""
        return next((spec for spec in self.specs if spec.key == key), None)''',
    ),
    (
        '''    def bracket_tables(self, symbol: str) -> tuple[BracketTable, ...]:
        """Every table of ``symbol``."""
        return tuple(table for table in self.tables if table.symbol == symbol)''',
        '''    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """Every table of the instrument ``key``."""
        return tuple(table for table in self.tables if table.key == key)''',
    ),
    (
        '''    def fee_rates(self, symbol: str) -> FeeRates | None:
        """The fees of ``symbol``, or None."""
        return next((item for item in self.rates if item.symbol == symbol), None)''',
        '''    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """The fees of the instrument ``key``, or None."""
        return next((item for item in self.rates if item.key == key), None)''',
    ),
    (
        '''    """``CandleReader`` over closed bars and completeness records keyed by symbol and frame."""

    bars: Mapping[tuple[str, Timeframe], Sequence[Candle]] = field(default_factory=dict)
    series: Mapping[tuple[str, Timeframe], SeriesCompleteness] = field(default_factory=dict)

    def closed_bars(self, symbol: str, timeframe: Timeframe, limit: int) -> tuple[Candle, ...]:
        """The newest ``limit`` bars given for the series, oldest first."""
        given = tuple(self.bars.get((symbol, timeframe), ()))
        return given[-limit:] if limit > 0 else ()

    def completeness(self, symbol: str, timeframe: Timeframe) -> SeriesCompleteness | None:
        """The completeness given for the series, or None."""
        return self.series.get((symbol, timeframe))''',
        '''    """``CandleReader`` over closed bars and completeness records keyed by instrument and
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
        return self.series.get((key, timeframe))''',
    ),
    (
        '''    """``DepthSource`` over a list of samples; it counts the calls."""

    samples: Sequence[DepthSample] = ()
    calls: int = 0

    async def depth(self, symbol: str) -> DepthSample | None:
        """The sample of ``symbol``, or None."""
        self.calls += 1
        return next((item for item in self.samples if item.symbol == symbol), None)''',
        '''    """``DepthSource`` over samples keyed by instrument; it counts the calls."""

    samples: Mapping[InstrumentKey, DepthSample] = field(default_factory=dict)
    calls: int = 0

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        """The sample of the instrument ``key``, or None."""
        self.calls += 1
        return self.samples.get(key)''',
    ),
    (
        '''    """``IntegritySource`` over a list of facts."""

    facts: Sequence[IntegrityFact] = ()

    def integrity(self, symbol: str) -> IntegrityFact | None:
        """The fact of ``symbol``, or None."""
        return next((item for item in self.facts if item.symbol == symbol), None)''',
        '''    """``IntegritySource`` over facts keyed by instrument."""

    facts: Mapping[InstrumentKey, IntegrityFact] = field(default_factory=dict)

    def integrity(self, key: InstrumentKey) -> IntegrityFact | None:
        """The fact of the instrument ``key``, or None."""
        return self.facts.get(key)''',
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:70]
    s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")

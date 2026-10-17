"""MV1 scratch: rekey risk_ports by InstrumentKey and venue (exact replacements, LF kept)."""

from pathlib import Path

p = Path("src/trader_domain/risk_ports.py")
s = p.read_bytes().decode("utf-8")
reps = [
    (
        """    hand-offs H5-02 to H5-09; amendment 2, the market-integrity input).
Filled in: Phase 4 (AR-P-04), task R3.
""",
        """    hand-offs H5-02 to H5-09; amendment 2, the market-integrity input); the multi-venue plan of
    2026-10-16 (.cache/mv-design/PLAN.md, task MV1; P4 AMENDMENT 5: "nothing is keyed by a bare
    symbol"; R11: "AccountReader and market sources come per venue").
Filled in: Phase 4 (AR-P-04), task R3; multi-venue task MV1 keyed every per-instrument read by
    ``venues.InstrumentKey`` and the account read by venue, and made ``GateAnswer`` check the
    listing segment of its approval.
""",
    ),
    (
        """Nothing here is an implementation, sends anything, reads a clock or holds a configuration value.
""",
        """Nothing here is an implementation, sends anything, reads a clock or holds a configuration value.
Every per-instrument read takes an ``InstrumentKey`` (listing segment and symbol: two venues list
``BTCUSDT``), and the account is read per venue (one key, one wallet, one reconciliation each).
""",
    ),
    (
        """from trader_domain.risk_verdict import (
    ApprovedOrderIntent,
    FeasibilityAnswer,
    RiskVerdict,
    VerdictDecision,
)
""",
        """from trader_domain.risk_verdict import (
    ApprovedOrderIntent,
    FeasibilityAnswer,
    RiskVerdict,
    VerdictDecision,
)
from trader_domain.venues import InstrumentKey, VenueId
""",
    ),
    (
        '''class AccountReader(Protocol):
    """The account of a book: Phase 5's reconciled state, the lab's virtual account, or the
    EPHEMERAL virtual account of a Phase 4 dry run (hand-off H5-04)."""

    def account(self, book: RiskBook) -> AccountState | None:
        """The account of ``book`` now, or None when it cannot be read."""
        ...''',
        '''class AccountReader(Protocol):
    """The account of a book on a venue: Phase 5's reconciled state, the lab's virtual account, or
    the EPHEMERAL virtual account of a Phase 4 dry run (hand-off H5-04)."""

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        """The account of ``book`` on ``venue`` now, or None when it cannot be read (or the venue
        is not connected)."""
        ...''',
    ),
    (
        '''class InstrumentSource(Protocol):
    """The instrument filters of either host (``fetch_instrument_risk``, kept by the core)."""

    def instrument(self, symbol: str) -> InstrumentRiskSpec | None:
        """The filters of ``symbol``, or None when the listing has none."""
        ...''',
        '''class InstrumentSource(Protocol):
    """The instrument filters of every listing segment (each venue's listing read, kept by the
    core)."""

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The filters of the instrument ``key``, or None when the listing has none."""
        ...''',
    ),
    (
        '''class BracketReader(Protocol):
    """The leverage brackets of a symbol from every source that has them (decision D-11).''',
        '''class BracketReader(Protocol):
    """The leverage brackets of an instrument from every source that has them (decision D-11).''',
    ),
    (
        '''    def bracket_tables(self, symbol: str) -> tuple[BracketTable, ...]:
        """Every table of ``symbol`` (empty when none is known)."""
        ...''',
        '''    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """Every table of the instrument ``key`` (empty when none is known)."""
        ...''',
    ),
    (
        '''class FeeSource(Protocol):
    """The fees of a symbol (paper: ``paper.fee.*``; Phase 5: ``commissionRate``)."""

    def fee_rates(self, symbol: str) -> FeeRates | None:
        """The maker and taker fee of ``symbol``, or None when not known."""
        ...''',
        '''class FeeSource(Protocol):
    """The fees of an instrument (paper: ``paper.fee.*``; Phase 5: each venue's fee read)."""

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """The maker and taker fee of the instrument ``key``, or None when not known."""
        ...''',
    ),
    (
        '''    def closed_bars(self, symbol: str, timeframe: Timeframe, limit: int) -> tuple[Candle, ...]:
        """The newest ``limit`` closed bars of ``symbol`` on ``timeframe``, oldest first."""
        ...

    def completeness(self, symbol: str, timeframe: Timeframe) -> SeriesCompleteness | None:
        """What the series holds, or None when the store does not track it."""
        ...''',
        '''    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        """The newest ``limit`` closed bars of the instrument ``key`` on ``timeframe``, oldest
        first."""
        ...

    def completeness(self, key: InstrumentKey, timeframe: Timeframe) -> SeriesCompleteness | None:
        """What the series of the instrument ``key`` holds, or None when the store does not track
        it."""
        ...''',
    ),
    (
        '''class DepthSource(Protocol):
    """The visible depth of a symbol within the band of plan amendment 1 (D-13, D-16).''',
        '''class DepthSource(Protocol):
    """The visible depth of an instrument within the band of plan amendment 1 (D-13, D-16).''',
    ),
    (
        '''    async def depth(self, symbol: str) -> DepthSample | None:
        """The depth sample of ``symbol``, or None when no depth can be had."""
        ...''',
        '''    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        """The depth sample of the instrument ``key``, or None when no depth can be had."""
        ...''',
    ),
    (
        '''    def integrity(self, symbol: str) -> IntegrityFact | None:
        """The integrity fact of ``symbol``, or None when there is none."""
        ...''',
        '''    def integrity(self, key: InstrumentKey) -> IntegrityFact | None:
        """The integrity fact of the instrument ``key``, or None when there is none."""
        ...''',
    ),
    (
        """    APPROVED_CLIPPED) outside a dry run; it is then the approval of THIS verdict (same intent,
    book, verdict hash, reservation and lifetime). A dry run, a rejection and a risk-reducing
    approval never carry one.""",
        """    APPROVED_CLIPPED) outside a dry run; it is then the approval of THIS verdict (same intent,
    book, listing segment, verdict hash, reservation and lifetime). A dry run, a rejection and a
    risk-reducing approval never carry one.""",
    ),
    (
        """            approval.intent_id != verdict.intent_id
            or approval.book is not verdict.book
""",
        """            approval.intent_id != verdict.intent_id
            or approval.book is not verdict.book
            or approval.venue is not verdict.venue
""",
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:70]
    s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")

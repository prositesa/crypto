"""Explicit whole-minute PAPER OHLC approximation using the original VenueCore.

No book, trade chronology, mark volume or funding coverage is inferred. Modeled
fill UTC is bounded by the source bar and the original order readiness. A result
is a detached candidate; the caller must durably publish it before any reply.
"""

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from typing import Literal, override

from trader_domain.clock import NS_PER_MS, Clock, ManualClock
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.paper_gap import (
    GAP_MINUTE_MS,
    PaperGapBar,
    PaperGapHistory,
    PaperGapHistoryUnavailableError,
    PaperGapRange,
)
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.venue_core import (
    _MATH,
    CoreAlgo,
    CoreFill,
    CoreIncome,
    CoreOrder,
    CoreSnapshot,
    MarketFrame,
    VenueCore,
    _money,
    _time,
)
from trader_domain.venue_models import AlgoType, OrderRequest
from trader_domain.venue_profile import VenueProfile

_ACTIVE = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
Reference = Literal["OPEN", "LOW", "HIGH", "CLOSE"]
Phase = Literal["ENTRIES", "STOPS", "ALL", "EXPIRY"]
_STOP_TYPES = frozenset({AlgoType.STOP, AlgoType.STOP_MARKET, AlgoType.TRAILING_STOP_MARKET})


@dataclass(frozen=True, slots=True)
class GapFundingPrint:
    """A supplied actual print, never a rate or mark manufactured from OHLC."""

    transaction_id: str
    rate: Decimal
    utc_ns: int
    mark_price: Decimal

    def __post_init__(self) -> None:
        if type(self.transaction_id) is not str or not self.transaction_id:
            raise ValueError("actual funding transaction identity required")
        _time(self.utc_ns)
        _money(self.rate)
        _money(self.mark_price, positive=True)


@dataclass(frozen=True, slots=True)
class GapFillProvenance:
    """Source UTC and explicit modeled order, not an observed trade timestamp."""

    fill_index: int
    source_open_ms: int
    source_close_ms: int
    modeled_utc_ns: int
    contract_reference: Reference
    model: Literal["OHLC_ADVERSE"] = "OHLC_ADVERSE"
    observed_trade_utc_ns: None = None


@dataclass(frozen=True, slots=True)
class GapReplayResult:
    snapshot: CoreSnapshot
    fills: tuple[CoreFill, ...]
    income: tuple[CoreIncome, ...]
    provenance: tuple[GapFillProvenance, ...]
    window: PaperGapRange
    actual_processed_cut_ns: int
    history_coverage: Literal["REQUESTED_WHOLE_BARS_ONLY"] = "REQUESTED_WHOLE_BARS_ONLY"
    funding_coverage: Literal["SUPPLIED_ALIGNED_PRINTS_ONLY"] = "SUPPLIED_ALIGNED_PRINTS_ONLY"


class GapReplayCore(VenueCore):
    """P5 section8 adverse closed-bar model; all financial math stays in VenueCore.

    ``replay_gap`` works on a complete clone. It never advances the caller clock
    or partially mutates its engine, even if a later bar or print is refused.
    Partial-minute chronology and historical financial/FX/S9 publication remain
    outside this candidate producer. Ordinary executions share the bar volume;
    forced synthetic liquidation keeps VenueCore's computed-boundary semantics
    and is never represented as captured traded volume.
    """

    def __init__(
        self,
        profile: VenueProfile,
        clock: Clock,
        *,
        wallet: Decimal,
        isolated_collateral: Decimal,
        leverage: int,
    ) -> None:
        super().__init__(
            profile,
            clock,
            wallet=wallet,
            isolated_collateral=isolated_collateral,
            leverage=leverage,
        )
        if self.profile.capabilities.scope.book is not RiskBook.PAPER:
            raise ValueError("outage OHLC matching is restricted to the PAPER book")
        self._genesis = wallet, isolated_collateral, leverage
        self._gap_bar: PaperGapBar | None = None
        self._gap_remaining = Decimal(0)
        self._gap_reference: Reference = "OPEN"
        self._gap_trigger_mark: Decimal | None = None
        self._gap_phase: Phase = "ALL"
        self._gap_current_stop: CoreAlgo | None = None
        self._gap_accepted_stop: OrderRequest | None = None
        self._gap_provenance: list[GapFillProvenance] = []

    def replay_gap(
        self, history: PaperGapHistory, funding: tuple[GapFundingPrint, ...] = ()
    ) -> GapReplayResult:
        if type(history) is not PaperGapHistory:
            raise TypeError("complete native closed gap history required")
        history = replace(history)
        if history.window.key != self.profile.key:
            raise ValueError("gap history must match the original instrument")
        source = self.export_state()
        start_ns = history.window.start_open_ms * NS_PER_MS
        stop_ns = history.window.stop_open_ms * NS_PER_MS
        if start_ns < source.last_time_ns or stop_ns > self.clock.now_utc_ns():
            raise PaperGapHistoryUnavailableError("closed gap must follow the actual processed cut")
        self._check_funding(history, funding, source)
        return self._clone_result(source, history, funding, self._genesis)

    @classmethod
    def _clone_result(
        cls,
        source: CoreSnapshot,
        history: PaperGapHistory,
        funding: tuple[GapFundingPrint, ...],
        genesis: tuple[Decimal, Decimal, int],
    ) -> GapReplayResult:
        wallet, collateral, leverage = genesis
        clone = cls.restore_state(
            source,
            ManualClock(history.window.start_open_ms * NS_PER_MS),
            initial_wallet=wallet,
            initial_collateral=collateral,
            initial_leverage=leverage,
        )
        return cls._run_candidate(clone, history, funding)

    def _run_candidate(
        self, history: PaperGapHistory, funding: tuple[GapFundingPrint, ...]
    ) -> GapReplayResult:
        old_fills, old_income = len(self.fills), len(self.income)
        actual_processed_cut_ns = self._last_time
        for bar in history.bars:
            prints = tuple(
                row for row in funding if row.utc_ns == bar.contract.open_time_ms * NS_PER_MS
            )
            self._replay_bar(bar, prints)
        snapshot = self.export_state()
        return GapReplayResult(
            snapshot,
            snapshot.fills[old_fills:],
            snapshot.income[old_income:],
            tuple(self._gap_provenance),
            replace(history.window),
            actual_processed_cut_ns,
        )

    @staticmethod
    def _check_funding(
        history: PaperGapHistory, funding: tuple[GapFundingPrint, ...], source: CoreSnapshot
    ) -> None:
        if type(funding) is not tuple or any(type(row) is not GapFundingPrint for row in funding):
            raise TypeError("immutable actual funding prints required")
        seen: set[str] = set(source.funding_ids)
        instants: set[int] = set()
        marks = {bar.mark.open_time_ms * NS_PER_MS: bar.mark.open for bar in history.bars}
        for row in funding:
            replace(row)
            if row.transaction_id in seen or row.utc_ns in instants:
                raise ValueError("duplicate actual funding print cannot be booked twice")
            seen.add(row.transaction_id)
            instants.add(row.utc_ns)
            if row.utc_ns % (GAP_MINUTE_MS * NS_PER_MS) or row.utc_ns not in marks:
                raise PaperGapHistoryUnavailableError(
                    "intrabar funding chronology unavailable from whole-minute OHLC"
                )
            if row.mark_price != marks[row.utc_ns]:
                raise PaperGapHistoryUnavailableError(
                    "actual funding mark differs from source open"
                )

    def _replay_bar(self, bar: PaperGapBar, funding: tuple[GapFundingPrint, ...]) -> None:
        self._gap_bar = bar
        self._gap_reference = "OPEN"
        with localcontext(_MATH):
            # COIN-M native kline volume is contracts, not its quote/base-coin volume.
            self._gap_remaining = (
                bar.contract.volume // self.profile.quantity_step
            ) * self.profile.quantity_step
        self._at(bar.contract.open_time_ms * NS_PER_MS)
        previous = self.frame.mark_price if self.frame is not None else bar.mark.open
        self._frame(bar.mark.open, bar.contract.open)
        # A supplied aligned print is at the actual opening instant, before the
        # modeled OHLC path. An absent print supplies no funding-coverage claim.
        for row in funding:
            self.funding(row.transaction_id, row.rate, utc_ns=row.utc_ns, gap_replay=True)
        self._move(previous, bar.mark.open, bar.contract.open, "OPEN")
        long_path = self.quantity > 0
        if not self.quantity:
            first = next(
                (
                    row
                    for row in self.orders.values()
                    if row.status in _ACTIVE and not row.request.reduce_only
                ),
                None,
            )
            long_path = first is None or first.request.side is Side.BUY
        points: tuple[tuple[Decimal, Decimal, Reference], ...] = (
            ((bar.mark.low, bar.contract.low, "LOW"), (bar.mark.high, bar.contract.high, "HIGH"))
            if long_path
            else (
                (bar.mark.high, bar.contract.high, "HIGH"),
                (bar.mark.low, bar.contract.low, "LOW"),
            )
        )
        for mark, contract, reference in points:
            current = self.frame.mark_price if self.frame is not None else bar.mark.open
            self._move(current, mark, contract, reference)
            # OPEN and the first adverse extreme resolve stop/liquidation risk
            # before any pre-existing reduce-only profit exit is considered.
            self._release_exits()
        current = self.frame.mark_price if self.frame is not None else bar.mark.open
        self._move(current, bar.mark.close, bar.contract.close, "CLOSE")
        self._release_exits()
        # Advance the complete native expiry paths at the post-bar cut. Execution
        # is deferred here so no fill can be stamped outside the source bar.
        self._gap_phase = "EXPIRY"
        self._at((bar.contract.close_time_ms + 1) * NS_PER_MS)
        self._frame(bar.mark.close, bar.contract.close)
        self.advance()
        self._gap_triggers()
        self._budget.clear()
        self._gap_bar = None
        self._gap_phase = "ALL"

    def _at(self, utc_ns: int) -> None:
        if not isinstance(self.clock, ManualClock):
            raise TypeError("gap clone requires its private replay clock")
        if utc_ns < self._now():
            raise ValueError("gap modeled UTC cannot regress")
        self.clock.advance_ns(utc_ns - self._now())

    def _frame(self, mark: Decimal, contract: Decimal) -> None:
        sequence = 0 if self.frame is None else self.frame.sequence + 1
        # Empty sides are deliberate: OHLC is not an order book or depth source.
        self.frame = MarketFrame(sequence, self._now(), mark, contract, (), ())
        self._budget.clear()

    def _move(self, start: Decimal, end: Decimal, contract: Decimal, reference: Reference) -> None:
        self._gap_reference = reference
        thresholds = {start, end}
        for row in self.algos.values():
            trigger = row.request.trigger_price
            if (
                row.status is AlgoStatus.NEW
                and trigger is not None
                and min(start, end) <= trigger <= max(start, end)
            ):
                thresholds.add(trigger)
        boundary = self.liquidation_price()
        if boundary is not None and min(start, end) <= boundary <= max(start, end):
            thresholds.add(boundary)
        for mark in sorted(thresholds, reverse=end < start):
            self._frame(mark, contract)
            self._gap_phase = "ENTRIES"
            self.advance()
            self._check_liquidation(gap_replay=True)
            self._gap_phase = "STOPS"
            self._gap_triggers()
            self._settle_ready()

    def _release_exits(self) -> None:
        self._gap_phase = "ALL"
        self.advance()
        self._settle_ready()

    def _phase_eligible(self, row: CoreOrder) -> bool:
        if self._gap_phase == "EXPIRY":
            return False
        if self._gap_phase == "ALL" or not row.request.reduce_only:
            return True
        if self._gap_phase == "ENTRIES":
            return False
        if self._gap_accepted_stop is not None and row.request == self._gap_accepted_stop:
            return True
        return any(
            algo.request.algo_type in _STOP_TYPES and algo.child_order_id == row.order_id
            for algo in self.algos.values()
        )

    @override
    def _execute(self, row: CoreOrder) -> CoreOrder:
        if self._gap_bar is not None and not self._phase_eligible(row):
            return row
        # Original advance still performs every native expiry/readiness check;
        # the original executor retains all quantity, margin, FOK and fee math.
        return super()._execute(row)

    @override
    def accept(self, request: OrderRequest) -> CoreOrder:
        parent = self._gap_current_stop
        if self._gap_bar is None or parent is None or self._gap_phase != "STOPS":
            return super().accept(request)
        # This token is the actual child supplied by the native trigger path.
        # Native accept validates it and rejects duplicate client IDs before its
        # recursive advance; it does not authorize an older profit order.
        if (
            request.client_id != parent.request.client_id
            or request.dispatch_key != parent.request.dispatch_key
        ):
            return super().accept(request)
        previous = self._gap_accepted_stop
        self._gap_accepted_stop = request
        try:
            return super().accept(request)
        finally:
            self._gap_accepted_stop = previous

    def _gap_triggers(self) -> None:
        # Same native trigger/child validation, with explicit stop-before-TP ties.
        self.algos = dict(
            sorted(
                self.algos.items(), key=lambda item: item[1].request.algo_type not in _STOP_TYPES
            )
        )
        original = self.frame
        if original is None:
            return
        self._gap_trigger_mark = original.mark_price
        self.frame = replace(original, mark_price=self._reference_mark())
        try:
            # Trigger ordering uses the modeled crossing, while priceProtect
            # compares the two named observed source OHLC references.
            self._triggers()
        finally:
            self._gap_trigger_mark = None
            self._gap_current_stop = None
            self.frame = original

    @override
    def _triggered(self, row: CoreAlgo, mark: Decimal) -> tuple[CoreAlgo, bool]:
        updated, triggered = super()._triggered(
            row, mark if self._gap_trigger_mark is None else self._gap_trigger_mark
        )
        self._gap_current_stop = (
            updated if triggered and row.request.algo_type in _STOP_TYPES else None
        )
        return updated, triggered

    def _settle_ready(self) -> None:
        bar = self._gap_bar
        if bar is None:
            return
        end = (bar.contract.close_time_ms + 1) * NS_PER_MS - 1
        while True:
            ready = [
                row.ready_ns
                for row in self.orders.values()
                if row.status in _ACTIVE
                and self._phase_eligible(row)
                and self._now() < row.ready_ns <= end
            ]
            if not ready:
                return
            self._at(min(ready))
            if self.frame is not None:
                self._frame(self.frame.mark_price, self.frame.contract_price)
            self.advance()
            self._check_liquidation(gap_replay=True)

    @override
    def _initial_refusal(self, row: CoreOrder, best: Decimal | None) -> CoreOrder | None:
        if self._gap_bar is None or self.frame is None:
            return super()._initial_refusal(row, best)
        original = self.frame
        # Risk bands use the named observed OHLC mark, not a symbolic threshold
        # visited solely to order stop/liquidation crossings on the modeled leg.
        self.frame = replace(original, mark_price=self._reference_mark())
        try:
            refusal = super()._initial_refusal(row, original.contract_price)
            if refusal is None and (
                row.request.order_type is OrderKind.MARKET
                and not row.request.reduce_only
                and self.notional(row.request.quantity, original.contract_price)
                < self.profile.minimum_notional
            ):
                return replace(
                    row, status=OrderStatus.REJECTED, rejection_code=-2019, updated_ns=self._now()
                )
            return refusal
        finally:
            self.frame = original

    def _reference_mark(self) -> Decimal:
        bar = self._gap_bar
        if bar is None:
            raise ValueError("an active source bar is required")
        return {
            "OPEN": bar.mark.open,
            "LOW": bar.mark.low,
            "HIGH": bar.mark.high,
            "CLOSE": bar.mark.close,
        }[self._gap_reference]

    @override
    def _plan(self, row: CoreOrder) -> list[tuple[Decimal, Decimal, bool]]:
        if self._gap_bar is None:
            return super()._plan(row)
        frame = self.frame
        if frame is None:
            return []
        request = row.request
        price = frame.contract_price
        with localcontext(_MATH):
            if request.order_type is OrderKind.MARKET and not (
                self._reference_mark() * (1 - self.profile.market_take_bound)
                <= price
                <= self._reference_mark() * (1 + self.profile.market_take_bound)
            ):
                return []
            if request.price is not None:
                crosses = (
                    price <= request.price if request.side is Side.BUY else price >= request.price
                )
                if row.resting:
                    crosses = (
                        price < request.price if request.side is Side.BUY else price > request.price
                    )
                if not crosses:
                    return []
            amount = min(
                request.quantity - row.executed_quantity,
                self._reducible(request),
                self._gap_remaining,
            )
            self._budget.clear()
            self._budget[(request.side, price)] = self._gap_remaining
            return [(price, amount, row.resting)] if amount else []

    @override
    def _fill(
        self,
        row: CoreOrder,
        price: Decimal,
        quantity: Decimal,
        *,
        maker: bool,
        liquidation: bool = False,
        liquidation_reason: Literal["SYNTHETIC_COMPUTED_BOUNDARY", "SYNTHETIC_FUNDING_BANKRUPTCY"]
        | None = None,
        liquidation_price_source: Literal["COMPUTED_BOUNDARY", "INJECTED_OBSERVED_MARK"]
        | None = None,
        gap_replay: bool = False,
    ) -> CoreOrder:
        bar = self._gap_bar
        filled = super()._fill(
            row,
            price,
            quantity,
            maker=maker,
            liquidation=liquidation,
            liquidation_reason=liquidation_reason,
            liquidation_price_source=liquidation_price_source,
            gap_replay=gap_replay or bar is not None,
        )
        if bar is not None:
            if not liquidation:
                self._gap_remaining -= quantity
            self._gap_provenance.append(
                GapFillProvenance(
                    len(self.fills) - 1,
                    bar.contract.open_time_ms,
                    bar.contract.close_time_ms,
                    self._now(),
                    self._gap_reference,
                )
            )
        return filled

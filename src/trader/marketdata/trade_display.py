"""Bounded retained read-only display data beside the existing market store.

The Hub owns selection and public transports. This store receives the SAME original
frame receipt. The supervisor must call it only for the serving connection, and call
adopt_connection at actual handover before allowing the new generation to publish.

Owner document: docs/spec/master-prompt.md and docs/spec/readme-answers.md (Phase 6 Trade).
Filled in: Phase 6, read side only.
"""

from collections import deque
from collections.abc import Callable, Collection, Sequence
from dataclasses import fields

from trader.marketdata.candle_store import CandleStore
from trader_domain.candles import Timeframe
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_ports import MarketView
from trader_domain.market_quality import BookFacts
from trader_domain.order_book import BookView
from trader_domain.trade_display import (
    AggregateTrade,
    ObservedAggregateTrade,
    ObservedOpenInterest,
    ObservedTicker24h,
    OpenInterestRead,
    Ticker24hPageRead,
    Ticker24hTick,
    TradeBookView,
    TradeDisplayChange,
    TradeDisplayKind,
    TradeSelectionState,
    TradeSymbolDetail,
    TradeTicker24h,
    TradeUniversePage,
    TradeUniverseRow,
    TradeVolumeUnit,
)
from trader_domain.venues import require_binance_segment

RECENT_TRADES = 50
UNIVERSE_PAGE_ROWS = 64
DISPLAY_BOOK_LEVELS = 20
DISPLAY_CLOSED_BARS = 120
MAX_DETAIL_BORROWS = 64

type DisplayNotifier = Callable[[TradeDisplayChange, int], None]
type RecordLookup = Callable[[str], ContractRecord | None]


class TradeDisplayStore:
    """Latest listed tickers, selected-only prints and selected-only open interest."""

    def __init__(self, record: RecordLookup, notify: DisplayNotifier) -> None:
        """Retain display data against the owner listing lookup and change callback."""
        self._record = record
        self._notify = notify
        self._tickers: dict[str, ObservedTicker24h] = {}
        self._trades: dict[str, deque[ObservedAggregateTrade]] = {}
        self._interest: dict[str, ObservedOpenInterest] = {}
        self._serving: dict[str, int] = {}
        self._selected: frozenset[str] = frozenset()

    def ticker(self, symbol: str) -> ObservedTicker24h | None:
        """Return the latest retained 24h observation, or None while unavailable."""
        return self._tickers.get(symbol)

    def trades(self, symbol: str) -> tuple[ObservedAggregateTrade, ...]:
        """Newest retained window, oldest first. An empty tuple invents no history."""
        return tuple(self._trades.get(symbol, ()))

    def open_interest(self, symbol: str) -> ObservedOpenInterest | None:
        """Return the latest selected-symbol interest observation, or None."""
        return self._interest.get(symbol)

    def set_selected(self, symbols: Collection[str]) -> None:
        """Called after the Hub's actual bounded detail borrow has been admitted."""
        wanted = frozenset(symbols)
        for symbol in self._selected - wanted:
            self._trades.pop(symbol, None)
            self._interest.pop(symbol, None)
        self._selected = wanted

    def adopt_connection(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Retire data of the previous actual serving generation, not the warming peer."""
        previous = self._serving.get(connection)
        if previous != generation:
            self._clear_connection(connection, at_mono_ns)
            self._serving[connection] = generation

    def connection_lost(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """A delayed old-generation teardown cannot clear the replacement's data."""
        if self._serving.get(connection) == generation:
            self._clear_connection(connection, at_mono_ns)
            del self._serving[connection]

    def connection_stopped(self, connection: str, at_mono_ns: int) -> None:
        """Withdraw every observation from a stopped connection."""
        self._clear_connection(connection, at_mono_ns)
        self._serving.pop(connection, None)

    def display_failed(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Withdraw data only for the failed current serving generation."""
        if self._serving.get(connection) == generation:
            self._clear_connection(connection, at_mono_ns)

    def seed_failed(
        self, venue: ContractVenue, connection: str, generation: int, at_mono_ns: int
    ) -> None:
        """Withdraw failed REST availability; a separate genuine stream observation stays valid."""
        if self._serving.get(connection) != generation:
            return
        for symbol, observed in tuple(self._tickers.items()):
            if observed.ticker.venue is venue and observed.source is DataSource.REST:
                del self._tickers[symbol]
                self._changed(symbol, TradeDisplayKind.TICKER24H, at_mono_ns)

    def apply_ticker(
        self,
        tick: Ticker24hTick,
        *,
        received_mono_ns: int,
        source: DataSource,
        connection: str,
        generation: int,
    ) -> bool:
        """Admit the listing/venue and keep newer real exchange-window observations."""
        if self._serving.get(connection) != generation:
            return False
        record = self._listed(tick.symbol, tick.venue_tag)
        if record is None:
            return False
        current = self._tickers.get(tick.symbol)
        if current is not None and (
            tick.close_time_ms < current.ticker.close_time_ms
            or received_mono_ns < current.received_mono_ns
        ):
            return False
        payload = {field.name: getattr(tick, field.name) for field in fields(Ticker24hTick)}
        ticker = TradeTicker24h(
            **payload,
            venue=record.venue,
            volume_unit=(
                TradeVolumeUnit.CONTRACT_BASE if record.is_inverse else TradeVolumeUnit.BASE_QUOTE
            ),
        )
        self._tickers[tick.symbol] = ObservedTicker24h(
            ticker=ticker,
            received_mono_ns=received_mono_ns,
            source=source,
            connection=connection,
            generation=generation,
        )
        self._changed(tick.symbol, TradeDisplayKind.TICKER24H, received_mono_ns)
        return True

    def apply_seed(self, page: Ticker24hPageRead, *, connection: str, generation: int) -> int:
        """One shared-budget seed; a response from a retired serving lifetime is discarded."""
        if self._serving.get(connection) != generation:
            return 0
        accepted = 0
        for ticker in page.ticks:
            if ticker.venue is not page.venue:
                continue
            accepted += self.apply_ticker(
                ticker,
                received_mono_ns=page.body_available_mono_ns,
                source=DataSource.REST,
                connection=connection,
                generation=generation,
            )
        return accepted

    def apply_trade(
        self, trade: AggregateTrade, *, received_mono_ns: int, connection: str, generation: int
    ) -> bool:
        """Retain an ordered selected-symbol print from the current serving generation."""
        if trade.symbol not in self._selected or self._serving.get(connection) != generation:
            return False
        record = self._listed(trade.symbol, trade.venue_tag)
        if record is None:
            return False
        recent = self._trades.setdefault(trade.symbol, deque(maxlen=RECENT_TRADES))
        if recent and trade.aggregate_id <= recent[-1].trade.aggregate_id:
            return False
        recent.append(
            ObservedAggregateTrade(
                trade=trade,
                venue=record.venue,
                received_mono_ns=received_mono_ns,
                connection=connection,
                generation=generation,
            )
        )
        self._changed(trade.symbol, TradeDisplayKind.AGGREGATE_TRADE, received_mono_ns)
        return True

    def apply_open_interest(self, reading: OpenInterestRead) -> bool:
        """Retain a symbol-correlated interest read for a selected current listing."""
        interest = reading.interest
        record = self._listed(interest.symbol, None)
        if (
            interest.symbol not in self._selected
            or record is None
            or record.venue is not interest.venue
        ):
            return False
        self._interest[interest.symbol] = ObservedOpenInterest(
            interest=interest, received_mono_ns=reading.body_available_mono_ns
        )
        self._changed(
            interest.symbol, TradeDisplayKind.OPEN_INTEREST, reading.body_available_mono_ns
        )
        return True

    def open_interest_failed(self, symbol: str, at_mono_ns: int) -> None:
        """Withdraw selected interest availability and report its actual loss."""
        if self._interest.pop(symbol, None) is not None:
            self._changed(symbol, TradeDisplayKind.UNAVAILABLE, at_mono_ns)

    def notify_component(self, symbol: str, kind: TradeDisplayKind, at_mono_ns: int) -> None:
        """A real retained book/candle/snapshot or selection transition needs a projection read."""
        self._changed(symbol, kind, at_mono_ns)

    def forget(self, symbols: Collection[str], at_mono_ns: int) -> None:
        """Withdraw retained display values for removed or released listings."""
        for symbol in symbols:
            removed = self._tickers.pop(symbol, None)
            prints = self._trades.pop(symbol, None)
            interest = self._interest.pop(symbol, None)
            if removed is not None:
                self._changed(symbol, TradeDisplayKind.TICKER24H, at_mono_ns)
            if prints is not None or interest is not None:
                self._changed(symbol, TradeDisplayKind.UNAVAILABLE, at_mono_ns)

    def invalidate(self, at_mono_ns: int) -> None:
        """Withdraw all held observations after the original Hub invalidation."""
        symbols = self._tickers.keys() | self._trades.keys() | self._interest.keys()
        self.forget(tuple(symbols), at_mono_ns)

    def _listed(self, symbol: str, venue_tag: int | None) -> ContractRecord | None:
        record = self._record(symbol)
        if record is None or not record.is_trading:
            return None
        try:
            require_binance_segment(record.venue)
        except ValueError:
            return record  # A foreign listing is unavailable to this Binance display path.
        tag = 2 if record.is_inverse else 1
        if venue_tag is not None and venue_tag != tag:
            return None
        return record

    def _clear_connection(self, connection: str, at_mono_ns: int) -> None:
        changed: set[str] = set()
        for symbol, observed in tuple(self._tickers.items()):
            if observed.connection == connection:
                del self._tickers[symbol]
                self._changed(symbol, TradeDisplayKind.TICKER24H, at_mono_ns)
        for symbol, recent in tuple(self._trades.items()):
            if any(observed.connection == connection for observed in recent):
                del self._trades[symbol]
                changed.add(symbol)
        for symbol in changed:
            self._changed(symbol, TradeDisplayKind.UNAVAILABLE, at_mono_ns)

    def _changed(self, symbol: str, kind: TradeDisplayKind, at_mono_ns: int) -> None:
        self._notify(
            TradeDisplayChange(
                symbol=symbol,
                kind=kind,
                ticker24h=self._tickers.get(symbol) if kind is TradeDisplayKind.TICKER24H else None,
            ),
            at_mono_ns,
        )


class TradeDisplayProjection:
    """Read retained real Hub components without network I/O or receipt restamping."""

    def __init__(
        self,
        clock: Clock,
        view: MarketView,
        display: TradeDisplayStore,
        candles: CandleStore | None,
        book_facts: Callable[[str, int], BookFacts | None],
        listing_revision: Callable[[], int],
        selection_state: Callable[[str], TradeSelectionState],
    ) -> None:
        """Read actual retained market and display data under the injected capture clock."""
        self._clock = clock
        self._view = view
        self._display = display
        self._candles = candles
        self._book_facts = book_facts
        self._listing_revision = listing_revision
        self._selection_state = selection_state

    def universe(
        self,
        *,
        after: str | None = None,
        revision: int | None = None,
        limit: int = UNIVERSE_PAGE_ROWS,
    ) -> TradeUniversePage:
        """A stable symbol page; concurrent listing change requires a fresh first page."""
        if type(limit) is not int or not 1 <= limit <= UNIVERSE_PAGE_ROWS:
            raise ValueError("TRADE_PAGE_LIMIT")
        current = self._listing_revision()
        if (revision is not None and revision != current) or (
            after is not None and revision is None
        ):
            raise ValueError("TRADE_PAGE_REVISION_CHANGED")
        now = self._clock.monotonic_ns()
        rows: list[TradeUniverseRow] = []
        more = False
        for symbol in sorted(self._view.symbols(None)):
            if after is not None and symbol <= after:
                continue
            snapshot = self._view.symbol(symbol)
            if snapshot is None or not snapshot.record.is_trading:
                continue
            if len(rows) == limit:
                more = True
                break
            rows.append(
                TradeUniverseRow(
                    record=snapshot.record,
                    snapshot=snapshot,
                    verdict=self._view.verdict(symbol),
                    ticker24h=self._display.ticker(symbol),
                )
            )
        return TradeUniversePage(
            as_of_mono_ns=now,
            revision=current,
            rows=tuple(rows),
            next_after=rows[-1].record.symbol if more else None,
        )

    def detail(self, symbol: str) -> TradeSymbolDetail | None:
        """Bounded current detail, including the genuine closed/forming distinction."""
        now = self._clock.monotonic_ns()
        snapshot = self._view.symbol(symbol)
        if snapshot is None or not snapshot.record.is_trading:
            return None
        facts = self._book_facts(symbol, now)
        candles = self._candles
        observation = None if candles is None else candles.series_observation(symbol, Timeframe.M1)
        contract = None if candles is None else candles.contract_publication(symbol)
        return TradeSymbolDetail(
            as_of_mono_ns=now,
            selection=self._selection_state(symbol),
            record=snapshot.record,
            snapshot=snapshot,
            verdict=self._view.verdict(symbol),
            ticker24h=self._display.ticker(symbol),
            open_interest=self._display.open_interest(symbol),
            book=project_book(self._view.book(symbol, DISPLAY_BOOK_LEVELS)),
            book_verified_mono_ns=None if facts is None else facts.last_verified_mono_ns,
            closed_candles=(
                () if candles is None else candles.closed(symbol, Timeframe.M1, DISPLAY_CLOSED_BARS)
            ),
            forming_candle=None if candles is None else candles.forming(symbol, Timeframe.M1),
            candle_observed_mono_ns=None if observation is None else observation.monotonic_after_ns,
            forming_received_mono_ns=(
                None if contract is None or contract.closed else contract.received_mono_ns
            ),
            recent_trades=self._display.trades(symbol),
        )


def project_book(book: BookView | None) -> TradeBookView | None:
    """Project actual retained book bytes without the unconsumed approximate float bps metrics."""
    if book is None:
        return None
    return TradeBookView(
        symbol=book.symbol,
        version=book.version,
        last_update_id=book.last_update_id,
        state=book.state,
        bids=book.bids,
        asks=book.asks,
        bid_frontier=book.bid_frontier,
        ask_frontier=book.ask_frontier,
        complete_bid=book.complete_bid,
        complete_ask=book.complete_ask,
    )


class TradeDetailBorrow:
    """One actual subscriber's interest in a detail symbol; close releases that interest."""

    def __init__(self, owner: "TradeDisplaySelections", symbol: str) -> None:
        """Own the release callback of one admitted detail borrower."""
        self._owner = owner
        self.symbol = symbol

    def close(self) -> None:
        """Release this actual detail borrow once."""
        self._owner.release(self)


class TradeDisplaySelections:
    """UI interests share bounded physical resources without owning financial watch requests."""

    def __init__(
        self,
        clock: Clock,
        record: RecordLookup,
        financial_watches: Callable[[], tuple[str, ...]],
        max_symbols: int,
        display: TradeDisplayStore,
        on_change: Callable[[], None],
    ) -> None:
        """Track bounded display borrowers beside the existing financial watches."""
        self._clock = clock
        self._record = record
        self._financial_watches = financial_watches
        self._max_symbols = max_symbols
        self._display = display
        self._on_change = on_change
        self._borrows: dict[TradeDetailBorrow, str] = {}
        self._wanted: dict[str, int] = {}
        self._selected: tuple[str, ...] = ()
        self._epochs: dict[str, int] = {}

    @property
    def selected(self) -> tuple[str, ...]:
        """Symbols with currently admitted detail borrowers."""
        return self._selected

    def epoch(self, symbol: str) -> int | None:
        """The actual selected lifetime captured before an await and compared afterwards."""
        return self._epochs.get(symbol) if symbol in self._selected else None

    def state(self, symbol: str) -> TradeSelectionState:
        """The current admission status for a listed symbol."""
        if symbol in self._selected:
            return TradeSelectionState.SELECTED
        if symbol in self._wanted:
            return TradeSelectionState.CAPACITY
        return TradeSelectionState.NOT_SELECTED

    def borrow(self, symbol: str) -> TradeDetailBorrow:
        """Admit a listed detail interest without changing the financial owner's watch set."""
        record = self._record(symbol)
        if record is None or not record.is_trading:
            raise ValueError("TRADE_DETAIL_SYMBOL_UNAVAILABLE")
        if len(self._borrows) >= MAX_DETAIL_BORROWS:
            raise ValueError("TRADE_DETAIL_BORROW_LIMIT")
        physical = set(self.physical_watches(self._financial_watches()))
        if symbol not in physical and len(physical) >= self._max_symbols:
            raise ValueError("TRADE_DETAIL_CAPACITY")
        borrow = TradeDetailBorrow(self, symbol)
        self._borrows[borrow] = symbol
        self._wanted[symbol] = self._wanted.get(symbol, 0) + 1
        self._on_change()
        return borrow

    def release(self, borrow: TradeDetailBorrow) -> None:
        """Idempotent release; another reader or the financial owner can still use the resource."""
        symbol = self._borrows.pop(borrow, None)
        if symbol is None:
            return
        count = self._wanted[symbol] - 1
        if count:
            self._wanted[symbol] = count
        else:
            del self._wanted[symbol]
        self._on_change()

    def physical_watches(self, financial: Sequence[str]) -> tuple[str, ...]:
        """Financial requests have their original priority and the existing cap stays intact."""
        physical = dict.fromkeys(financial)
        selected: list[str] = []
        for symbol in self._wanted:
            record = self._record(symbol)
            if record is None or not record.is_trading:
                continue
            if symbol not in physical and len(physical) >= self._max_symbols:
                continue
            physical[symbol] = None
            selected.append(symbol)
        active = tuple(selected)
        if active != self._selected:
            before, after = set(self._selected), set(active)
            for symbol in before ^ after:
                self._epochs[symbol] = self._epochs.get(symbol, 0) + 1
            self._selected = active
            self._display.set_selected(active)
            at_mono_ns = self._clock.monotonic_ns()
            for symbol in before | after:
                self._display.notify_component(symbol, TradeDisplayKind.UNAVAILABLE, at_mono_ns)
        return tuple(physical)

    def close(self) -> None:
        """The Hub is done with its consumers; existing handles may safely close again."""
        self._borrows.clear()
        self._wanted.clear()
        self._on_change()

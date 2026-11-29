"""Display work owned by the existing Hub session and existing public transport/client.
Owner document: docs/spec/master-prompt.md and docs/spec/readme-answers.md (Phase 6 Trade).
Filled in: Phase 6, read side only.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from trader.marketdata.ingest import IngestSource
from trader.marketdata.state import Receipt
from trader.marketdata.trade_display import RecordLookup, TradeDisplaySelections, TradeDisplayStore
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_ports import (
    BookTopEvent,
    DecodedFrame,
    DepthEvent,
    KlineEvent,
    MarketRestError,
    MarketRestFault,
    MarkPriceEvents,
    SessionEvent,
    Waiter,
)
from trader_domain.trade_display import (
    AggregateTradeEvent,
    Ticker24hEvents,
    TradeDisplayKind,
    TradeDisplayRest,
)

DISPLAY_RETRY_NS = 30 * NS_PER_S
OPEN_INTEREST_REFRESH_NS = 30 * NS_PER_S
POOL_RECHECK_NS = NS_PER_S
ALL_TICKER_WEIGHT = 40
OPEN_INTEREST_WEIGHT = 1
ALL_TICKER_CONNECTION = "fstream/market"


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeDisplayParts:
    """Injected existing Hub clock, REST, store, selection and capacity ports."""

    clock: Clock
    waiter: Waiter
    rest: TradeDisplayRest | None
    record: RecordLookup
    store: TradeDisplayStore
    selections: TradeDisplaySelections
    pool_room: Callable[[int], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Seed:
    venue: ContractVenue
    connection: str
    generation: int
    sequence: int
    due_mono_ns: int


class TradeDisplayOwner:
    """One coalesced seed/selected-OI job; ordinary data arrives on Phase 3 streams."""

    def __init__(self, parts: TradeDisplayParts) -> None:
        """Own one coalesced display work loop over the original Hub parts."""
        self._parts = parts
        self._wake = asyncio.Event()
        self._live: dict[str, int] = {}
        self._listed: set[ContractVenue] = set()
        self._seeds: dict[ContractVenue, _Seed] = {}
        self._sequence = 0
        self._epoch = 0
        self._oi_due: dict[str, int] = {}
        self._oi_tokens: dict[str, tuple[int, int | None]] = {}
        self._blocked_until = 0

    def adopted(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Called at actual serving admission/handover, never for a warming connection."""
        self._live[connection] = generation
        self._parts.store.adopt_connection(connection, generation, at_mono_ns)
        if connection == ALL_TICKER_CONNECTION:
            for venue in self._listed:
                self._queue_seed(venue, generation, at_mono_ns)
        self._wake.set()

    def lost(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Withdraw the lost serving generation and its pending seeds."""
        self._parts.store.connection_lost(connection, generation, at_mono_ns)
        if self._live.get(connection) == generation:
            del self._live[connection]
            for venue, seed in tuple(self._seeds.items()):
                if seed.connection == connection:
                    del self._seeds[venue]
        self._wake.set()

    def stopped(self, connection: str, at_mono_ns: int) -> None:
        """Withdraw the stopped connection and its retained observations."""
        generation = self._live.get(connection)
        if generation is not None:
            self.lost(connection, generation, at_mono_ns)
        self._parts.store.connection_stopped(connection, at_mono_ns)

    def failed(self, source: IngestSource, at_mono_ns: int) -> None:
        """A display sink failure withdraws its data and leaves financial ingest intact."""
        self._parts.store.display_failed(source.name, source.generation, at_mono_ns)

    def listing_changed(self, venue: ContractVenue, at_mono_ns: int) -> None:
        """Schedule actual venue seed and selected-interest refresh after listing change."""
        self._listed.add(venue)
        generation = self._live.get(ALL_TICKER_CONNECTION)
        if generation is not None:
            self._queue_seed(venue, generation, at_mono_ns)
        for symbol in self._parts.selections.selected:
            record = self._parts.record(symbol)
            if record is not None and record.venue is venue:
                self._oi_due[symbol] = at_mono_ns
        self._wake.set()

    def selection_changed(self) -> None:
        """Wake the owned loop after actual borrower selection changes."""
        self._wake.set()

    def invalidate(self, at_mono_ns: int) -> None:
        """Clear held observations while preserving the actual still-serving connections."""
        self._epoch += 1
        self._parts.store.invalidate(at_mono_ns)
        self._oi_due.clear()
        generation = self._live.get(ALL_TICKER_CONNECTION)
        if generation is not None:
            for venue in self._listed:
                self._queue_seed(venue, generation, at_mono_ns)
        self._wake.set()

    def handle(self, event: DecodedFrame, receipt: Receipt, source: IngestSource) -> None:
        """Receive data only after the existing real financial/book/candle ingest has run."""
        parts = self._parts
        match event:
            case Ticker24hEvents():
                for tick in event.ticks:
                    parts.store.apply_ticker(
                        tick,
                        received_mono_ns=receipt.mono_ns,
                        source=DataSource.STREAM,
                        connection=source.name,
                        generation=source.generation,
                    )
            case AggregateTradeEvent():
                parts.store.apply_trade(
                    event.trade,
                    received_mono_ns=receipt.mono_ns,
                    connection=source.name,
                    generation=source.generation,
                )
            case _:
                self._notify_event(event, receipt)

    def _notify_event(self, event: DecodedFrame, receipt: Receipt) -> None:
        parts = self._parts
        selected = parts.selections.selected
        match event:
            case BookTopEvent():
                if event.top.symbol in selected:
                    parts.store.notify_component(
                        event.top.symbol, TradeDisplayKind.SNAPSHOT, receipt.mono_ns
                    )
            case MarkPriceEvents():
                for tick in event.ticks:
                    if tick.symbol in selected:
                        parts.store.notify_component(
                            tick.symbol, TradeDisplayKind.SNAPSHOT, receipt.mono_ns
                        )
            case DepthEvent():
                if event.delta.symbol in selected:
                    parts.store.notify_component(
                        event.delta.symbol, TradeDisplayKind.BOOK, receipt.mono_ns
                    )
            case KlineEvent():
                if event.symbol in selected:
                    parts.store.notify_component(
                        event.symbol, TradeDisplayKind.CANDLE, receipt.mono_ns
                    )
            case SessionEvent():
                self._notify_session(event, receipt)
            case _:
                return

    def _notify_session(self, event: SessionEvent, receipt: Receipt) -> None:
        for symbol in self._parts.selections.selected:
            record = self._parts.record(symbol)
            if record is not None and record.session_group is event.state.group:
                self._parts.store.notify_component(
                    symbol, TradeDisplayKind.SNAPSHOT, receipt.mono_ns
                )

    async def run(self) -> None:
        """The existing Hub session starts/cancels/joins this one job and its current read."""
        while True:
            self._wake.clear()
            now = self._parts.clock.monotonic_ns()
            if self._parts.rest is None:
                await self._wake.wait()
                continue
            self._sync_selected(now)
            if self._blocked_until > now:
                await self._wait(self._blocked_until)
                continue
            seeds = sorted(self._seeds.values(), key=lambda seed: seed.due_mono_ns)
            if seeds and seeds[0].due_mono_ns <= now:
                if self._parts.pool_room(ALL_TICKER_WEIGHT):
                    await self._read_seed(seeds[0])
                else:
                    await self._wait(now + POOL_RECHECK_NS)
                continue
            symbol = self._due_interest(now)
            if symbol is not None:
                if self._parts.pool_room(OPEN_INTEREST_WEIGHT):
                    await self._read_interest(symbol)
                else:
                    await self._wait(now + POOL_RECHECK_NS)
                continue
            pending = [seed.due_mono_ns for seed in seeds]
            pending.extend(self._oi_due.values())
            if pending:
                await self._wait(min(pending))
            else:
                await self._wake.wait()

    def _due_interest(self, now: int) -> str | None:
        return next(
            (
                symbol
                for symbol, due in self._oi_due.items()
                if symbol in self._parts.selections.selected and due <= now
            ),
            None,
        )

    def _sync_selected(self, now: int) -> None:
        selected = self._parts.selections.selected
        for symbol in tuple(self._oi_tokens):
            if symbol not in selected:
                self._oi_due.pop(symbol, None)
                self._oi_tokens.pop(symbol, None)
        for symbol in selected:
            token = self._epoch, self._parts.selections.epoch(symbol)
            if self._oi_tokens.get(symbol) != token:
                self._oi_tokens[symbol] = token
                self._oi_due[symbol] = now

    def _queue_seed(self, venue: ContractVenue, generation: int, at_mono_ns: int) -> None:
        self._sequence += 1
        self._seeds[venue] = _Seed(
            venue=venue,
            connection=ALL_TICKER_CONNECTION,
            generation=generation,
            sequence=self._sequence,
            due_mono_ns=at_mono_ns,
        )

    async def _read_seed(self, seed: _Seed) -> None:
        rest = self._parts.rest
        if rest is None:
            return
        try:
            page = await rest.fetch_trade_tickers_24h(venue=seed.venue)
        except MarketRestError as error:
            now = self._parts.clock.monotonic_ns()
            if self._seeds.get(seed.venue) == seed:
                self._parts.store.seed_failed(seed.venue, seed.connection, seed.generation, now)
                if error.fault is MarketRestFault.REJECTED:
                    del self._seeds[seed.venue]
                    return
                self._blocked_until = now + max(DISPLAY_RETRY_NS, error.retry_after_ns or 0)
                self._queue_seed(seed.venue, seed.generation, self._blocked_until)
            return
        if self._seeds.get(seed.venue) == seed:
            self._parts.store.apply_seed(
                page, connection=seed.connection, generation=seed.generation
            )
            del self._seeds[seed.venue]

    async def _read_interest(self, symbol: str) -> None:
        rest = self._parts.rest
        record = self._parts.record(symbol)
        token = self._oi_tokens.get(symbol)
        if rest is None or record is None or token is None:
            return
        try:
            reading = await rest.fetch_trade_open_interest(venue=record.venue, symbol=symbol)
        except MarketRestError as error:
            now = self._parts.clock.monotonic_ns()
            if token == (self._epoch, self._parts.selections.epoch(symbol)):
                self._parts.store.open_interest_failed(symbol, now)
                if error.fault is MarketRestFault.REJECTED:
                    self._oi_due.pop(symbol, None)
                    return
                self._blocked_until = now + max(DISPLAY_RETRY_NS, error.retry_after_ns or 0)
                self._oi_due[symbol] = self._blocked_until
            return
        if token == (self._epoch, self._parts.selections.epoch(symbol)):
            self._parts.store.apply_open_interest(reading)
            self._oi_due[symbol] = self._parts.clock.monotonic_ns() + OPEN_INTEREST_REFRESH_NS

    async def _wait(self, due_mono_ns: int) -> None:
        wake = asyncio.create_task(self._wake.wait())
        timer = asyncio.create_task(self._parts.waiter.wait_until(due_mono_ns))
        tasks = {wake, timer}
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.wait(tasks)
        for task in tasks:
            if not task.cancelled():
                task.result()

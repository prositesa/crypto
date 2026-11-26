"""Helpers of the candle tests (Phase 3, task T14): a synthetic minute market and a REST fake.

The prices are SYNTHETIC and deterministic: every minute has a bar, built from the minute number
alone (a slow walk, a flat zero-volume bar every eleventh minute as the exchange sends for a quiet
symbol), so the stream, the aggregation and the REST fake all derive the same numbers and a test
can state what a bar must be. The STRUCTURE is the captured one: close time = open + length - 1, a
REST answer that ends in the forming bar, flat bars for quiet minutes (tests/unit/domain/data).
``KlineExchange`` is a ``MarketRest.fetch_klines`` over that market: it knows which bars exist at
the time of the test clock (a bar exists once it opened, it is closed once its close time has
passed), can hide bars, replace bars, start late (a new listing) and fail on demand, and it records
every call with its weight.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final

from tests.unit.marketdata.support import NOW
from trader.config.keys import PHASE_3_HISTORY_KEYS
from trader.marketdata.candle_store import (
    CandleSettings,
    CandleStore,
    ExchangeNow,
    FetchTask,
)
from trader.marketdata.history import HistorySettings
from trader.marketdata.state import Receipt
from trader_domain.candles import (
    Candle,
    CandleKind,
    CandleSource,
    Timeframe,
    aggregate_candles,
    bar_close_ms,
    bucket_open_ms,
    kline_weight,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.market_ports import KlineEvent, MarketRestError, Waiter

SYMBOL: Final = "BTCUSDT"
OTHER: Final = "ETHUSDT"
TICK: Final = Decimal("0.1")
TOLERANCE: Final = Decimal("0.001")
MINUTE: Final = 60_000
HOUR: Final = 3_600_000
DAY: Final = 86_400_000
DAY_START_MS: Final = 1_791_590_400_000
"""2026-10-10 00:00:00 UTC."""
START_MS: Final = DAY_START_MS + 8 * HOUR + 10 * MINUTE
"""2026-10-10 08:10:00 UTC: the host clock of a fresh rig."""
GRACE_MS: Final = 8_000
"""The registry default of ``data.max_age_ms.bar_close``."""
UNCERTAINTY_MS: Final = 147
MIN_DAYS: Final = 30
S: Final = NS_PER_S
MS: Final = NS_PER_MS


# ---------------------------------------------------------------------------------------------
# The synthetic minute market
# ---------------------------------------------------------------------------------------------


def walk(minute_index: int) -> Decimal:
    """The price at a minute boundary: a slow zig-zag with one decimal."""
    return Decimal(1000) + Decimal(minute_index % 97) / 2 + Decimal(minute_index % 5) / 10


def minute_index(open_ms: int) -> int:
    """The minute number of an open time."""
    return open_ms // MINUTE


def is_flat(open_ms: int) -> bool:
    """True for a flat zero-volume minute (every eleventh)."""
    return minute_index(open_ms) % 11 == 0


def minute_bar(open_ms: int, *, shift: Decimal = Decimal(0)) -> KlineBar:
    """The synthetic 1m bar that opens at ``open_ms`` (``shift`` moves every price)."""
    index = minute_index(open_ms)
    opened = walk(index) + shift
    if is_flat(open_ms):
        return KlineBar(
            open_time_ms=open_ms,
            close_time_ms=open_ms + MINUTE - 1,
            open=opened,
            high=opened,
            low=opened,
            close=opened,
            volume=Decimal("0.000"),
            quote_volume=Decimal("0.00000"),
            trades=0,
            taker_buy_volume=Decimal("0.000"),
            taker_buy_quote_volume=Decimal("0.00000"),
        )
    closed = walk(index + 1) + shift
    volume = Decimal(1 + index % 7) + Decimal("0.125")
    return KlineBar(
        open_time_ms=open_ms,
        close_time_ms=open_ms + MINUTE - 1,
        open=opened,
        high=max(opened, closed) + Decimal("0.3"),
        low=min(opened, closed) - Decimal("0.2"),
        close=closed,
        volume=volume,
        quote_volume=(volume * opened).quantize(Decimal("0.00001")),
        trades=1 + index % 13,
        taker_buy_volume=(volume / 2).quantize(Decimal("0.001")),
        taker_buy_quote_volume=(volume * opened / 2).quantize(Decimal("0.00001")),
    )


def candle_of(
    bar: KlineBar,
    timeframe: Timeframe,
    *,
    source: CandleSource = CandleSource.REST,
    symbol: str = SYMBOL,
    closed: bool = True,
) -> Candle:
    """A ``Candle`` of a bar."""
    return Candle.from_bar(
        symbol=symbol,
        timeframe=timeframe,
        kind=CandleKind.TRADE,
        source=source,
        bar=bar,
        closed=closed,
    )


def minute_candle(
    open_ms: int, *, source: CandleSource = CandleSource.STREAM, symbol: str = SYMBOL
) -> Candle:
    """The synthetic 1m candle at ``open_ms``."""
    return candle_of(minute_bar(open_ms), Timeframe.M1, source=source, symbol=symbol)


def cheap_bar(timeframe: Timeframe, open_ms: int) -> KlineBar:
    """A synthetic bar of any frame computed from its own number (no minutes behind it).

    The long histories of the bootstrap tests are made of these: 6,986 bars of one watch symbol
    would need millions of minute bars if each coarse bar were aggregated.
    """
    length = timeframe.milliseconds
    index = open_ms // length
    opened = Decimal(1000) + Decimal(index % 211) / 4
    closed = opened + Decimal(index % 7) / 10 - Decimal("0.3")
    volume = Decimal(10 + index % 17) + Decimal("0.5")
    return KlineBar(
        open_time_ms=open_ms,
        close_time_ms=open_ms + length - 1,
        open=opened,
        high=max(opened, closed) + Decimal("0.5"),
        low=min(opened, closed) - Decimal("0.4"),
        close=closed,
        volume=volume,
        quote_volume=(volume * opened).quantize(Decimal("0.00001")),
        trades=10 + index % 23,
        taker_buy_volume=(volume / 2).quantize(Decimal("0.001")),
        taker_buy_quote_volume=(volume * opened / 2).quantize(Decimal("0.00001")),
    )


def coarse_bar(timeframe: Timeframe, open_ms: int) -> KlineBar:
    """The synthetic bar of a coarser frame: the aggregate of its minutes, as a ``KlineBar``.

    Uses ``aggregate_candles`` of the domain, so a store that aggregates the same minutes gets the
    same bar; ``oracle`` below computes it a second way for the tests that check the arithmetic.
    """
    count = timeframe.one_minute_bars
    minutes = [minute_candle(open_ms + step * MINUTE) for step in range(count)]
    built = aggregate_candles(minutes, timeframe).candles[0]
    return KlineBar(
        open_time_ms=built.open_time_ms,
        close_time_ms=built.close_time_ms,
        open=built.open,
        high=built.high,
        low=built.low,
        close=built.close,
        volume=built.volume,
        quote_volume=built.quote_volume,
        trades=built.trades,
        taker_buy_volume=built.taker_buy_volume,
        taker_buy_quote_volume=built.taker_buy_quote_volume,
    )


@dataclass(frozen=True)
class Oracle:
    """The numbers of an aggregate, computed without the domain function."""

    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    quote_volume: Decimal
    trades: int


def oracle(first_open_ms: int, minutes: int) -> Oracle:
    """The aggregate of ``minutes`` consecutive synthetic minutes, by plain loops."""
    bars = [minute_bar(first_open_ms + step * MINUTE) for step in range(minutes)]
    return Oracle(
        open=bars[0].open,
        high=max(bar.high for bar in bars),
        low=min(bar.low for bar in bars),
        close=bars[-1].close,
        volume=sum((bar.volume for bar in bars), Decimal(0)),
        quote_volume=sum((bar.quote_volume for bar in bars), Decimal(0)),
        trades=sum(bar.trades for bar in bars),
    )


def stream_event(
    open_ms: int,
    *,
    closed: bool = True,
    symbol: str = SYMBOL,
    interval: str = "1m",
    bar: KlineBar | None = None,
) -> KlineEvent:
    """A stream kline message of the synthetic minute at ``open_ms``."""
    chosen = bar if bar is not None else minute_bar(open_ms)
    return KlineEvent(
        stream=f"{symbol.lower()}@kline_{interval}",
        symbol=symbol,
        interval=interval,
        bar=chosen,
        closed=closed,
        event_ms=chosen.close_time_ms + 1 if closed else chosen.open_time_ms + 30_000,
    )


# ---------------------------------------------------------------------------------------------
# A REST fake over the market
# ---------------------------------------------------------------------------------------------


@dataclass
class KlineCall:
    """One klines read."""

    venue: ContractVenue
    symbol: str
    timeframe: str
    limit: int
    end_ms: int | None
    at_mono_ns: int

    @property
    def weight(self) -> int:
        """The weight the read costs."""
        return kline_weight(self.limit)


@dataclass
class KlineExchange:
    """``fetch_klines`` over the synthetic market, at the time of ``clock``.

    * ``first_open_ms`` is the start of the listing: no bar opens before it.
    * ``hidden`` is a set of ``(timeframe, open_ms)`` that the exchange does not have.
    * ``replaced`` maps ``(timeframe, open_ms)`` to the bar served instead of the synthetic one.
    * ``symbols`` are the symbols served; any other is answered with an empty page.
    * ``failures`` is a queue of errors: the next read raises the first and removes it.
    * ``delay_ns`` is the virtual round trip of ``fetch_klines``; ``waiter`` performs it.
    """

    clock: ManualClock
    first_open_ms: int = 0
    hidden: set[tuple[Timeframe, int]] = field(default_factory=set)
    replaced: dict[tuple[Timeframe, int], KlineBar] = field(default_factory=dict)
    failures: list[MarketRestError] = field(default_factory=list)
    broken: MarketRestError | None = None
    calls: list[KlineCall] = field(default_factory=list)
    delay_ns: int = 0
    waiter: Waiter | None = None
    in_flight: int = 0
    high_water: int = 0
    bad_forming: bool = False
    """Serve the forming bar too (a client that forgot to cut it)."""
    ignore_end: bool = False
    """Answer every read as if it had no end time (a client or an exchange that ignores it)."""
    fail_at: dict[int, MarketRestError] = field(default_factory=dict)
    """Errors by call number (1 is the first read): that read raises it."""
    exact_since_ms: int = DAY_START_MS
    """Bars that open from here on are aggregated from the minutes (exactly what the store builds);
    older bars are ``cheap_bar`` values, so that a long history costs no minute bars."""

    @property
    def now_ms(self) -> int:
        """The exchange time (the host clock; the offset is zero)."""
        return self.clock.now_utc_ns() // NS_PER_MS

    def bar(self, timeframe: Timeframe, open_ms: int) -> KlineBar:
        """The bar the exchange has for (frame, open)."""
        replacement = self.replaced.get((timeframe, open_ms))
        if replacement is not None:
            return replacement
        if timeframe is Timeframe.M1:
            return minute_bar(open_ms)
        if open_ms >= self.exact_since_ms:
            return coarse_bar(timeframe, open_ms)
        return cheap_bar(timeframe, open_ms)

    def exists(self, timeframe: Timeframe, open_ms: int) -> bool:
        """True when the exchange has a bar that opens at ``open_ms`` (closed or forming)."""
        return (
            open_ms >= self.first_open_ms
            and open_ms <= self.now_ms
            and (timeframe, open_ms) not in self.hidden
        )

    def page(
        self,
        venue: ContractVenue,
        symbol: str,
        timeframe: Timeframe,
        limit: int,
        end_ms: int | None,
    ) -> KlinePage:
        """The answer to a klines read, built synchronously (the client cuts the forming bar)."""
        length = timeframe.milliseconds
        reach = self.now_ms if end_ms is None or self.ignore_end else min(end_ms, self.now_ms)
        newest = bucket_open_ms(reach, timeframe)
        found: list[KlineBar] = []
        opened = newest
        steps = 0
        while len(found) < limit and opened >= max(self.first_open_ms, 0) and steps < limit + 50:
            if self.exists(timeframe, opened):
                found.append(self.bar(timeframe, opened))
            opened -= length
            steps += 1
        found.reverse()
        forming = [bar for bar in found if bar.close_time_ms > self.now_ms]
        closed = [bar for bar in found if bar.close_time_ms <= self.now_ms]
        kept = found if self.bad_forming else closed
        return KlinePage(
            venue=venue,
            symbol=symbol,
            interval=timeframe.value,
            bars=tuple(kept),
            forming_dropped=bool(forming) and not self.bad_forming,
            requested_limit=limit,
            end_ms=end_ms,
            fetched_utc_ns=self.clock.now_utc_ns(),
        )

    def page_for(self, task: FetchTask) -> KlinePage:
        """The answer to the read a store asked for."""
        return self.page(ContractVenue.USD_M, task.symbol, task.timeframe, task.limit, task.end_ms)

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        """``MarketRest.fetch_klines`` with a virtual round trip, failures and a call log."""
        self.calls.append(
            KlineCall(venue, symbol, timeframe, limit, end_ms, self.clock.monotonic_ns())
        )
        number = len(self.calls)
        self.in_flight += 1
        self.high_water = max(self.high_water, self.in_flight)
        try:
            if self.waiter is not None and self.delay_ns:
                await self.waiter.wait_until(self.clock.monotonic_ns() + self.delay_ns)
        finally:
            self.in_flight -= 1
        if self.broken is not None:
            raise self.broken
        if number in self.fail_at:
            raise self.fail_at[number]
        if self.failures:
            raise self.failures.pop(0)
        return self.page(venue, symbol, Timeframe(timeframe), limit, end_ms)

    def weight_between(self, start_ns: int, end_ns: int) -> int:
        """The weight of the reads started in ``[start_ns, end_ns)``."""
        return sum(call.weight for call in self.calls if start_ns <= call.at_mono_ns < end_ns)

    def peak_weight_in(self, window_ns: int) -> int:
        """The most weight any window of ``window_ns`` (ending at a call) contains."""
        peak = 0
        for call in self.calls:
            start = call.at_mono_ns - window_ns
            peak = max(
                peak, sum(c.weight for c in self.calls if start < c.at_mono_ns <= call.at_mono_ns)
            )
        return peak


# ---------------------------------------------------------------------------------------------
# A store on a manual clock
# ---------------------------------------------------------------------------------------------


@dataclass
class Rig:
    """A candle store, its clock and an exchange: the unit under test with its surroundings."""

    clock: ManualClock
    store: CandleStore
    exchange: KlineExchange
    usable: bool = True

    def exchange_now(self) -> ExchangeNow | None:
        """The exchange time the store is given (None while the rig is told it is unusable)."""
        if not self.usable:
            return None
        return ExchangeNow(now_ms=self.exchange.now_ms, uncertainty_ms=UNCERTAINTY_MS)

    def receipt(self) -> Receipt:
        """The receipt of a frame that arrives now."""
        return Receipt(mono_ns=self.clock.monotonic_ns(), utc_ns=self.clock.now_utc_ns())

    def advance(self, delta_ms: int) -> None:
        """Move both clocks forward."""
        self.clock.advance_ns(delta_ms * MS)

    def go_to(self, absolute_ms: int) -> None:
        """Move the clocks to the exchange time ``absolute_ms`` (never backwards)."""
        delta = absolute_ms - self.exchange.now_ms
        assert delta >= 0, "a rig does not go back in time"
        self.advance(delta)

    def feed(self, open_ms: int, *, symbol: str = SYMBOL, bar: KlineBar | None = None) -> None:
        """Hand the store the CLOSED stream message of the minute at ``open_ms``."""
        self.store.on_kline(stream_event(open_ms, symbol=symbol, bar=bar), self.receipt())

    def feed_forming(self, open_ms: int) -> None:
        """Hand the store a forming stream message of the minute at ``open_ms``."""
        self.store.on_kline(stream_event(open_ms, closed=False), self.receipt())

    def live_minute(self, open_ms: int, *, lag_ms: int = 1000, bar: KlineBar | None = None) -> None:
        """Move the clock to ``lag_ms`` after the minute's close and feed its closed message."""
        self.go_to(max(self.exchange.now_ms, open_ms + MINUTE - 1 + lag_ms))
        self.feed(open_ms, bar=bar)

    def run_minutes(self, first_open_ms: int, count: int, *, skip: Sequence[int] = ()) -> None:
        """Feed ``count`` consecutive minutes live, except the open times in ``skip``."""
        for step in range(count):
            opened = first_open_ms + step * MINUTE
            if opened not in skip:
                self.live_minute(opened)
            else:
                self.go_to(max(self.exchange.now_ms, opened + MINUTE - 1 + 1000))

    def history(self, timeframe: Timeframe, first_open_ms: int, count: int) -> None:
        """Put ``count`` REST bars of a frame, from ``first_open_ms``, into the store as history."""
        length = timeframe.milliseconds
        candles = [
            candle_of(
                minute_bar(first_open_ms + n * length)
                if timeframe is Timeframe.M1
                else coarse_bar(timeframe, first_open_ms + n * length),
                timeframe,
            )
            for n in range(count)
        ]
        self.store.add_history(SYMBOL, timeframe, candles)

    def service(self, *, limit: int = 8, rounds: int = 5) -> list[FetchTask]:
        """Run the reads the store wants against the exchange until it wants none."""
        done: list[FetchTask] = []
        for _ in range(rounds):
            tasks = self.store.poll(self.clock.monotonic_ns(), limit)
            if not tasks:
                break
            for task in tasks:
                self.store.complete(task, self.exchange.page_for(task))
                done.append(task)
        return done

    def polled(self, *, limit: int = 8) -> tuple[FetchTask, ...]:
        """The reads the store wants now (they are in flight until ended)."""
        return self.store.poll(self.clock.monotonic_ns(), limit)


def make_rig(
    *,
    symbols: Sequence[str] = (SYMBOL,),
    start_ms: int = START_MS,
    first_open_ms: int = 0,
    min_days: int = MIN_DAYS,
    unusable: bool = False,
) -> Rig:
    """A store tracking ``symbols`` (USD-M, tick 0.1) on a clock at ``start_ms``."""
    clock = ManualClock(start_ms * MS, NOW)
    exchange = KlineExchange(clock, first_open_ms=first_open_ms)
    rig = Rig(clock, None, exchange, usable=not unusable)  # type: ignore[arg-type]

    settings = CandleSettings(
        min_days=min_days, bar_close_grace_ms=GRACE_MS, volume_tolerance=TOLERANCE
    )
    rig.store = CandleStore(clock, settings, rig.exchange_now)
    for symbol in symbols:
        rig.store.track(symbol, ContractVenue.USD_M, TICK)
    return rig


def make_history_settings(**overrides: int) -> HistorySettings:
    """The history settings of the registry defaults, with any field replaced by keyword."""
    values: dict[str, object] = {
        key.name: key.default.value
        for key in PHASE_3_HISTORY_KEYS
        if key.default.kind.value == "VALUE"
    }
    base = HistorySettings.from_values(values)
    return HistorySettings.model_validate({**base.model_dump(), **overrides})


def last_closed(open_ms_now: int, timeframe: Timeframe) -> int:
    """The open time of the newest bar of a frame that has closed at the exchange time."""
    length = timeframe.milliseconds
    return (open_ms_now + 1) // length * length - length


def close_ms(timeframe: Timeframe, open_ms: int) -> int:
    """The close time of a bar."""
    return bar_close_ms(open_ms, timeframe)

"""The hub keeps the closed bars of its watch set by itself (Phase 3, task T14).

Whole-hub scenarios on fakes with virtual time, as the supervisor-style owner of task T13 runs the
hub: ``HubConfig.history`` switches the candle keeping on, and then nobody asks for anything. The
hub bootstraps the history of every watched symbol, takes the closed 1m bars of the kline stream,
builds the coarser bars, reads what the stream missed, compares each closed hour with REST, reads
the minutes again after a reconnect or an invalidation, and judges all of it in the verdict of the
symbol. The exchange is the synthetic one of ``candlekit``; the stream is the scripted peers of the
fake transport.
"""

import json
from collections.abc import Awaitable, Callable

import pytest

from tests.unit.marketdata.candlekit import (
    DAY_START_MS,
    HOUR,
    MINUTE,
    SYMBOL,
    KlineExchange,
    coarse_bar,
    make_history_settings,
    minute_bar,
)
from tests.unit.marketdata.hubkit import DSTREAM_MARKET, FSTREAM_MARKET
from tests.unit.marketdata.hubrig import HubRig, QuickDriver, make_hub, run_hub
from trader.marketdata.session import HubConfig, HubParts
from trader_domain.candles import CandleSource, Timeframe
from trader_domain.market_models import KlineBar
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import DataState, InputKind, InputVerdict, Reason

Q = DAY_START_MS + 8 * HOUR  # 08:00:00 UTC; the clock of a hub rig starts at 08:10:00
BTC = SYMBOL
COIN = "BTCUSD_PERP"
WATCH_BTC = {"book_watch_symbols": (BTC,)}


def kline_frame(symbol: str, bar: KlineBar, *, closed: bool = True) -> str:
    """The text of a ``kline_1m`` stream frame of a synthetic bar (the captured shape)."""
    data = {
        "e": "kline",
        "E": bar.close_time_ms + 1 if closed else bar.open_time_ms + 30_000,
        "s": symbol,
        "k": {
            "t": bar.open_time_ms,
            "T": bar.close_time_ms,
            "s": symbol,
            "i": "1m",
            "f": 1,
            "L": 2,
            "o": str(bar.open),
            "c": str(bar.close),
            "h": str(bar.high),
            "l": str(bar.low),
            "v": str(bar.volume),
            "n": bar.trades,
            "x": closed,
            "q": str(bar.quote_volume),
            "V": str(bar.taker_buy_volume),
            "Q": str(bar.taker_buy_quote_volume),
            "B": "0",
        },
    }
    return json.dumps({"stream": f"{symbol.lower()}@kline_1m", "data": data}, separators=(",", ":"))


def make_candle_hub(**kwargs: object) -> tuple[HubRig, KlineExchange]:
    """A hub with the candle keeping on, over a synthetic klines exchange on the hub's clock."""
    overrides = {**WATCH_BTC, **dict(kwargs.pop("settings_overrides", {}) or {})}  # type: ignore[call-overload]
    rig = make_hub(settings_overrides=overrides, history=make_history_settings(), **kwargs)  # type: ignore[arg-type]
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines
    return rig, exchange


async def feed_minute(rig: HubRig, open_ms: int, *, symbol: str = BTC, step_s: float = 2) -> None:
    """Let the minute at ``open_ms`` close (beats keep the links alive) and push its message."""
    wait_ms = open_ms + MINUTE - 1 + 1_000 - rig.now_ms
    if wait_ms > 0:
        await rig.hold(wait_ms / 1000, step_s=step_s)
    key = DSTREAM_MARKET if symbol == COIN else FSTREAM_MARKET
    rig.push(key, kline_frame(symbol, minute_bar(open_ms)))
    await rig.driver.settle()


def candle_input(rig: HubRig, symbol: str = BTC) -> InputVerdict | None:
    return next(
        (item for item in rig.hub.view.verdict(symbol).inputs if item.kind is InputKind.CANDLES),
        None,
    )


def run(rig: HubRig, scenario: Callable[[], Awaitable[None]]) -> None:
    run_hub(rig, scenario)


# --- off and on ----------------------------------------------------------------------------------


def test_a_hub_without_history_settings_keeps_no_candles_and_reads_no_klines() -> None:
    rig = make_hub(settings_overrides=WATCH_BTC)

    async def main() -> None:
        await rig.boot(15)
        assert rig.hub.candles is None
        diagnostics = rig.hub.diagnostics()
        assert (diagnostics.candles, diagnostics.keeper) == (None, None)
        assert candle_input(rig) is None
        assert rig.rest.calls_of("klines") == []

    run(rig, main)


def test_the_candle_source_of_the_owner_and_the_history_settings_exclude_each_other() -> None:
    rig = make_hub(settings_overrides=WATCH_BTC)

    class Mine:
        def series_facts(self, symbol: str) -> None:
            del symbol

    parts = HubParts(
        transport=rig.parts.transport,
        catalog=rig.parts.catalog,
        decoder=rig.parts.decoder,
        rest=rig.parts.rest,
        clock_service=rig.parts.clock_service,
        clock=rig.parts.clock,
        waiter=rig.parts.waiter,
        jitter=rig.parts.jitter,
        rate_sink=rig.parts.rate_sink,
        candles=Mine(),
        source_writer=rig.parts.source_writer,
            )
    config = HubConfig(
        settings=rig.settings,
        policy=rig.policy,
        origins=rig.config.origins,
        history=make_history_settings(),
    )
    with pytest.raises(ValueError, match="exclude each other"):
        type(rig.hub)(parts, config)


# --- the history ---------------------------------------------------------------------------------


def test_the_history_of_the_watch_set_is_loaded_by_itself_and_the_symbol_waits_for_it() -> None:
    rig, exchange = make_candle_hub()

    async def main() -> None:
        await rig.hub.start()
        candles = rig.hub.candles
        assert candles is not None
        waiting: list[InputVerdict] = []
        for _ in range(40):
            await rig.hold(1)
            if candles.needs_history() == ():
                break
            current = candle_input(rig)
            if current is not None:
                waiting.append(current)
        assert candles.needs_history() == ()
        assert waiting, "the verdict showed the symbol before its history was in"
        assert waiting[0].state is DataState.UNKNOWN  # no bar yet: never a pass
        assert Reason.CANDLES_MISSING in waiting[0].reasons
        assert candles.tracked == (BTC,)
        await rig.hold(5)
        pages = [call for call in exchange.calls if call.limit == 499]
        assert len(pages) == 14
        assert sum(call.weight for call in pages) == 28
        assert candles.count(BTC, Timeframe.M15) == 2_994
        assert candles.count(BTC, Timeframe.H1) == 998
        assert candles.count(BTC, Timeframe.H4) == 499
        verdict = candle_input(rig)
        assert verdict is not None
        assert verdict.state is DataState.FRESH
        counters = rig.hub.diagnostics().keeper
        assert counters is not None
        assert (counters.bootstraps_complete, counters.bootstrap_weight) == (1, 28)

    run(rig, main)


def test_a_symbol_that_joins_the_watch_set_gets_its_history_and_one_that_leaves_loses_it() -> None:
    rig, exchange = make_candle_hub()

    async def main() -> None:
        await rig.boot(25)
        candles = rig.hub.candles
        assert candles is not None
        rig.hub.watch(["ETHUSDT"])
        await rig.hold(20)
        assert list(candles.tracked) == [BTC, "ETHUSDT"]
        assert candles.count("ETHUSDT", Timeframe.M15) == 2_994
        assert {call.symbol for call in exchange.calls} >= {BTC, "ETHUSDT"}
        rig.hub.unwatch(["ETHUSDT"])
        await rig.hold(2)
        assert list(candles.tracked) == [BTC]
        assert candles.closed("ETHUSDT", Timeframe.M15) == ()

    run(rig, main)


# --- the stream ----------------------------------------------------------------------------------


def test_the_kline_frames_of_the_watch_set_reach_the_store_and_others_are_counted() -> None:
    rig, _ = make_candle_hub()

    async def main() -> None:
        await rig.boot(25)
        candles = rig.hub.candles
        assert candles is not None
        open_ms = Q + 10 * MINUTE
        await feed_minute(rig, open_ms)
        latest = candles.latest(BTC, Timeframe.M1)
        assert latest is not None
        assert (latest.open_time_ms, latest.source) == (open_ms, CandleSource.STREAM)
        assert latest == candles.latest(BTC, Timeframe.M1)
        rig.push(FSTREAM_MARKET, kline_frame(BTC, minute_bar(open_ms + MINUTE), closed=False))
        await rig.driver.settle()
        forming = candles.forming(BTC, Timeframe.M1)
        assert forming is not None
        assert (forming.open_time_ms, forming.closed) == (open_ms + MINUTE, False)
        assert candles.count(BTC, Timeframe.M1) == 499 + 1  # the history page and the minute
        rig.push(FSTREAM_MARKET, kline_frame("ETHUSDT", minute_bar(open_ms)))
        await rig.driver.settle()
        assert candles.counters.untracked == 1
        assert rig.hub.health().counters.klines_seen >= 3

    run(rig, main)


def test_a_minute_the_stream_misses_is_looked_up_in_rest_and_the_coarser_bars_follow() -> None:
    rig, exchange = make_candle_hub()

    async def main() -> None:
        await rig.boot(25)
        candles = rig.hub.candles
        assert candles is not None
        for n in range(10, 16):
            if n != 12:
                await feed_minute(rig, Q + n * MINUTE)
            else:
                await rig.hold(60)  # the closing message of this minute never comes
        await rig.hold(5)
        coverage = candles.coverage(BTC, Timeframe.M1)
        assert coverage is not None
        assert coverage.gaps == ()
        # the minute was overdue after 8 s: ONE look-up of two bars (weight 1), before any hole
        small = [c for c in exchange.calls if c.timeframe == "1m" and c.limit < 499]
        assert [(c.limit, c.weight) for c in small] == [(2, 1)]
        assert small[0].end_ms == Q + 13 * MINUTE - 1
        by_open = {b.open_time_ms: b for b in candles.closed(BTC, Timeframe.M1)}
        assert by_open[Q + 12 * MINUTE].source is CandleSource.REST
        assert by_open[Q + 13 * MINUTE].source is CandleSource.STREAM
        assert candles.counters.lookups_found >= 1
        # the bucket with the minute that came from REST was built after all: 3m 12..14, 15m 0..14
        threes = {b.open_time_ms for b in candles.closed(BTC, Timeframe.M3)}
        assert Q + 12 * MINUTE in threes
        quarter = next(b for b in candles.closed(BTC, Timeframe.M15) if b.open_time_ms == Q)
        assert quarter.source is CandleSource.AGGREGATED
        assert quarter.volume == coarse_bar(Timeframe.M15, Q).volume

    run(rig, main)


# --- after a reconnect ---------------------------------------------------------------------------


def test_the_minutes_that_a_lost_link_missed_are_read_when_it_is_back() -> None:
    rig, exchange = make_candle_hub()

    async def main() -> None:
        await rig.boot(25)
        candles = rig.hub.candles
        assert candles is not None
        await feed_minute(rig, Q + 10 * MINUTE)
        before = len(exchange.calls)
        # the network is down: the link cannot come back and REST fails, for four minutes
        rig.endpoint(FSTREAM_MARKET).refuse_handshake(503, times=None)
        exchange.broken = MarketRestError(MarketRestFault.SERVER_ERROR, "down")
        for peer in rig.peers(FSTREAM_MARKET):
            peer.reset_peer()
        await rig.hold(240, step_s=2)
        assert candles.counters.rechecks == 0  # nothing to re-check while the link is down
        rig.endpoint(FSTREAM_MARKET).clear_failures()
        exchange.broken = None
        await rig.hold(90)  # the link is back within its longest backoff
        assert candles.counters.rechecks == 1
        recheck = [c for c in exchange.calls[before:] if c.timeframe == "1m" and c.limit > 2]
        assert len(recheck) == 1, "the 1m series was read again, once, when the link was back"
        # four minutes were missed (11 to 14 closed; 15 was the newest closed) and two are known
        assert (recheck[0].limit, recheck[0].end_ms) == (6, Q + 15 * MINUTE - 1)
        coverage = candles.coverage(BTC, Timeframe.M1)
        assert coverage is not None
        assert coverage.gaps == ()
        assert not coverage.incomplete
        opens = {b.open_time_ms for b in candles.closed(BTC, Timeframe.M1)}
        assert {Q + n * MINUTE for n in range(10, 16)} <= opens

    run(rig, main)


def test_an_invalidation_makes_every_series_wait_for_a_new_read() -> None:
    rig, exchange = make_candle_hub()

    async def main() -> None:
        await rig.boot(25)
        candles = rig.hub.candles
        assert candles is not None
        await feed_minute(rig, Q + 10 * MINUTE)
        before = len(exchange.calls)
        rig.hub.invalidate_all("the PC woke up")
        assert candles.counters.rechecks == 1
        facts = candles.series_facts(BTC)
        assert facts is not None
        assert all(f.hole_since_mono_ns is not None for f in facts)
        await rig.hold(10)
        assert [c for c in exchange.calls[before:] if c.timeframe == "1m"], "read again"
        facts = candles.series_facts(BTC) or ()
        assert all(f.hole_since_mono_ns is None for f in facts)

    run(rig, main)


# --- an hour, the comparison with REST, and the end ----------------------------------------------


def test_an_hour_of_stream_builds_the_coarser_bars_and_the_closed_hour_is_compared_with_rest() -> (
    None
):
    rig, exchange = make_candle_hub()
    bad = coarse_bar(Timeframe.H1, Q)
    exchange.replaced[(Timeframe.H1, Q)] = KlineBar(
        open_time_ms=bad.open_time_ms,
        close_time_ms=bad.close_time_ms,
        open=bad.open,
        high=bad.high,
        low=bad.low,
        close=bad.close,
        volume=bad.volume * 2,
        quote_volume=bad.quote_volume,
        trades=bad.trades,
        taker_buy_volume=bad.taker_buy_volume,
        taker_buy_quote_volume=bad.taker_buy_quote_volume,
    )

    async def main() -> None:
        await rig.boot(25)
        driver = rig.driver
        assert isinstance(driver, QuickDriver)
        driver.rounds = 8  # a quiet hub needs a few turns of the loop per tick
        candles = rig.hub.candles
        assert candles is not None
        for n in range(10, 61):
            await feed_minute(rig, Q + n * MINUTE)
            diagnostics = rig.hub.diagnostics()
            assert diagnostics.crash_count == 0, diagnostics.crash_samples
        await rig.hold(15)
        quarters = [b for b in candles.closed(BTC, Timeframe.M15) if b.open_time_ms >= Q]
        assert [b.open_time_ms for b in quarters] == [Q + n * 15 * MINUTE for n in range(4)]
        assert {b.source for b in quarters[1:]} == {CandleSource.AGGREGATED}
        hour = candles.latest(BTC, Timeframe.H1)
        assert hour is not None
        assert hour.open_time_ms == Q
        assert hour.source is CandleSource.REST  # replaced by the REST bar after the comparison
        counters = candles.counters
        assert (counters.verify_replaced, counters.verified_ok) == (1, 0)
        verdict = candle_input(rig)
        assert verdict is not None
        assert Reason.REST_MISMATCH_REPLACED in verdict.reasons
        assert candles.coverage(BTC, Timeframe.M1).gaps == ()  # type: ignore[union-attr]
        reads = [c for c in exchange.calls if c.limit != 499]
        assert sum(call.weight for call in reads) <= 10  # a few small reads in an hour
        assert rig.hub.diagnostics().crash_count == 0

    run(rig, main)


def test_the_hub_stops_and_starts_again_with_its_bars_kept_and_nothing_left_behind() -> None:
    rig, _ = make_candle_hub()

    async def main() -> None:
        await rig.boot(25)
        candles = rig.hub.candles
        assert candles is not None
        count = candles.count(BTC, Timeframe.M15)
        await rig.hub.stop()
        assert rig.hub.live_tasks == 0
        assert candles.in_flight() == 0
        assert rig.transport.live_sessions == ()
        await rig.hub.start()
        assert rig.hub.candles is candles
        await rig.hold(20)
        assert candles.count(BTC, Timeframe.M15) == count  # kept; nothing was read twice
        assert candles.counters.rechecks == 1  # a restart distrusts what was held
        assert candles.in_flight() == 0

    run(rig, main)

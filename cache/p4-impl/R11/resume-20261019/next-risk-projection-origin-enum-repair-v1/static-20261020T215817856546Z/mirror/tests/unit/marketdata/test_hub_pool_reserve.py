"""The history bootstrap leaves the shared pool room for the book snapshots (hardening H6-F1).

The pace of ``intel.history.weight_per_min`` (600) is a sliding minute: before the fix it admitted
its whole minute at once, beside the 25 first book snapshots (500), so the shared pool (1200 of the
2400 for this process) held 1125 from 15 to 60 s after a cold start. A reconnect of every link
within that minute asks for 25 snapshots again: they were the reads the pool refused (the least
urgent reads admitted, the most urgent refused), and 22 of 25 books stayed unusable for half a
minute more. Now the bootstrap keeps free a whole round of snapshots, the other urgent reads of a
minute and one snapshot for every book that is not usable yet.

The hub is the real one over the fakes of ``hubrig``; every REST call is admitted by a REAL
``WeightBudget`` (2400 a minute, lane cap 0.5) at the weights of plan Appendix B, as the market
client does, and the hub's pool probe reads the same budget. 25 symbols are watched (15 USD-M, 10
COIN-M), every link is cut 30 s after the start. Ids and prices are SYNTHETIC.
"""

from collections.abc import Callable
from typing import Any, Final

import pytest

from tests.unit.marketdata.candlekit import KlineExchange, make_history_settings
from tests.unit.marketdata.hubkit import DSTREAM_PUBLIC, FSTREAM_PUBLIC
from tests.unit.marketdata.hubrig import HubRig, S, depth_data, dumps, make_hub
from tests.unit.marketdata.support import run_async
from trader.adapters.binance.budget import (
    DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE,
    BudgetRefusal,
    Lane,
    RefusalReason,
    WeightBudget,
)
from trader.adapters.binance.market_endpoints import DEPTH_WEIGHT_BY_LIMIT
from trader.marketdata.health import RestPoolHealth
from trader_domain.candles import kline_weight
from trader_domain.market_ports import (
    DEPTH_SNAPSHOT_WEIGHTS,
    SHARED_POOL_WEIGHT_PER_MINUTE,
    URGENT_READS_WEIGHT,
    MarketRestError,
    MarketRestFault,
    urgent_weight_reserve,
)
from trader_domain.order_book import BookState

USD_WATCH: Final = (
    "BTCUSDT",
    "ETHUSDT",
    "BTCUSDC",
    "XAUUSDT",
    "TSLAUSDT",
    "NVDAUSDT",
    "LGELECTRONICSUSDT",
    "NAVERUSDT",
    "BTCUSDT_261225",
    "ETHUSDT_261225",
    "BTCUSDT_270326",
    "USDBRLUSDT",
    "OPENAIUSDT",
    "ALLUSDT",
    "BTCDOMUSDT",
)
COIN_WATCH: Final = (
    "BTCUSD_PERP",
    "ETHUSD_PERP",
    "SOLUSD_PERP",
    "XRPUSD_PERP",
    "BNBUSD_PERP",
    "DOGEUSD_PERP",
    "BTCUSD_261225",
    "ETHUSD_261225",
    "ADAUSD_PERP",
    "LINKUSD_PERP",
)
WATCH: Final = USD_WATCH + COIN_WATCH
CUT_AT_S: Final = 30
REBUILT_WITHIN_S: Final = 15
WEIGHTS: Final = {"listing": 1, "time": 1, "book_tickers": 5, "mark_prices": 10, "schedule": 5}
"""Plan Appendix B, typed out (an oracle, not the code's tables)."""
REFUSALS: Final = {
    RefusalReason.BAN_ACTIVE: MarketRestFault.BANNED,
    RefusalReason.THROTTLE_ACTIVE: MarketRestFault.THROTTLED,
    RefusalReason.WEIGHT_CAP: MarketRestFault.BUDGET_REFUSED,
}


def weight_of(name: str, argument: Any) -> int:
    if name == "depth":
        return DEPTH_WEIGHT_BY_LIMIT[argument[2]]
    if name == "klines":
        return kline_weight(argument[3])
    return WEIGHTS[name]


class Storm:
    """A hub whose REST calls pass a real weight budget, fed depth events every second."""

    def __init__(self) -> None:
        holder: list[WeightBudget] = []
        self.rig: HubRig = make_hub(
            universe=None,
            settings_overrides={"book_watch_symbols": WATCH, "book_max_symbols": len(WATCH)},
            history=make_history_settings(),
            rest_pool=self._probe(holder),
        )
        rig = self.rig
        rig.rest.klines = KlineExchange(rig.clock).fetch_klines
        self.budget = WeightBudget(rig.clock, limit_per_minute=2400, non_protect_fraction=0.5)
        holder.append(self.budget)
        self.refused: list[tuple[int, str]] = []
        self.admitted: list[tuple[int, str, int]] = []
        original = rig.rest._enter

        async def enter(name: str, argument: Any = None) -> None:
            weight = weight_of(name, argument)
            now = rig.clock.monotonic_ns()
            try:
                self.budget.admit(Lane.DATA, weight)
            except BudgetRefusal as refusal:
                self.refused.append((now, name))
                raise MarketRestError(
                    REFUSALS[refusal.reason], "refused", retry_after_ns=refusal.retry_after_ns
                ) from None
            self.admitted.append((now, name, weight))
            await original(name, argument)

        rig.rest._enter = enter  # type: ignore[method-assign]
        self.chain: dict[str, tuple[int, int]] = {}

    @staticmethod
    def _probe(holder: list[WeightBudget]) -> Callable[[], RestPoolHealth | None]:
        def probe() -> RestPoolHealth | None:
            if not holder:
                return None
            snapshot = holder[0].snapshot()
            return RestPoolHealth(
                used_estimate=snapshot.used_estimate,
                limit_per_minute=snapshot.limit_per_minute,
                cap_non_protect=snapshot.cap_non_protect,
                own_in_window=snapshot.own_in_window,
                banned=snapshot.banned_until_mono_ns is not None,
                throttled=snapshot.throttled_until_mono_ns is not None,
            )

        return probe

    def push_depth(self) -> None:
        """One depth event per watched book; the first one of a connection covers the snapshot."""
        rig = self.rig
        for symbol in WATCH:
            if symbol == "BTCUSD_PERP":
                continue  # the canary beat of the rig feeds this book
            key = DSTREAM_PUBLIC if symbol in COIN_WATCH else FSTREAM_PUBLIC
            peers = rig.peers(key)
            if not peers:
                continue
            ident = id(peers[-1])
            seen = self.chain.get(symbol)
            if seen is None or seen[0] != ident:
                first, last, prev = 1990, 2010, 1980  # covers the snapshot id 2000
            else:
                prev = seen[1]
                first, last = prev + 1, prev + 10
            self.chain[symbol] = (ident, last)
            rig.rest.snapshot_ids[symbol] = last  # a fresh snapshot is at the stream position
            frame = dumps(
                {
                    "stream": f"{symbol.lower()}@depth@100ms",
                    "data": depth_data(rig.record(symbol), rig.now_ms, first, last, prev),
                }
            )
            for peer in peers:
                peer.push_text(frame)

    async def second(self) -> None:
        self.rig.push_beat(marks=None)
        self.push_depth()
        await self.rig.driver.advance(S)

    def cut_all(self) -> None:
        for key in (FSTREAM_PUBLIC, DSTREAM_PUBLIC):
            for peer in self.rig.peers(key):
                peer.reset_peer()

    def synced(self) -> int:
        count = 0
        for symbol in WATCH:
            snapshot = self.rig.hub.view.symbol(symbol)
            count += snapshot is not None and snapshot.book_state is BookState.SYNCED
        return count

    def peak_in_a_minute(self) -> int:
        peak = 0
        for index, (at, _, _) in enumerate(self.admitted):
            peak = max(
                peak,
                sum(weight for when, _, weight in self.admitted[: index + 1] if at - when < 60 * S),
            )
        return peak


def test_a_reconnect_of_every_link_half_a_minute_after_a_cold_start_refuses_no_snapshot() -> None:
    storm = Storm()
    synced_after_cut: list[int] = []

    async def main() -> None:
        async with storm.rig.hub:
            for _ in range(CUT_AT_S):
                await storm.second()
            assert storm.synced() == len(WATCH)
            storm.cut_all()
            for _ in range(REBUILT_WITHIN_S):
                await storm.second()
                synced_after_cut.append(storm.synced())

    run_async(main())
    assert [name for _, name in storm.refused if name == "depth"] == []
    assert storm.refused == []
    assert synced_after_cut[-1] == len(WATCH), synced_after_cut
    pages = [weight for _, name, weight in storm.admitted if name == "klines"]
    assert 0 < sum(pages) <= 1200 - urgent_weight_reserve(len(WATCH), 1000)  # in the room left
    assert storm.peak_in_a_minute() <= 1200


def test_the_reserve_is_a_round_of_snapshots_and_the_other_urgent_reads() -> None:
    assert DEPTH_SNAPSHOT_WEIGHTS == DEPTH_WEIGHT_BY_LIMIT  # the adapter's table, mirrored in L0
    assert SHARED_POOL_WEIGHT_PER_MINUTE == DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE
    assert URGENT_READS_WEIGHT == 6 * 5 * 2 + 8 + 20 + 2
    assert urgent_weight_reserve(25, 1000) == 590
    assert urgent_weight_reserve(25, 100) == 25 * 5 + 90
    assert urgent_weight_reserve(0, 5) == 90


def test_the_reserve_refuses_what_no_depth_limit_or_count_can_be() -> None:
    for bad_books in (-1, True, 2.0):
        with pytest.raises(ValueError, match="max_books"):
            urgent_weight_reserve(bad_books, 1000)  # type: ignore[arg-type]
    for bad_limit in (0, 1001, 1000.0, True):
        with pytest.raises(ValueError, match="snapshot_limit"):
            urgent_weight_reserve(25, bad_limit)  # type: ignore[arg-type]

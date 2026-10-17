"""H6 audit C: the whole hub on a REAL WeightBudget (2400/min, lane cap 0.5) with Appendix-B weights.

The hub, its books, the snapshot scheduler, the reconciler, the clock keeper, the refreshers and the
candle keeper (with its history bootstrap at the registry pace) run on virtual time over the test
rig of tests/unit/marketdata. Only the REST port is wrapped: every call is admitted by the real
WeightBudget with the weight of an ORACLE typed from Appendix B (not the code's tables), exactly as
BinanceMarketClient does (BudgetRefusal -> MarketRestError with the same fault and wait). A ledger
records every admitted and every refused call. Scenarios:

  cold     : cold start of a 25-symbol watch set, 6 minutes
  storm    : cold start, then at t=90 s (bootstrap running) every connection is cut, 5 minutes more
  steady   : cold start, wait for the bootstrap to finish, then 12 quiet minutes
  nomark   : steady + the mark stream is dead for 4 minutes (premiumIndex fallback)
  ban      : cold start, a 418 with Retry-After 300 at t=120 s, 8 more minutes
  throttle : cold start, a 429 with Retry-After 60 at t=120 s, 5 more minutes
"""

import asyncio
import sys
import time
from collections import Counter, defaultdict
from typing import Any

from tests.unit.marketdata.candlekit import (
    MINUTE,
    KlineExchange,
    make_history_settings,
    minute_bar,
)
from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
)
from tests.unit.marketdata.hubrig import S, depth_data, dumps, make_hub
from tests.unit.marketdata.support import run_async
from tests.unit.marketdata.test_hub_candles import kline_frame
from trader.adapters.binance.budget import BudgetRefusal, Lane, RefusalReason, WeightBudget
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.order_book import BookState

ORACLE_DEPTH = {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}
USD_WATCH = [
    "BTCUSDT", "ETHUSDT", "BTCUSDC", "XAUUSDT", "TSLAUSDT", "NVDAUSDT", "LGELECTRONICSUSDT",
    "NAVERUSDT", "BTCUSDT_261225", "ETHUSDT_261225", "BTCUSDT_270326", "USDBRLUSDT",
    "OPENAIUSDT", "ALLUSDT", "BTCDOMUSDT",
]
COIN_WATCH = [
    "BTCUSD_PERP", "ETHUSD_PERP", "SOLUSD_PERP", "XRPUSD_PERP", "BNBUSD_PERP", "DOGEUSD_PERP",
    "BTCUSD_261225", "ETHUSD_261225", "ADAUSD_PERP", "LINKUSD_PERP",
]
import os

WATCH_N = int(os.environ.get("H6_WATCH", "25"))
WATCH = USD_WATCH + COIN_WATCH
if WATCH_N != 25:
    from tests.unit.marketdata.hubrig import make_hub as _mk

    _probe = _mk(universe=None)
    _all = [
        r.symbol
        for venue in (ContractVenue.USD_M, ContractVenue.COIN_M)
        for r in _probe.rest.records(venue)
        if r.is_trading and r.symbol not in WATCH
    ]
    WATCH = (WATCH + _all)[:WATCH_N]
COIN_SET = {s for s in WATCH if s.endswith(("_PERP",)) or "USD_" in s}
assert len(WATCH) == WATCH_N


def oracle_klines(limit: int) -> int:
    if limit < 100:
        return 1
    if limit < 500:
        return 2
    if limit <= 1000:
        return 5
    return 10


def oracle_weight(name: str, argument: Any) -> int:
    if name == "listing" or name == "time":
        return 1
    if name == "book_tickers":
        return 5
    if name == "mark_prices":
        return 10
    if name == "schedule":
        return 5
    if name == "depth":
        return ORACLE_DEPTH[argument[2]]
    if name == "klines":
        return oracle_klines(argument[3])
    raise AssertionError(name)


class Sim:
    def __init__(self, history: bool = True) -> None:
        self.rig = make_hub(
            universe=None,
            settings_overrides={"book_watch_symbols": tuple(WATCH), "book_max_symbols": max(25, len(WATCH))},
            history=make_history_settings() if history else None,
        )
        self.timeline: list[tuple[int, int, int]] = []
        rig = self.rig
        self.exchange = KlineExchange(rig.clock)
        rig.rest.klines = self.exchange.fetch_klines
        self.budget = WeightBudget(rig.clock, limit_per_minute=2400, non_protect_fraction=0.5)
        # ledger rows: (mono_ns, utc_ns, name, weight, admitted, kind)
        self.ledger: list[tuple[int, int, str, int, bool, str]] = []
        original = rig.rest._enter

        async def enter(name: str, argument: Any = None) -> None:
            weight = oracle_weight(name, argument)
            kind = name
            if name == "klines":
                kind = "klines_page" if argument[3] == 499 else "klines_small"
            now = rig.clock.monotonic_ns()
            utc = rig.clock.now_utc_ns()
            try:
                self.budget.admit(Lane.DATA, weight)
            except BudgetRefusal as refusal:
                self.ledger.append((now, utc, name, weight, False, kind))
                fault = {
                    RefusalReason.BAN_ACTIVE: MarketRestFault.BANNED,
                    RefusalReason.THROTTLE_ACTIVE: MarketRestFault.THROTTLED,
                    RefusalReason.WEIGHT_CAP: MarketRestFault.BUDGET_REFUSED,
                }[refusal.reason]
                raise MarketRestError(fault, "refused", retry_after_ns=refusal.retry_after_ns) from None
            self.ledger.append((now, utc, name, weight, True, kind))
            await original(name, argument)

        rig.rest._enter = enter  # type: ignore[method-assign]
        self.peer_seen: dict[Any, int] = {}
        self.chain: dict[str, int] = {}
        self.last_minute = rig.now_ms // MINUTE
        self.t0 = rig.clock.monotonic_ns()
        self.synced_at: int | None = None
        self.bootstrap_done_at: int | None = None
        self.sync_samples: list[tuple[int, int]] = []

    # -- frames ---------------------------------------------------------------------------
    def key_of(self, symbol: str, route: str) -> Any:
        coin = symbol in COIN_SET
        if route == "public":
            return DSTREAM_PUBLIC if coin else FSTREAM_PUBLIC
        return DSTREAM_MARKET if coin else FSTREAM_MARKET

    def push_depth(self) -> None:
        rig = self.rig
        now = rig.now_ms
        for symbol in WATCH:
            key = self.key_of(symbol, "public")
            peers = rig.peers(key)
            if not peers:
                continue
            ident = id(peers[-1])
            record = rig.record(symbol)
            tag = f"{symbol}"
            if self.peer_seen.get(tag) != ident:
                self.peer_seen[tag] = ident
                first, last, prev = 1990, 2010, 1980  # covers the snapshot id 2000
            else:
                prev = self.chain[tag]
                first, last = prev + 1, prev + 10
            self.chain[tag] = last
            frame = dumps(
                {
                    "stream": f"{symbol.lower()}@depth@100ms",
                    "data": depth_data(record, now, first, last, prev),
                }
            )
            for peer in peers:
                peer.push_text(frame)

    def push_klines(self) -> None:
        rig = self.rig
        now_ms = rig.now_ms
        minute = now_ms // MINUTE
        if minute > self.last_minute and now_ms % MINUTE >= 1_000:
            closed_open = (minute - 1) * MINUTE
            for symbol in WATCH:
                for peer in rig.peers(self.key_of(symbol, "market")):
                    peer.push_text(kline_frame(symbol, minute_bar(closed_open)))
            self.last_minute = minute

    def books_synced(self) -> int:
        count = 0
        for symbol in WATCH:
            snapshot = self.rig.hub.view.symbol(symbol)
            if snapshot is not None and snapshot.book_state is BookState.SYNCED:
                count += 1
        return count

    # -- one second -----------------------------------------------------------------------
    async def second(self, *, market: bool = True) -> None:
        rig = self.rig
        rig.push_beat(marks=None, market=market)
        self.push_depth()
        self.push_klines()
        await rig.driver.advance(S)
        elapsed = (rig.clock.monotonic_ns() - self.t0) // S
        synced = self.books_synced()
        if synced == len(WATCH) and self.synced_at is None:
            self.synced_at = elapsed
        if elapsed % 10 == 0:
            self.sync_samples.append((elapsed, synced))
        self.timeline.append((elapsed, synced, self.budget.snapshot().own_in_window))
        keeper = rig.hub.diagnostics().keeper
        if keeper is not None and self.bootstrap_done_at is None and keeper.bootstraps_complete:
            self.bootstrap_done_at = elapsed

    async def seconds(self, count: int, **kw: Any) -> None:
        for _ in range(count):
            await self.second(**kw)

    def cut_all(self) -> None:
        for key in (FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET):
            for peer in self.rig.peers(key):
                peer.reset_peer()

    # -- analysis -------------------------------------------------------------------------
    def report(self, label: str) -> dict[str, Any]:
        rows = [r for r in self.ledger if r[4]]
        refused = [r for r in self.ledger if not r[4]]
        sliding_peak = 0
        peak_at = 0
        for i, row in enumerate(rows):
            total = sum(r[3] for r in rows[: i + 1] if row[0] - r[0] < 60 * S)
            if total > sliding_peak:
                sliding_peak, peak_at = total, (row[0] - self.t0) // S
        fixed: dict[int, int] = defaultdict(int)
        for row in rows:
            fixed[row[1] // (60 * S)] += row[3]
        by_kind = Counter()
        for row in rows:
            by_kind[row[5]] += row[3]
        refused_by = Counter(r[2] for r in refused)
        first = min(fixed) if fixed else 0
        per_min = [fixed[m] for m in sorted(fixed)]
        out = {
            "label": label,
            "calls": len(rows),
            "weight_total": sum(r[3] for r in rows),
            "sliding_60s_peak": sliding_peak,
            "sliding_peak_at_s": peak_at,
            "fixed_minute_weights": per_min,
            "fixed_minute_peak": max(per_min) if per_min else 0,
            "weight_by_kind": dict(by_kind),
            "refused_calls": len(refused),
            "refused_by_read": dict(refused_by),
            "books_all_synced_at_s": self.synced_at,
            "bootstrap_complete_at_s": self.bootstrap_done_at,
            "sync_samples": self.sync_samples[:12],
        }
        del first
        return out


def pretty(report: dict[str, Any]) -> None:
    for key, value in report.items():
        print(f"  {key}: {value}")


async def scenario(name: str) -> Sim:
    sim = Sim(history=not name.endswith("_nohist"))
    name = name.removesuffix("_nohist")
    rig = sim.rig
    async with rig.hub:
        if name == "cold":
            await sim.seconds(360)
        elif name == "storm":
            await sim.seconds(90)
            sim.cut_all()
            await sim.seconds(300)
        elif name == "plan30":
            await sim.seconds(30)
        elif name == "plan90":
            await sim.seconds(90)
        elif name == "storm30":
            await sim.seconds(30)
            sim.cut_all()
            await sim.seconds(240)
        elif name == "storm_double":
            await sim.seconds(15)
            sim.cut_all()
            await sim.seconds(30)
            sim.cut_all()
            await sim.seconds(240)
        elif name == "steady":
            await sim.seconds(240)
            while sim.bootstrap_done_at is None and (rig.clock.monotonic_ns() - sim.t0) // S < 900:
                await sim.seconds(10)
            mark = len(sim.ledger)
            await sim.seconds(720)
            sim.mark = mark  # type: ignore[attr-defined]
        elif name == "nomark":
            await sim.seconds(300)
            await sim.seconds(240, market=False)
            await sim.seconds(120)
        elif name.startswith(("ban@", "throttle@")):
            kind, _, rest = name.partition("@")
            at, _, wait = rest.partition(":")
            await sim.seconds(int(at))
            sim.budget.record_throttle(418 if kind == "ban" else 429, int(wait))
            sim.ban_window = (int(at), int(wait))  # type: ignore[attr-defined]
            await sim.seconds(int(wait) + 240)
        elif name == "ban":
            await sim.seconds(120)
            sim.budget.record_throttle(418, 300)
            await sim.seconds(500)
        elif name == "throttle":
            await sim.seconds(120)
            sim.budget.record_throttle(429, 60)
            await sim.seconds(300)
        else:
            raise SystemExit("unknown scenario")
    return sim


def main() -> None:
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or ["cold"]
    for name in names:
        started = time.time()
        sim = run_async(scenario(name))
        print(f"=== {name} (wall {time.time() - started:.1f}s)")
        pretty(sim.report(name))
        if name.startswith(("ban@", "throttle@")):
            at, wait = sim.ban_window  # type: ignore[attr-defined]
            start_ban = at * S + sim.t0
            during = [r for r in sim.ledger if start_ban <= r[0] < start_ban + wait * S]
            print(f"  during the wait of {wait}s: admitted={sum(1 for r in during if r[4])} refused={sum(1 for r in during if not r[4])}")
            print("  refused by read:", dict(Counter(r[2] for r in during if not r[4])))
            first = min((r[0] for r in sim.ledger if r[4] and r[0] >= start_ban + wait * S), default=None)
            print("  first admitted call after the wait at +%s s" % (None if first is None else (first - start_ban) // S - wait))
            tl = [t for t in sim.timeline if at + wait - 2 <= t[0] <= at + wait + 80 and t[0] % 4 == 0]
            print("  timeline after the wait:", tl)
        if name in {"ban", "throttle"}:
            window = 300 if name == "ban" else 60
            start_ban = 120 * S + sim.t0
            during = [r for r in sim.ledger if start_ban <= r[0] < start_ban + window * S]
            print(f"  during the {name}: admitted={sum(1 for r in during if r[4])} refused={sum(1 for r in during if not r[4])}")
            print(f"  refused per second during the wait: {sum(1 for r in during if not r[4]) / window:.2f}")
            print("  refused by read:", dict(Counter(r[2] for r in during if not r[4])))
            after = [r for r in sim.ledger if r[0] >= start_ban + window * S and r[4]]
            print(f"  admitted in the 90 s after the wait: {sum(1 for r in after if r[0] < start_ban + (window + 90) * S)}")
        if "--timeline" in sys.argv:
            print("  timeline (s, books synced, own weight in 60 s):", [t for t in sim.timeline if 0 <= t[0] <= 200 and t[0] % 5 == 0])
        if name == "steady":
            mark = sim.mark  # type: ignore[attr-defined]
            rows = [r for r in sim.ledger[mark:] if r[4]]
            minutes = len({r[1] // (60 * S) for r in rows})
            kinds = Counter()
            for r in rows:
                kinds[r[5]] += r[3]
            print(f"  steady 12 min: weight {sum(r[3] for r in rows)} over {minutes} fixed minutes; by kind {dict(kinds)}")


main()

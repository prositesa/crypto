"""Scratch benchmark (no product code): cost of a pure, closed-vocabulary trigger evaluator.

Toy model of the Phase 10 trigger engine core: plans indexed by symbol, an AND of closed predicates
(PRICE_CROSS with direction, VOLUME_RATIO, BTC_CALM, FUNDING_BOUNDS, SPREAD_MAX, TIME_WINDOW), the
plan's valid_until checked against BOTH the event time and the receive-time "now" (exchange-corrected),
one fire per plan. Events are pre-decoded (Decimal fields), as the Phase 3 decoder hands them over.

Measures, on this host: microseconds per event for 1, 5 and 20 plans on the symbol, and the replay
rate of a synthetic shortlisted stream (bookTicker + aggTrade + markPrice). Also runs two planted
bugs to show that a golden-stream oracle catches them.

Run: .venv/Scripts/python.exe -I .cache/p10-design/test-strategist/bench_trigger.py
"""

import random
import time
from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal as D

UP, DOWN = 1, -1


@dataclass(frozen=True, slots=True)
class Event:
    seq: int
    kind: str  # "book" | "agg" | "mark"
    symbol: str
    e_ms: int  # exchange event time E
    rx_ms: int  # our receive time on the exchange-corrected clock
    bid: D = D(0)
    ask: D = D(0)
    price: D = D(0)
    qty: D = D(0)
    funding: D = D(0)


@dataclass(slots=True)
class SymState:
    bid: D = D(0)
    ask: D = D(0)
    last_mid_side: dict = field(default_factory=dict)  # plan_id -> -1/0/+1 relative to its level
    vol: deque = field(default_factory=deque)  # (e_ms, quote)
    vol_sum: D = D(0)
    funding: D | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    pid: str
    symbol: str
    level: D
    direction: int
    vol_window_ms: int
    vol_min_quote: D
    btc_max_abs_bps: int
    funding_lo: D
    funding_hi: D
    spread_max_bps: int
    valid_from_ms: int
    valid_until_ms: int


class Engine:
    def __init__(self, plans: list[Plan], *, bug_until_inclusive: bool = False,
                 bug_rx_ignored: bool = False) -> None:
        self.by_symbol: dict[str, list[Plan]] = {}
        for p in plans:
            self.by_symbol.setdefault(p.symbol, []).append(p)
        self.state: dict[str, SymState] = {}
        self.fired: set[str] = set()
        self.btc_ref: deque = deque()  # (e_ms, mid)
        self.bug_until_inclusive = bug_until_inclusive
        self.bug_rx_ignored = bug_rx_ignored
        self.out: list[tuple[str, int]] = []

    def _btc_calm(self, max_abs_bps: int) -> bool:
        if len(self.btc_ref) < 2:
            return False  # unknown is never PASS
        first, last = self.btc_ref[0][1], self.btc_ref[-1][1]
        return abs(last - first) * 10000 <= first * max_abs_bps

    def on_event(self, ev: Event) -> None:
        st = self.state.get(ev.symbol)
        if st is None:
            st = self.state[ev.symbol] = SymState()
        if ev.kind == "book":
            st.bid, st.ask = ev.bid, ev.ask
            if ev.symbol == "BTCUSDT":
                self.btc_ref.append((ev.e_ms, (ev.bid + ev.ask) / 2))
                while self.btc_ref and self.btc_ref[0][0] < ev.e_ms - 60_000:
                    self.btc_ref.popleft()
        elif ev.kind == "agg":
            q = ev.price * ev.qty
            st.vol.append((ev.e_ms, q))
            st.vol_sum += q
        elif ev.kind == "mark":
            st.funding = ev.funding
        plans = self.by_symbol.get(ev.symbol)
        if not plans or st.bid == 0:
            return
        mid = (st.bid + st.ask) / 2
        for p in plans:
            if p.pid in self.fired:
                continue
            until_ok = (ev.e_ms <= p.valid_until_ms) if self.bug_until_inclusive else (ev.e_ms < p.valid_until_ms)
            if not self.bug_rx_ignored:
                until_ok = until_ok and ev.rx_ms < p.valid_until_ms
            side = UP if mid > p.level else (DOWN if mid < p.level else 0)
            prev = st.last_mid_side.get(p.pid)
            st.last_mid_side[p.pid] = side
            if not until_ok or ev.e_ms < p.valid_from_ms:
                continue
            if prev is None or side != p.direction or prev == p.direction:
                continue
            # VOLUME_RATIO over the plan window (trim lazily per plan window)
            while st.vol and st.vol[0][0] < ev.e_ms - p.vol_window_ms:
                st.vol_sum -= st.vol.popleft()[1]
            if st.vol_sum < p.vol_min_quote:
                continue
            if st.funding is None or not (p.funding_lo <= st.funding <= p.funding_hi):
                continue
            if (st.ask - st.bid) * 10000 > mid * p.spread_max_bps:
                continue
            if not self._btc_calm(p.btc_max_abs_bps):
                continue
            self.fired.add(p.pid)
            self.out.append((p.pid, ev.seq))


def synth(n_events: int, symbols: list[str], seed: int) -> list[Event]:
    rng = random.Random(seed)
    price = {s: D(100) if s != "BTCUSDT" else D(60000) for s in symbols}
    t = 1_000_000
    evs = []
    for i in range(n_events):
        t += rng.randint(0, 3)
        s = rng.choice(symbols)
        p = price[s]
        step = (p / 10000) * rng.randint(-3, 3)
        p = price[s] = (p + step).quantize(D("0.01"))
        k = rng.random()
        lag = 120 + rng.randint(0, 80)
        if k < 0.6:
            evs.append(Event(i, "book", s, t, t + lag, bid=p - D("0.01"), ask=p + D("0.01")))
        elif k < 0.97:
            evs.append(Event(i, "agg", s, t, t + lag, price=p, qty=D(rng.randint(1, 50))))
        else:
            evs.append(Event(i, "mark", s, t, t + lag, funding=D("0.0001")))
    return evs


def plans_for(symbols: list[str], per_symbol: int, t0: int, span: int, seed: int) -> list[Plan]:
    rng = random.Random(seed)
    out = []
    for s in symbols:
        base = D(100) if s != "BTCUSDT" else D(60000)
        for j in range(per_symbol):
            out.append(Plan(f"{s}-{j}", s, base * (1 + D(rng.randint(-20, 20)) / 10000),
                            rng.choice([UP, DOWN]), 30_000, D(500), 80, D("-0.001"), D("0.001"),
                            15, t0, t0 + rng.randint(span // 4, span)))
    return out


def bench(per_symbol: int, *, never_fire: bool = False) -> None:
    symbols = ["BTCUSDT"] + [f"S{i}USDT" for i in range(39)]
    evs = synth(200_000, symbols, 7)
    plans = plans_for(symbols, per_symbol, evs[0].e_ms, evs[-1].e_ms - evs[0].e_ms, 11)
    if never_fire:  # worst case: every plan is evaluated to the volume predicate on every cross
        plans = [Plan(p.pid, p.symbol, p.level, p.direction, p.vol_window_ms, D(10) ** 12,
                      p.btc_max_abs_bps, p.funding_lo, p.funding_hi, p.spread_max_bps,
                      p.valid_from_ms, p.valid_until_ms) for p in plans]
    eng = Engine(plans)
    t = time.perf_counter()
    for ev in evs:
        eng.on_event(ev)
    dt = time.perf_counter() - t
    print(f"{'never-fire ' if never_fire else ''}plans/symbol {per_symbol:>2}: {len(plans):>4} plans, {len(evs)} events, "
          f"{dt / len(evs) * 1e6:.2f} us/event, {len(evs) / dt:,.0f} events/s, fired {len(eng.out)}")


def planted() -> None:
    """Golden-stream style check: replaying the same stream twice gives the same fires; planted
    bugs (inclusive valid_until; receive time ignored) change the fire set on edge events."""
    symbols = ["BTCUSDT", "AUSDT"]
    t0 = 1_000_000
    plan = Plan("A-1", "AUSDT", D("100.00"), UP, 30_000, D(0), 1000, D(-1), D(1), 1000, t0, t0 + 5_000)
    evs = [
        Event(0, "book", "BTCUSDT", t0, t0 + 150, bid=D(59999), ask=D(60001)),
        Event(1, "book", "BTCUSDT", t0 + 1, t0 + 151, bid=D(59999), ask=D(60001)),
        Event(2, "mark", "AUSDT", t0 + 2, t0 + 152, funding=D("0.0001")),
        Event(3, "book", "AUSDT", t0 + 3, t0 + 153, bid=D("99.98"), ask=D("99.99")),
        # crosses UP exactly AT valid_until (event time) -> must not fire
        Event(4, "book", "AUSDT", t0 + 5_000, t0 + 5_150, bid=D("100.01"), ask=D("100.02")),
    ]
    late = [*evs[:4],
            # crosses before valid_until by event time but ARRIVES after it -> must not fire
            Event(4, "book", "AUSDT", t0 + 4_900, t0 + 5_050, bid=D("100.01"), ask=D("100.02"))]
    # offset error: the corrected receive time is BEFORE E (negative apparent lag, possible within
    # the +/-147 ms uncertainty of the Phase 3 LagMonitor); the event is exactly at valid_until
    skew = [*evs[:4], Event(4, "book", "AUSDT", t0 + 5_000, t0 + 4_990, bid=D("100.01"), ask=D("100.02"))]
    for name, stream in (("at-until", evs), ("late-arrival", late), ("skew-at-until", skew)):
        good = Engine([plan]); good_out = [good.on_event(e) for e in stream] and good.out
        b1 = Engine([plan], bug_until_inclusive=True); [b1.on_event(e) for e in stream]
        b2 = Engine([plan], bug_rx_ignored=True); [b2.on_event(e) for e in stream]
        print(f"{name:>12}: correct fires {good_out}, bug inclusive-until fires {b1.out}, "
              f"bug rx-ignored fires {b2.out}")


if __name__ == "__main__":
    for k in (1, 5, 20):
        bench(k)
    for k in (5, 20, 80):
        bench(k, never_fire=True)
    planted()

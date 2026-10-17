"""Scratch benchmark (no product code): the cost of the Phase 10-11 test shapes on this host.

1. scanner pass: one 1 s all-market pass over 823 symbols (ring buffers, 3 return windows, an EWMA
   sigma, a z-score, rank, family fairness, a BTC shock filter) -> ms per pass.
2. position-management properties (Hypothesis, Fraction oracle, Decimal code): isolated USD-M
   liquidation price from a bracket, protective stop never beyond liquidation, trailing stop
   monotone, size never rises after a loss -> seconds per 100 examples.
3. a stateful plan-lifecycle machine (create, event, advance clock, risk toggles, crash/restart):
   invariants "no dispatch at or after valid_until", "every dispatch has a fresh APPROVED recheck",
   "at most one dispatch per plan" -> seconds per 100 examples at 20-30 steps; plus planted bugs.

Run: .venv/Scripts/python.exe -I .cache/p10-design/test-strategist/bench_props.py
"""

import random
import time
from collections import deque
from decimal import ROUND_DOWN, ROUND_UP, Context, Decimal
from fractions import Fraction
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule

set_hypothesis_home_dir(Path(__file__).resolve().parent / "hyp")
CTX = Context(prec=34)

# ---------------------------------------------------------------- 1. scanner pass
FAMILIES = ("PERP", "QUARTER", "TRADFI", "COINM")


def scanner_bench(n_symbols: int = 823, passes: int = 300) -> float:
    rng = random.Random(3)
    syms = [f"S{i}" for i in range(n_symbols)]
    fam = {s: FAMILIES[0] if i < 568 else FAMILIES[1 + i % 3] for i, s in enumerate(syms)}
    hist = {s: deque(maxlen=300) for s in syms}
    ewma = dict.fromkeys(syms, 0.0)
    price = dict.fromkeys(syms, 100.0)
    t = time.perf_counter()
    for _ in range(passes):
        for s in syms:  # one !miniTicker@arr / !markPrice@arr row per symbol per second
            price[s] *= 1 + rng.gauss(0, 0.0005)
            hist[s].append(price[s])
        btc = hist[syms[0]]
        shock = len(btc) > 60 and abs(btc[-1] / btc[-60] - 1) > 0.01
        scored = []
        for s in syms:
            h = hist[s]
            if len(h) < 61:
                continue
            r1, r5, r60 = h[-1] / h[-2] - 1, h[-1] / h[-6] - 1, h[-1] / h[-61] - 1
            ewma[s] = 0.97 * ewma[s] + 0.03 * r1 * r1
            sig = ewma[s] ** 0.5 or 1e-9
            z = r5 / (sig * 5 ** 0.5)
            scored.append((-abs(round(z, 9)), s, fam[s], r60))
        scored.sort()
        quota = {"PERP": 12, "QUARTER": 2, "TRADFI": 3, "COINM": 3}
        short = []
        for _, s, f, _r in scored:
            if shock and f != "TRADFI":
                continue
            if quota[f] > 0:
                quota[f] -= 1
                short.append(s)
    return (time.perf_counter() - t) / passes * 1000


# ---------------------------------------------------------------- 2. position-management formulas
BRACKETS = [  # (notional floor, cap, mmr, cum)  BTCUSDT-like, decimal strings in the real code
    (Decimal(0), Decimal(50000), Decimal("0.004"), Decimal(0)),
    (Decimal(50000), Decimal(250000), Decimal("0.005"), Decimal(50)),
    (Decimal(250000), Decimal(1000000), Decimal("0.01"), Decimal(1300)),
    (Decimal(1000000), Decimal(10000000), Decimal("0.025"), Decimal(16300)),
]


def bracket(notional: Decimal) -> tuple[Decimal, Decimal]:
    for lo, hi, mmr, cum in BRACKETS:
        if lo <= notional < hi:
            return mmr, cum
    return BRACKETS[-1][2], BRACKETS[-1][3]


def liq_isolated(side: int, qty: Decimal, entry: Decimal, wallet: Decimal) -> Decimal:
    """Binance USD-M isolated, one-way: LP = (WB + cum - side*Q*EP) / (Q*MMR - side*Q)."""
    mmr, cum = bracket(qty * entry)
    num = CTX.subtract(CTX.add(wallet, cum), side * qty * entry)
    den = CTX.subtract(qty * mmr, side * qty)
    return CTX.divide(num, den)


def protective_stop(side: int, entry: Decimal, liq: Decimal, want: Decimal, buf: Decimal,
                    tick: Decimal) -> Decimal | None:
    """The stop the code may place: at most `want`, never closer to liq than buf x |entry-liq|."""
    limit = liq + side * buf * abs(entry - liq)
    stop = max(want, limit) if side == 1 else min(want, limit)
    rounding = ROUND_UP if side == 1 else ROUND_DOWN  # toward the entry
    stop = (stop / tick).to_integral_value(rounding=rounding) * tick
    if (side == 1 and stop >= entry) or (side == -1 and stop <= entry):
        return None  # no valid stop: the entry must be refused (fail closed)
    return stop


def trail(side: int, stop: Decimal, best: Decimal, callback: Decimal, tick: Decimal) -> Decimal:
    cand = best * (1 - side * callback)
    rounding = ROUND_UP if side == 1 else ROUND_DOWN
    cand = (cand / tick).to_integral_value(rounding=rounding) * tick
    return max(stop, cand) if side == 1 else min(stop, cand)


def size_after(prev_size: Fraction, outcome_r: Fraction, base: Fraction) -> Fraction:
    """Toy sizing: never above base, never above prev after a loss (M§26)."""
    if outcome_r < 0:
        return min(prev_size, base) * Fraction(3, 4)
    return min(base, prev_size * Fraction(5, 4))


money = st.decimals(min_value=Decimal("0.01"), max_value=Decimal(200000), places=2,
                    allow_nan=False, allow_infinity=False)


@settings(max_examples=100, deadline=None, database=None, suppress_health_check=[HealthCheck.too_slow])
@given(side=st.sampled_from([1, -1]), entry=money,
       lev=st.integers(1, 125), qty=st.decimals(Decimal("0.001"), Decimal(50), places=3),
       want_bps=st.integers(1, 5000), buf=st.sampled_from([Decimal("0.1"), Decimal("0.25")]),
       moves=st.lists(st.integers(-300, 300), max_size=40))
def prop_stop_and_trail(side, entry, lev, qty, want_bps, buf, moves):
    tick = Decimal("0.01")
    wallet = CTX.divide(qty * entry, Decimal(lev))
    liq = liq_isolated(side, qty, entry, wallet)
    want = entry * (1 - side * Decimal(want_bps) / 10000)
    stop = protective_stop(side, entry, liq, want, buf, tick)
    if stop is None:
        return
    f_stop, f_liq = Fraction(stop), Fraction(liq)
    assert (f_stop > f_liq) if side == 1 else (f_stop < f_liq)  # never beyond liquidation
    best = entry
    for m in moves:
        px = best * (1 + Decimal(m) / 10000)
        best = max(best, px) if side == 1 else min(best, px)
        new = trail(side, stop, best, Decimal("0.01"), tick)
        assert (new >= stop) if side == 1 else (new <= stop)  # only tightens
        assert (Fraction(new) > f_liq) if side == 1 else (Fraction(new) < f_liq)
        stop = new


@settings(max_examples=100, deadline=None, database=None)
@given(outcomes=st.lists(st.fractions(min_value=-3, max_value=5, max_denominator=100), max_size=50))
def prop_no_martingale(outcomes):
    base = Fraction(1, 100)
    size = base
    for r in outcomes:
        new = size_after(size, r, base)
        if r < 0:
            assert new <= size
        assert new <= base
        size = new


# ---------------------------------------------------------------- 3. stateful plan lifecycle
PLANT = {"until_inclusive": False, "skip_recheck_when_cached": False, "refire_after_restart": False}


class Lifecycle(RuleBasedStateMachine):
    @initialize()
    def boot(self):
        self.now = 0
        self.plans = {}  # pid -> valid_until
        self.fired_journal = set()  # durable
        self.fired_mem = set()
        self.limit_hash = 0
        self.kill = False
        self.cached = {}  # pid -> (verdict time, limit hash)
        self.log = []  # (pid, now, recheck_time, verdict)

    @rule(ttl=st.integers(1, 20_000))
    def create(self, ttl):
        pid = f"p{len(self.plans)}"
        self.plans[pid] = self.now + ttl

    @rule(dt=st.integers(0, 6_000))
    def advance(self, dt):
        self.now += dt

    @rule()
    def change_limits(self):
        self.limit_hash += 1

    @rule()
    def toggle_kill(self):
        self.kill = not self.kill

    @rule()
    def crash_restart(self):
        self.fired_mem = set() if PLANT["refire_after_restart"] else set(self.fired_journal)
        self.cached = {}

    @rule()
    def toggle_symbol_busy(self):
        self.busy = not getattr(self, "busy", False)

    def _recheck(self, pid):
        if PLANT["skip_recheck_when_cached"] and pid in self.cached:
            return self.cached[pid]
        v = (self.now, self.limit_hash, self.kill, "REJECTED" if self.kill else "APPROVED")
        self.cached[pid] = v
        return v

    @precondition(lambda self: self.plans)
    @rule(data=st.data())
    def event_crosses(self, data):
        pid = data.draw(st.sampled_from(sorted(self.plans)))
        until = self.plans[pid]
        alive = self.now <= until if PLANT["until_inclusive"] else self.now < until
        if not alive or pid in self.fired_mem:
            return
        t, h, k, verdict = self._recheck(pid)
        if verdict != "APPROVED" or getattr(self, "busy", False):
            return  # refused, or approved but deferred by a later precondition (symbol busy)
        self.fired_journal.add(pid)  # journal first
        self.fired_mem.add(pid)
        self.log.append((pid, self.now, t, h, k, self.limit_hash, self.kill))

    @invariant()
    def no_dispatch_at_or_after_until(self):
        for pid, at, *_ in self.log:
            assert at < self.plans[pid]

    @invariant()
    def every_dispatch_has_a_fresh_recheck_of_the_current_state(self):
        for _pid, at, t, h, k, h_now, k_now in self.log:
            assert at - t <= 5_000 and h == h_now and k == k_now and not k_now

    @invariant()
    def at_most_once(self):
        pids = [p for p, *_ in self.log]
        assert len(pids) == len(set(pids))


Lifecycle.TestCase.settings = settings(max_examples=100, stateful_step_count=25, deadline=None,
                                       database=None, suppress_health_check=[HealthCheck.too_slow])


def timed(fn, label):
    t = time.perf_counter()
    try:
        fn()
        ok = "pass"
    except AssertionError:
        ok = "FAIL (caught)"
    except Exception as exc:  # noqa: BLE001 - report hypothesis errors as caught failures
        ok = f"FAIL ({type(exc).__name__})"
    print(f"{label:<55} {time.perf_counter() - t:6.2f} s  {ok}")


if __name__ == "__main__":
    print(f"scanner pass, 823 symbols: {scanner_bench():.2f} ms per 1 s pass (laptop)")
    timed(prop_stop_and_trail, "property stop/liq/trail, 100 examples")
    timed(prop_no_martingale, "property no-martingale, 100 examples")
    timed(Lifecycle.TestCase().runTest, "stateful lifecycle, 100 x 25 steps")
    for bug in PLANT:
        PLANT[bug] = True
        timed(Lifecycle.TestCase().runTest, f"  planted {bug}")
        PLANT[bug] = False

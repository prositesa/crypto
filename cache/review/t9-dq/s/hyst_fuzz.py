"""Fuzz the hysteresis: the shown state is never better than a recent immediate raw verdict, never stuck."""

import random
import sys

sys.path.insert(0, ".")

from tests.unit.domain.quality_support import NOW, POLICY, S, verdict
from trader_domain.market_quality import DataState, InputKind, Reason, VerdictHysteresis, status_of

P = POLICY
rng = random.Random(7)
STATES = list(DataState)
LONG = {DataState.DESYNC, DataState.CROSSED}
violations = []
stuck = []
runs = 0
for run in range(400):
    h = VerdictHysteresis(P)
    t = NOW
    raws = []  # (t, rank, held)
    shown_hist = []
    # random piecewise-constant raw sequence with random holds on STALE/INVALID
    state = rng.choice(STATES)
    held_ok = rng.random() < 0.5
    remaining = 0
    for step in range(900):
        if remaining <= 0:
            state = rng.choice([DataState.FRESH] * 4 + STATES)
            remaining = rng.choice([1, 1, 2, 3, 5, 10, 29, 30, 31, 45, 70])
            held_ok = rng.random() < 0.4
        remaining -= 1
        hold = P.enter_hold_dev_ms if (held_ok and state in (DataState.STALE, DataState.INVALID)) else 0
        raw = verdict(InputKind.PRICE, state, hold_ms=hold)
        t += S
        shown = h.apply("s", raw, t).state
        raws.append((t, raw.state.rank, hold > 0))
        shown_hist.append((t, shown.rank, shown))
        # I1: shown >= worst immediate raw in the last clear hold
        window = [r for (tt, r, held) in raws if t - tt < P.clear_hold_ns and not held]
        if window and shown.rank < max(window):
            violations.append((run, step, shown.value, max(window)))
        # I2: shown <= worst raw of the last (2 x clear hold + 2 s), counting held raws by their raw rank, or LAGGING fallback
        long_window = [r for (tt, r, held) in raws if t - tt <= 2 * P.clear_hold_ns + 2 * S]
        if shown.rank > max(max(long_window), DataState.LAGGING.rank):
            stuck.append((run, step, shown.value, max(long_window)))
    runs += 1
print(f"{runs} runs x 900 ticks; I1 violations (shown better than a recent immediate raw): {len(violations)} {violations[:3]}")
print(f"I2 violations (shown worse than anything seen in 62 s): {len(stuck)} {stuck[:3]}")

# idempotence: applying the same raw at the same instant twice changes nothing
h = VerdictHysteresis(P)
raw = verdict(InputKind.MARK, DataState.STALE)
a = h.apply("x", raw, NOW)
b = h.apply("x", raw, NOW)
print("idempotent at the same instant:", a == b)

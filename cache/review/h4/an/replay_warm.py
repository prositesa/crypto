"""Play the committed T18 'weekend' recording into the REAL hub, once cold (as the tests do) and once with
the per-symbol activity rate already warmed up (what the hub is after ~5 minutes of running)."""

import collections
import sys

from tests.integration.marketdata.recording import ALL_BOOK_TICKER, TICKER_SUFFIX, load_recording
from tests.integration.marketdata.replay import Replay
from trader.marketdata.state import MarketStateStore
from trader_domain.market_quality import DataState

WARM = "warm" in sys.argv
recording = load_recording("weekend")

# per-symbol rate of changes in the recording (rows with a new update id), per second of the window
rows = collections.defaultdict(set)
for frame in recording.frames:
    if frame.stream == ALL_BOOK_TICKER or frame.stream.endswith(TICKER_SUFFIX):
        rows[frame.symbol].add(frame.data["u"])
window_s = recording.window_ms / 1000.0
rates = {symbol: len(ids) / window_s for symbol, ids in rows.items()}

if WARM:
    original = MarketStateStore.set_listing

    def patched(self, listing):
        applied = original(self, listing)
        now = self._clock.monotonic_ns()
        for symbol in applied.added:
            meta = self._meta[symbol]
            rate = rates.get(symbol, 0.0)
            if rate > 0:
                meta.activity._weight = rate * self._policy.activity_window_s
                meta.activity._last_ns = now
        return applied

    MarketStateStore.set_listing = patched

result = Replay(recording).run()
trace = result.trace
per_symbol = collections.defaultdict(lambda: collections.Counter())
reasons = collections.defaultdict(collections.Counter)
n_pass = 0
for second in trace.seconds:
    if second < 9000:
        continue
    n_pass += 1
    for symbol, verdict in trace.symbols[second].items():
        if verdict.excluded:
            continue
        per_symbol[symbol][verdict.state.name] += 1
        if verdict.state.rank >= DataState.STALE.rank:
            for r in verdict.reasons[:2]:
                reasons[symbol][r.name] += 1
print("mode:", "WARM" if WARM else "COLD (as the tests run it)", "| passes after warm-up:", n_pass)
bad = {s: c for s, c in per_symbol.items() if any(DataState[k].rank >= DataState.STALE.rank for k in c)}
print(f"symbols scored: {len(per_symbol)}; with at least one pass at STALE or worse: {len(bad)}")
for s, c in sorted(bad.items(), key=lambda kv: -sum(v for k, v in kv[1].items() if DataState[k].rank >= 3)):
    worse = sum(v for k, v in c.items() if DataState[k].rank >= DataState.STALE.rank)
    print(f"  {s:16s} rate {rates.get(s, 0):6.2f}/s  closed passes {worse:3d}/{n_pass}  {dict(c)}  {dict(reasons[s])}")

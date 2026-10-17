"""Evaluate a proposed fix (monkeypatched, nothing in the tree changes): compare an EXPIRING pending
entry with its covering ticker instead of dropping it unchecked.

Measures on the captures that carry a bookTicker stream: (a) false mismatches on the clean replays,
(b) detection of a corrupted top quantity versus the shipped behaviour.
"""

import random
import sys
from collections import Counter

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
import trader.marketdata.book_sync as bs  # noqa: E402
import trader.marketdata.topcheck as tc  # noqa: E402
from top_corrupt import WITH_TICKERS  # noqa: E402
from replay_all import Replay, src_dq, src_live_shapes  # noqa: E402
from trader_domain.market_quality import TOPCHECK_MISMATCH_LIMIT  # noqa: E402


class ExpiryCheck(tc.TopCrossCheck):
    def _expire(self, now_mono_ns):
        dropped = 0
        pending = self._pending
        while pending and now_mono_ns - pending[0].recorded_ns > self._grace_ns:
            entry = pending.popleft()
            dropped += 1
            cover = self._covering(entry.update_id)
            if cover is None:
                self._uncovered += 1
            elif cover.quote == entry.quote:
                self._matched += 1
                self._streak = 0
            else:
                self._mismatched += 1
                self._streak += 1
                self._max_streak = max(self._max_streak, self._streak)
        self._expired += dropped
        return dropped


orig_tick = bs.BookSynchroniser._tick


def tick(self, entry, now, requests):
    orig_tick(self, entry, now, requests)
    if entry.topcheck is not None and entry.topcheck.streak >= TOPCHECK_MISMATCH_LIMIT:
        self._pull_book(entry, bs.SyncReason.TOP_MISMATCH, now)


def main():
    patched = len(sys.argv) > 1 and sys.argv[1] == "patched"
    if patched:
        bs.TopCrossCheck = ExpiryCheck
        bs.BookSynchroniser._tick = tick
    sources = [s for s in src_live_shapes() + src_dq() if s["name"] in WITH_TICKERS]
    print("mode:", "expiry-compare" if patched else "shipped")
    for src in sources:
        r = Replay(src).run()
        print("  clean", src["name"], "state", r["state"], "top (matched, mismatched, uncovered, expired, regress)", r["top"], "desyncs", r["desyncs"])
    rng = random.Random(9)
    totals = Counter()
    for src in sources:
        n = Replay(src).run()["applied"]
        for k in sorted(rng.sample(range(5, n - 5), min(8, n - 10))):
            r = Replay(src, fault=("top", k)).run()
            if r is None or not r["fault_applied"]:
                continue
            det, heal = r["detected_after_events"], r["healed_after_events"]
            if det is not None and (heal is None or det <= heal):
                totals["DETECTED"] += 1
                totals["detected_ms_max"] = max(totals["detected_ms_max"], r["detected_ms"] or 0)
            elif heal is not None:
                totals["HEALED"] += 1
                totals["wrong_ms_before_heal_max"] = max(totals["wrong_ms_before_heal_max"], r["healed_ms"])
                if r["healed_ms"] > 2000:
                    totals["HEALED_after_2s"] += 1
            else:
                totals["OPEN"] += 1
    print("corrupted top:", dict(totals))


if __name__ == "__main__":
    main()

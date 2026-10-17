"""H2: corrupt the best-bid quantity (pu chain intact) on every capture that has a bookTicker stream.

Classify each run: DETECTED (book withdrawn, TOP_MISMATCH), HEALED (the exchange rewrote that level
before detection: the book became right again on its own), or OPEN (still wrong and usable at the
end of the capture). Times are on the replay clock (the recorded arrival times).
"""

import random
import sys
from collections import Counter

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from replay_all import Replay, src_dq, src_live_shapes  # noqa: E402

WITH_TICKERS = {"live-shapes/c2 BTCUSDT", "live-shapes/c2 NVDAUSDT", "live-shapes/c2 BTCUSDT_261225",
                "live-shapes/c3 BTCUSD_PERP", "dq-rules/c3 BTCUSDT", "dq-rules/c3 NETUSDT",
                "dq-rules/c3 PUNDIXUSDT"}


def main():
    per = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    rng = random.Random(9)
    totals = Counter()
    rows = []
    for src in src_live_shapes() + src_dq():
        if src["name"] not in WITH_TICKERS:
            continue
        clean = Replay(src).run()
        n = clean["applied"]
        for k in sorted(rng.sample(range(5, n - 5), min(per, n - 10))):
            r = Replay(src, fault=("top", k)).run()
            if r is None or not r["fault_applied"]:
                totals["not-applied"] += 1
                continue
            if r["detected_after_events"] is not None and (r["healed_after_events"] is None or r["detected_after_events"] <= r["healed_after_events"]):
                cls = "DETECTED"
                rows.append((src["name"], k, cls, r["detected_after_events"], r["detected_ms"], r["desyncs"]))
            elif r["healed_after_events"] is not None:
                cls = "HEALED"
                rows.append((src["name"], k, cls, r["healed_after_events"], r["healed_ms"], r["top"]))
            else:
                cls = "OPEN"
                rows.append((src["name"], k, cls, None, r["open_ms"], r["top"], r["state"]))
            totals[cls] += 1
    print(dict(totals))
    for row in rows:
        print("  ", row)


if __name__ == "__main__":
    main()

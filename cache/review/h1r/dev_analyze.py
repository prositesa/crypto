"""H1r: offline analysis of live_dev_ws.jsonl: MD-24 (|mid - mark| / mark) as the hub computes it.

For every mark row: the deviation of the newest THROTTLED top (!bookTicker) of the symbol, and, for
the symbols with a per-symbol stream, of the newest REAL-TIME top. A symbol is counted INVALID-like
when the throttled deviation stays above 100 bps for at least 3000 ms (data.enter_hold_ms.dev) and
LAGGING-like above 50 bps; for each such episode the age of the throttled top and the deviation of
the REAL-TIME top at the same moment (when there is one) are reported.
"""

from __future__ import annotations

import collections
import json
import sys
from decimal import Decimal

PATH = "C:/Users/NSDAA/CRYPTO/.cache/review/h1r/live_dev_ws.jsonl"
FAIL_BPS = Decimal(100)
WARN_BPS = Decimal(50)
HOLD_MS = 3000


def main() -> None:
    thr: dict[str, tuple[int, Decimal, int]] = {}  # symbol -> (arrival ms, mid, row E)
    rt: dict[str, tuple[int, Decimal]] = {}
    counts: collections.Counter[str] = collections.Counter()
    episode_start: dict[str, int] = {}
    episodes: list[tuple[str, int, int, float, int, str]] = []
    worst: dict[str, float] = {}
    rows_thr: dict[str, list[tuple[int, Decimal]]] = collections.defaultdict(list)
    above_warn = collections.Counter()
    with open(PATH, encoding="utf-8") as handle:
        for line in handle:
            t_ns, text = json.loads(line)
            t_ms = t_ns // 1_000_000
            doc = json.loads(text)
            stream = doc.get("stream")
            if stream is None:
                counts["<control>"] += 1
                continue
            counts[stream if not stream.endswith("@bookTicker") else "<sym>@bookTicker"] += 1
            data = doc["data"]
            if stream == "!bookTicker" or stream.endswith("@bookTicker"):
                b, a = Decimal(data["b"]), Decimal(data["a"])
                if b <= 0 or a <= 0:
                    continue
                mid = (b + a) / 2
                if stream == "!bookTicker":
                    thr[data["s"]] = (t_ms, mid, data["E"])
                    rows_thr[data["s"]].append((t_ms, mid))
                else:
                    rt[data["s"]] = (t_ms, mid)
            elif stream.startswith("!markPrice@arr"):
                for row in data:
                    s = row["s"]
                    mark = Decimal(row["p"])
                    if s not in thr or mark <= 0:
                        continue
                    t_top, mid, _ = thr[s]
                    dev = float(abs(mid - mark) / mark * 10000)
                    worst[s] = max(worst.get(s, 0.0), dev)
                    if dev > float(WARN_BPS):
                        above_warn[s] += 1
                    if dev > float(FAIL_BPS):
                        start = episode_start.setdefault(s, t_ms)
                        if t_ms - start >= HOLD_MS and (s, start) not in {(e[0], e[1]) for e in episodes}:
                            rtdev = ""
                            if s in rt:
                                rdev = float(abs(rt[s][1] - mark) / mark * 10000)
                                rtdev = f" real-time top dev {rdev:.1f} bps (age {t_ms - rt[s][0]} ms)"
                            episodes.append((s, start, t_ms, dev, t_ms - t_top, rtdev))
                    else:
                        episode_start.pop(s, None)
    print("frames by stream:", dict(counts))
    print("symbols with a throttled top:", len(thr), " with a real-time top:", sorted(rt))
    print("symbols whose throttled mid ever deviated > 50 bps from the mark:", len(above_warn))
    for s, n in above_warn.most_common(15):
        print(f"   {s:22s} mark rows above 50 bps: {n:4d}  worst {worst[s]:.1f} bps  throttled rows {len(rows_thr[s])}")
    print("INVALID-like episodes (throttled deviation > 100 bps held >= 3000 ms):", len(episodes))
    for s, start, at, dev, age, rtdev in episodes[:20]:
        print(f"   {s:22s} held from +{start % 100000} ms, at hold end dev {dev:.1f} bps, throttled top age {age} ms{rtdev}")
    # what happened at the next throttled row after each episode
    for s, start, at, dev, age, rtdev in episodes[:20]:
        later = [m for (t, m) in rows_thr[s] if t > at]
        print(f"   {s}: next throttled mids after the episode: {[str(m) for m in later[:3]]}")


if __name__ == "__main__":
    main()

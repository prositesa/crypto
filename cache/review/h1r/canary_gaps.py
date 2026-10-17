"""H1: canary gaps per capture and connection vs the configured limits."""

from __future__ import annotations

import collections
import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import all_timed  # noqa: E402

CANARY = {
    ("fstream", "public"): lambda stream, data: stream == "!bookTicker",
    ("fstream", "market"): lambda stream, data: stream.startswith("!markPrice@arr"),
    ("dstream", "public"): lambda stream, data: stream == "btcusd_perp@depth@100ms",
    ("dstream", "market"): lambda stream, data: stream == "btcusd_perp@markPrice@1s",
}

times = collections.defaultdict(list)
firsts = {}
src_meta = {}
for fr in all_timed():
    if fr.r_ns == 0:
        continue
    text = fr.text
    if text.startswith('{"stream"'):
        end = text.index('","data"')
        stream = text[len('{"stream":"'):end]
    else:
        continue
    key = (fr.host, fr.route if fr.host == "fstream" else ("public" if "depth" in stream else "market" if "markPrice" in stream else "x"))
    if key in CANARY and CANARY[key](stream, None):
        times[(fr.src, key)].append(fr.r_ns)
    src_meta[fr.src] = (fr.host, fr.route)

print("src, connection, canary frames, median gap ms, p99 gap ms, max gap ms, gaps > 1s, gaps > 3s")
for (src, key), ts in sorted(times.items()):
    if len(ts) < 3:
        continue
    gaps = sorted((b - a) / 1e6 for a, b in zip(ts, ts[1:]))
    med = gaps[len(gaps) // 2]
    p99 = gaps[int(len(gaps) * 0.99)]
    print(f"{src:44s} {key[0]}/{key[1]:7s} n={len(ts):6d} median={med:8.1f} p99={p99:8.1f} max={gaps[-1]:8.1f} >1s={sum(1 for g in gaps if g > 1000)} >3s={sum(1 for g in gaps if g > 3000)}")

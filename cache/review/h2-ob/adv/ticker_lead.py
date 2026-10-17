"""How long can a real-time bookTicker row be AHEAD of the depth stream on the same connection?

For every ticker row (u_t, arrival) the delay until the first depth event with u >= u_t arrives.
A proposed guard ("a ticker newer than the book for longer than data.verify_grace_ms = 2 s means the
book lost an event") is safe only if this delay stays well below 2 s on the captures.
"""

import bisect
import json
import sys
from collections import defaultdict

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from replay_all import src_dq, src_live_shapes, src_architect  # noqa: E402


def main():
    for src in src_live_shapes() + src_dq() + src_architect():
        sym = src["symbol"]
        ticks, depth = [], []
        for ts, text in src["frames"]:
            obj = json.loads(text)
            data = obj.get("data") if isinstance(obj, dict) else None
            if not isinstance(data, dict) or data.get("s") != sym:
                continue
            if data.get("e") == "bookTicker" and not obj.get("stream", "").startswith("!"):
                ticks.append((ts, data["u"]))
            elif data.get("e") == "depthUpdate":
                depth.append((ts, data["u"]))
        if not ticks or not depth:
            continue
        # depth u is increasing in arrival order on a clean capture
        us = [u for _, u in depth]
        delays = []
        unresolved = 0
        first_depth = depth[0][0]
        for ts, u in ticks:
            if ts < first_depth:
                continue
            k = bisect.bisect_left(us, u)
            if k >= len(us):
                unresolved += 1
                continue
            delays.append((depth[k][0] - ts) / 1e6)
        delays.sort()
        n = len(delays)
        print(f"{src['name']:32} tickers {len(ticks):5} depth {len(depth):4} "
              f"lead ms p50 {delays[n // 2]:7.1f} p99 {delays[min(n - 1, n * 99 // 100)]:7.1f} "
              f"max {delays[-1]:7.1f} min {delays[0]:7.1f} unresolved-at-end {unresolved}")


if __name__ == "__main__":
    main()

"""Shape statistics of the seven captured pump minutes (sibling capture rest/agg2, REST aggTrades), for FX-3.

For each window: the base price (median of the first 20 s, i.e. before t0), the extreme price after t0 (max for an
up move, min for a down move), the move in bps, the time from t0 to the first trade at 50% and 90% of the move, the
largest 1 s and 5 s log moves (bps), the trades and quote USD per second at the busiest second, and how much of the
move was given back by the end of the window. CAPTURED inputs, ESTIMATE outputs (a handful of events).

Run: C:/Python314/python.exe -I calibrate_fx3.py <agg2 dir> <out json>
"""
import json
import math
import statistics
import sys
from pathlib import Path


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    res = {}
    for p in sorted(src.glob("*.json")):
        sym, t0 = p.stem.split("_")
        t0 = int(t0)
        rows = json.loads(p.read_text(encoding="utf-8"))
        pre = [float(r["p"]) for r in rows if r["T"] < t0]
        post = [(r["T"], float(r["p"]), float(r["p"]) * float(r["q"])) for r in rows if r["T"] >= t0]
        if not pre or not post:
            continue
        base = statistics.median(pre)
        hi = max(x[1] for x in post)
        lo = min(x[1] for x in post)
        up = (hi / base - 1) >= (1 - lo / base)
        ext = hi if up else lo
        move = (ext / base - 1) * 1e4
        t50 = next(t for t, px, _ in post if (px - base) / (ext - base) >= 0.5) - t0
        t90 = next(t for t, px, _ in post if (px - base) / (ext - base) >= 0.9) - t0
        sec = {}
        for t, px, qq in post:
            s = (t - t0) // 1000
            a = sec.setdefault(s, [0, 0.0, px, px])
            a[0] += 1
            a[1] += qq
            a[3] = px
        busiest = max(sec.items(), key=lambda kv: kv[1][0])
        last = {}
        for t, px, _ in post:
            last[t] = px

        def ret(w):
            best = 0.0
            pts = sorted(last.items())
            j = 0
            for i, (t, px) in enumerate(pts):
                while pts[j][0] < t - w:
                    j += 1
                best = max(best, abs(math.log(px / pts[j][1])) * 1e4)
            return best
        res[p.stem] = {
            "symbol": sym, "t0_ms": t0, "trades": len(rows), "base": base, "extreme": ext,
            "direction": "UP" if up else "DOWN", "move_bps": round(move, 1), "t50_ms": t50, "t90_ms": t90,
            "max_1s_bps": round(ret(1000), 1), "max_5s_bps": round(ret(5000), 1),
            "busiest_second": {"s_after_t0": busiest[0], "trades": busiest[1][0], "quote_usd": round(busiest[1][1])},
            "given_back_by_end_pct": round((ext - post[-1][1]) / (ext - base) * 100, 1),
            "window_end_after_t0_ms": post[-1][0] - t0,
            "cut_at_4000_trades": len(rows) == 4000,
        }
    out.write_text(json.dumps({"label": "CAPTURED inputs, ESTIMATE statistics (7 events, not a sample)",
                               "source": ".cache/p10-design/marketdata-feasibility/rest/agg2", "events": res},
                              indent=1), encoding="utf-8")
    for k, v in res.items():
        print(k, v["direction"], v["move_bps"], "bps t50", v["t50_ms"], "t90", v["t90_ms"], "1s", v["max_1s_bps"],
              "5s", v["max_5s_bps"], "busiest", v["busiest_second"], "gave back", v["given_back_by_end_pct"], "%",
              "end", v["window_end_after_t0_ms"], "cut" if v["cut_at_4000_trades"] else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())

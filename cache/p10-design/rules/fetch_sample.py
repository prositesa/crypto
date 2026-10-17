"""Phase 10-11 rules design: a small, stratified, keyless sample for first-look priors (2026-10-15).

Universe: USD-M USDT COIN perpetuals in TRADING status, listed >= 60 days, from the snapshot saved by
probe_universe.py. Four 24h-quote-volume tiers, 6 symbols each, picked at evenly spaced ranks inside the
tier (no cherry-picking): A >= 100M, B 20M-100M, C 5M-20M (just above the Phase 4 floor), D 1M-5M (below it).
Per symbol: 30 days of 5m klines (9 requests, limit 1000, weight 5 each) and the fundingRate history over the
same window (1 request). Pacing: one request every 2.6 s (about 23 per minute, at most about 115 weight per
minute), and a 30 s pause whenever the IP's used weight passes 1200 (another research job shares the IP).
Output: sample/<SYMBOL>-5m.json (full kline rows) and sample/<SYMBOL>-funding.json.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "sample"
DAYS = 30
TIERS = (("A", 100e6, 1e15), ("B", 20e6, 100e6), ("C", 5e6, 20e6), ("D", 1e6, 5e6))
PER_TIER = 6
n_req = 0


def get(path: str, params: dict):
    global n_req
    url = f"https://fapi.binance.com{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(5):
        time.sleep(2.6)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "p10-rules-design/1"})
            with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https host
                n_req += 1
                w = int(r.headers.get("X-MBX-USED-WEIGHT-1M") or 0)
                body = json.loads(r.read())
            if w > 1200:
                print("  ip weight", w, "pausing 30 s", flush=True)
                time.sleep(30)
            return body
        except urllib.error.HTTPError as e:
            if e.code in (418, 429):
                print("  HTTP", e.code, "stopping", flush=True)
                raise
            if attempt == 4:
                raise
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(url)


def pick() -> list[tuple[str, str, float]]:
    info = json.loads((HERE / "fapi_exchangeInfo.json").read_text())
    tick = json.loads((HERE / "fapi_ticker24h.json").read_text())
    now_ms = int(time.time() * 1000)
    ok = {
        s["symbol"] for s in info["symbols"]
        if s.get("status") == "TRADING" and s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT"
        and s.get("underlyingType") == "COIN" and now_ms - int(s.get("onboardDate") or now_ms) >= 60 * 86_400_000
    }
    vol = sorted(((t["symbol"], float(t["quoteVolume"])) for t in tick if t["symbol"] in ok), key=lambda x: -x[1])
    chosen = []
    for name, lo, hi in TIERS:
        tier = [x for x in vol if lo <= x[1] < hi]
        step = len(tier) / PER_TIER
        for i in range(PER_TIER):
            s, v = tier[int(i * step + step / 2)]
            chosen.append((name, s, v))
    return chosen


def main() -> None:
    OUT.mkdir(exist_ok=True)
    chosen = pick()
    (OUT / "chosen.json").write_text(json.dumps(chosen))
    end = (int(time.time() * 1000) // 300_000) * 300_000
    start = end - DAYS * 86_400_000
    for tier, s, v in chosen:
        path = OUT / f"{s}-5m.json"
        if not path.exists():
            rows, t = [], start
            while t < end:
                page = get("/fapi/v1/klines", {"symbol": s, "interval": "5m", "startTime": t, "endTime": end - 1, "limit": 1000})
                if not page:
                    break
                rows += page
                t = int(page[-1][0]) + 300_000
            path.write_text(json.dumps(rows))
        fpath = OUT / f"{s}-funding.json"
        if not fpath.exists():
            fr = get("/fapi/v1/fundingRate", {"symbol": s, "startTime": start, "endTime": end, "limit": 1000})
            fpath.write_text(json.dumps(fr))
        print(tier, s, round(v / 1e6, 1), "M", "requests so far", n_req, flush=True)
    print("done", n_req, "requests", flush=True)


if __name__ == "__main__":
    main()

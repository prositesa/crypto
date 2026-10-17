"""Strategy Lab first look: "enter a few minutes before the hourly close with the momentum, exit at the close".

The user's anecdote (2026-10-15): someone trades 4 minutes before the 1h candle closes, with the momentum,
closes at the candle close, and made millions. This tests that rule honestly on Binance USD-M perpetuals:

* data: public 1m klines from fapi (no key), the top-N COIN perpetuals by 24h quote volume, last DAYS days;
* rule: at minute E of every hour (E in 50, 54, 56, 58), r = close of minute E-1 / open of minute 0 - 1;
  enter in the sign of r when |r| > k * sigma, where sigma is the std of the same hour-to-date return over
  the previous 168 hours (no look-ahead); exit at the close of minute 59;
* variant "vol": also require the volume of the last 5 minutes above 2x their average of the previous 168 hours;
* costs: taker both sides 0.05% + 0.05% plus the live quoted spread (one full spread per round trip);
  "maker" is the optimistic case 0.02% + 0.02% with no spread and every order filled;
* walk-forward: parameters are chosen on the first half of the days only, then judged on the second half.

Reversal (trading against the momentum) is reported too: its gross mean is minus the momentum gross mean.
Research only, stdlib only, writes under .cache/research.
"""

import json
import math
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

FAPI = "https://fapi.binance.com"
HERE = Path(__file__).resolve().parent
CACHE = HERE / "klines"
TOP_N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
DAYS = int(sys.argv[2]) if len(sys.argv) > 2 else 120
ENTRY_MINUTES = (50, 54, 56, 58)
KS = (0.0, 0.5, 1.0, 1.5, 2.0)
LOOKBACK_H = 168
TAKER_BPS = 5.0
MAKER_BPS = 2.0
weight_used = 0


def get(path: str, params: dict | None = None):
    global weight_used
    url = f"{FAPI}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "strategy-lab-research/1"})
            with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https host
                weight_used = int(r.headers.get("X-MBX-USED-WEIGHT-1M") or 0)
                body = json.loads(r.read())
            if weight_used > 1000:
                time.sleep(20)
            return body
        except urllib.error.HTTPError as e:
            if e.code in (418, 429):
                time.sleep(float(e.headers.get("Retry-After") or 60))
                continue
            raise
        except OSError:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"failed {url}")


def universe() -> list[tuple[str, float]]:
    info = get("/fapi/v1/exchangeInfo")
    coin = {
        s["symbol"]
        for s in info["symbols"]
        if s.get("status") == "TRADING" and s.get("contractType") == "PERPETUAL"
        and s.get("quoteAsset") == "USDT" and s.get("underlyingType") == "COIN"
    }
    tick = get("/fapi/v1/ticker/24hr")
    vols = sorted(((t["symbol"], float(t["quoteVolume"])) for t in tick if t["symbol"] in coin), key=lambda x: -x[1])
    return vols[:TOP_N]


def spreads(symbols: list[str]) -> dict[str, float]:
    book = {b["symbol"]: b for b in get("/fapi/v1/ticker/bookTicker")}
    out = {}
    for s in symbols:
        b = book.get(s)
        bid, ask = float(b["bidPrice"]), float(b["askPrice"])
        out[s] = (ask - bid) / ((ask + bid) / 2) * 1e4
    return out


def klines(symbol: str) -> list[list[float]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{symbol}-{DAYS}d.json"
    if path.exists():
        return json.loads(path.read_text())
    end = (int(time.time() * 1000) // 3_600_000) * 3_600_000  # last full hour
    start = end - DAYS * 86_400_000
    rows, t = [], start
    while t < end:
        page = get("/fapi/v1/klines", {"symbol": symbol, "interval": "1m", "startTime": t, "endTime": end - 1, "limit": 1000})
        if not page:
            break
        rows += [[int(k[0]), float(k[1]), float(k[4]), float(k[5])] for k in page]  # open time, open, close, volume
        t = int(page[-1][0]) + 60_000
    path.write_text(json.dumps(rows))
    return rows


def hours(rows: list[list[float]]) -> list[dict]:
    """Complete hours only: 60 consecutive minutes starting at minute 0."""
    by = {}
    for ot, o, c, v in rows:
        by.setdefault(ot // 3_600_000, {})[(ot // 60_000) % 60] = (o, c, v)
    out = []
    for h in sorted(by):
        m = by[h]
        if len(m) == 60:
            out.append({"h": h, "o": [m[i][0] for i in range(60)], "c": [m[i][1] for i in range(60)], "v": [m[i][2] for i in range(60)]})
    return out


_features: dict[tuple[int, int], list[tuple[int, float, float, float, float, float]]] = {}


def features(hs: list[dict], entry: int) -> list[tuple[int, float, float, float, float, float]]:
    """Per hour after the lookback: (index, hour-to-date log return, its trailing sigma, last-5-minute volume,
    its trailing mean, forward log return to the close). Trailing values use only the previous LOOKBACK_H hours."""
    key = (id(hs), entry)
    if key not in _features:
        htd = [math.log(x["c"][entry - 1] / x["o"][0]) for x in hs]
        v5 = [sum(x["v"][entry - 5:entry]) for x in hs]
        out = []
        s1 = sum(htd[:LOOKBACK_H])
        s2 = sum(r * r for r in htd[:LOOKBACK_H])
        sv = sum(v5[:LOOKBACK_H])
        for i in range(LOOKBACK_H, len(hs)):
            mean = s1 / LOOKBACK_H
            sigma = math.sqrt(max(s2 / LOOKBACK_H - mean * mean, 0.0))
            fwd = math.log(hs[i]["c"][59] / hs[i]["c"][entry - 1])
            out.append((i, htd[i], sigma, v5[i], sv / LOOKBACK_H, fwd))
            s1 += htd[i] - htd[i - LOOKBACK_H]
            s2 += htd[i] ** 2 - htd[i - LOOKBACK_H] ** 2
            sv += v5[i] - v5[i - LOOKBACK_H]
        _features[key] = out
    return _features[key]


def trades(hs: list[dict], entry: int, k: float, need_vol: bool) -> list[tuple[int, float]]:
    """(hour index, gross return in bps of the momentum trade) for every hour that fires."""
    out = []
    for i, r, sigma, v5, v5_mean, fwd in features(hs, entry):
        if r == 0 or abs(r) <= k * sigma:
            continue
        if need_vol and v5 <= 2 * v5_mean:
            continue
        out.append((i, math.copysign(1, r) * fwd * 1e4))
    return out


def summary(g: list[float], cost: float) -> dict:
    if not g:
        return {"n": 0}
    m = statistics.fmean(g)
    sd = statistics.pstdev(g) if len(g) > 1 else 0.0
    return {
        "n": len(g),
        "gross_bps": round(m, 2),
        "hit": round(sum(x > 0 for x in g) / len(g), 3),
        "t": round(m / (sd / math.sqrt(len(g))), 2) if sd else 0.0,
        "net_taker_bps": round(m - cost, 2),
        "net_maker_bps": round(m - 2 * MAKER_BPS, 2),
    }


def main() -> None:
    uni = universe()
    syms = [s for s, _ in uni]
    spr = spreads(syms)
    print(f"universe: top {len(syms)} USDT COIN perpetuals by 24h quote volume, {DAYS} days of 1m klines", flush=True)
    data = {}
    for s in syms:
        rows = klines(s)
        data[s] = hours(rows)
        print(f"  {s}: {len(rows)} minutes, {len(data[s])} full hours, spread {spr[s]:.2f} bps (weight {weight_used})", flush=True)
    results = {"universe": uni, "spread_bps": spr, "days": DAYS, "grid": []}
    for need_vol in (False, True):
        for entry in ENTRY_MINUTES:
            for k in KS:
                first, second, per_sym = [], [], {}
                for s in syms:
                    hs = data[s]
                    half = (LOOKBACK_H + len(hs)) // 2  # halves of the tradable hours, after the lookback
                    cost = 2 * TAKER_BPS + spr[s]
                    ts = trades(hs, entry, k, need_vol)
                    a = [g - cost for i, g in ts if i < half]
                    b = [g - cost for i, g in ts if i >= half]
                    first += [(g, cost) for i, g in ts if i < half]
                    second += [(g, cost) for i, g in ts if i >= half]
                    per_sym[s] = {"first_net": round(statistics.fmean(a), 2) if a else None, "second_net": round(statistics.fmean(b), 2) if b else None, "n": len(ts)}
                avg_cost = statistics.fmean([c for _, c in first + second]) if first + second else 0
                row = {
                    "vol_filter": need_vol, "entry_minute": entry, "k": k,
                    "first_half": summary([g for g, _ in first], avg_cost),
                    "second_half": summary([g for g, _ in second], avg_cost),
                    "symbols_net_positive_both_halves": sum(1 for v in per_sym.values() if (v["first_net"] or -1) > 0 and (v["second_net"] or -1) > 0),
                }
                results["grid"].append(row)
                f, sh = row["first_half"], row["second_half"]
                print(f"vol={int(need_vol)} E={entry} k={k}: IS n={f.get('n')} gross={f.get('gross_bps')} t={f.get('t')} | OOS n={sh.get('n')} gross={sh.get('gross_bps')} t={sh.get('t')} net_taker={sh.get('net_taker_bps')} net_maker={sh.get('net_maker_bps')}", flush=True)
    # walk-forward: pick on the first half by gross |mean| (momentum or reversal), judge on the second half
    best = max((r for r in results["grid"] if r["first_half"].get("n", 0) >= 30), key=lambda r: abs(r["first_half"]["gross_bps"]))
    side = "momentum" if best["first_half"]["gross_bps"] > 0 else "reversal"
    sgn = 1 if side == "momentum" else -1
    oos = best["second_half"]
    results["walk_forward"] = {
        "chosen_on_first_half": {k: best[k] for k in ("vol_filter", "entry_minute", "k")}, "side": side,
        "first_half_gross_bps": sgn * best["first_half"]["gross_bps"],
        "second_half_gross_bps": sgn * oos.get("gross_bps", 0), "second_half_n": oos.get("n"),
        "second_half_net_taker_bps": round(sgn * oos.get("gross_bps", 0) - (oos.get("gross_bps", 0) - oos.get("net_taker_bps", 0)), 2),
        "second_half_net_maker_bps": round(sgn * oos.get("gross_bps", 0) - 2 * MAKER_BPS, 2),
        "second_half_t": sgn * oos.get("t", 0),
    }
    print("WALK-FORWARD:", json.dumps(results["walk_forward"]), flush=True)
    (HERE / f"hour_close_momentum-top{TOP_N}-{DAYS}d.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

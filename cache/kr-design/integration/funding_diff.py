"""Funding difference Kraken PF_ (hourly, USD) minus Binance USD-M (8 h or 4 h, USDT) over the last 30
days for five liquid coins: per-hour normalised rates, the mean difference, how often its sign holds,
and what a delta-neutral 50 USD-per-leg carry would gross before costs. Keyless public GETs through the
shared quant-xarb pacer; raw JSON under live/."""
import json
import statistics as st
import sys
import time
import datetime as dt

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/kr-design/quant-xarb")
import net  # noqa: E402

L = "C:/Users/NSDAA/CRYPTO/.cache/kr-design/integration/live/"
COINS = [("BTC", "PF_XBTUSD", "BTCUSDT"), ("ETH", "PF_ETHUSD", "ETHUSDT"), ("SOL", "PF_SOLUSD", "SOLUSDT"),
         ("XRP", "PF_XRPUSD", "XRPUSDT"), ("DOGE", "PF_DOGEUSD", "DOGEUSDT")]
now_ms = int(time.time() * 1000)
start_ms = now_ms - 30 * 86_400_000
res = {}
for coin, kr, bn in COINS:
    if coin == "BTC":
        with open(L + "funding_PF_XBTUSD.json", encoding="utf-8") as f:
            kb = json.load(f)
    else:
        kb, *_ = net.get(f"https://futures.kraken.com/derivatives/api/v3/historical-funding-rates?symbol={kr}")
        with open(L + f"funding_{kr}.json", "w", encoding="utf-8") as f:
            json.dump(kb, f)
    bb, *_ = net.get(f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={bn}&startTime={start_ms}&limit=1000", weight=1)
    with open(L + f"funding_bn_{bn}.json", "w", encoding="utf-8") as f:
        json.dump(bb, f)
    k = [(int(dt.datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp() * 1000), r["relativeFundingRate"])
         for r in kb["rates"]]
    k = [x for x in k if x[0] >= start_ms]
    b = sorted((int(r["fundingTime"]), float(r["fundingRate"])) for r in bb)
    # Binance interval from the data (4 h or 8 h)
    gaps = [round((y[0] - x[0]) / 3_600_000) for x, y in zip(b, b[1:])]
    bint = st.median(gaps) if gaps else 8
    k_h = st.mean(v for _, v in k)  # Kraken relative rate is per hour
    b_h = st.mean(v for _, v in b) / bint
    # daily sums to see persistence of the sign
    days = {}
    for t, v in k:
        days.setdefault(t // 86_400_000, [0.0, 0.0])[0] += v
    for t, v in b:
        days.setdefault(t // 86_400_000, [0.0, 0.0])[1] += v
    diffs = [a - c for a, c in days.values()]
    same_sign = sum(1 for d in diffs if (d > 0) == (st.mean(diffs) > 0)) / len(diffs)
    res[coin] = {
        "kraken_bps_per_h": round(k_h * 1e4, 4), "binance_bps_per_h": round(b_h * 1e4, 4), "binance_interval_h": bint,
        "diff_bps_per_day": round((k_h - b_h) * 24 * 1e4, 3), "diff_apr_pct": round((k_h - b_h) * 24 * 365 * 100, 2),
        "days_same_sign_share": round(same_sign, 2), "n_days": len(diffs),
        "carry_50usd_per_leg_usd_per_day": round(abs(k_h - b_h) * 24 * 50, 4),
    }
    print(coin, res[coin])
with open(L + "../funding_diff_summary.json", "w", encoding="utf-8") as f:
    json.dump({"window_days": 30, "end_utc": dt.datetime.fromtimestamp(now_ms / 1000, dt.UTC).isoformat(), "coins": res}, f, indent=1)

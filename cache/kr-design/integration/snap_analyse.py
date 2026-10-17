"""One synchronized public snapshot of Kraken PF_, Binance USD-M, Bybit linear and OKX SWAP tickers:
common coins, top-of-book spreads, the cross-venue mid gap after the USDT/USD conversion, and the
funding rate per hour on each venue. Reads live/snap_*.json; prints a table and writes snap_summary.json."""
import json
import statistics as st

L = "C:/Users/NSDAA/CRYPTO/.cache/kr-design/integration/live/"


def load(n):
    with open(L + n + ".json", encoding="utf-8") as f:
        return json.load(f)


kr = load("snap_kraken_tickers")["tickers"]
kins = {i["symbol"]: i for i in load("instruments")["instruments"]}
bn_bt = {r["symbol"]: r for r in load("snap_binance_bookticker")}
bn_pi = {r["symbol"]: r for r in load("snap_binance_premium")}
by = {r["symbol"]: r for r in load("snap_bybit_tickers")["result"]["list"]}
ok = {r["instId"]: r for r in load("snap_okx_tickers")["data"]}
okf = {r["instId"]: r for r in load("snap_okx_funding")["data"]}

usdt = next(t for t in kr if t["symbol"] == "PF_USDTUSD")
usdtusd = (usdt["bid"] + usdt["ask"]) / 2
print("Kraken PF_USDTUSD bid/ask/mark/index", usdt["bid"], usdt["ask"], usdt["markPrice"], usdt.get("indexPrice"), "mid", usdtusd)
CRYPTO_EXCLUDED = {"xStocks", "Equities", "Commodities", "Stablecoin", "Pre-IPO", "Forex", "Indices", "Real-world assets"}
rows = []
for t in kr:
    s = t["symbol"]
    if not s.startswith("PF_") or not t.get("bid") or not t.get("ask"):
        continue
    ins = kins.get(s, {})
    if ins.get("category") in CRYPTO_EXCLUDED:
        continue
    coin = ins.get("base")
    if not coin:
        continue
    kmid = (t["bid"] + t["ask"]) / 2
    row = {"coin": coin, "kr": s, "kr_spread_bps": 1e4 * (t["ask"] - t["bid"]) / kmid, "kr_vol_usd": t.get("volumeQuote") or 0,
           "kr_fund_rel_h": t.get("relativeFundingRate"), "kr_mid_usd": kmid}
    bs = coin + "USDT"
    if bs in bn_bt:
        b = bn_bt[bs]
        bmid = (float(b["bidPrice"]) + float(b["askPrice"])) / 2
        if bmid > 0:
            row["bn_gap_bps"] = 1e4 * (kmid / (bmid * usdtusd) - 1)
            row["bn_spread_bps"] = 1e4 * (float(b["askPrice"]) - float(b["bidPrice"])) / bmid
            p = bn_pi.get(bs)
            if p:
                row["bn_fund_8h"] = float(p["lastFundingRate"])
    if bs in by:
        y = by[bs]
        if y.get("bid1Price") and y.get("ask1Price"):
            ymid = (float(y["bid1Price"]) + float(y["ask1Price"])) / 2
            row["by_gap_bps"] = 1e4 * (kmid / (ymid * usdtusd) - 1)
            row["by_fund"] = float(y.get("fundingRate") or 0)
            row["by_int_h"] = float(y.get("fundingIntervalHour") or 8)
    oi = coin + "-USDT-SWAP"
    if oi in ok and ok[oi].get("bidPx") and ok[oi].get("askPx"):
        o = ok[oi]
        omid = (float(o["bidPx"]) + float(o["askPx"])) / 2
        row["ok_gap_bps"] = 1e4 * (kmid / (omid * usdtusd) - 1)
        if oi in okf:
            fr = okf[oi]
            row["ok_fund"] = float(fr.get("fundingRate") or 0)
            try:
                row["ok_int_h"] = (int(fr["nextFundingTime"]) - int(fr["fundingTime"])) / 3_600_000
            except (KeyError, ValueError):
                pass
    rows.append(row)

crypto_pf = len(rows)
on_bn = [r for r in rows if "bn_gap_bps" in r]
on_all = [r for r in rows if "bn_gap_bps" in r and "by_gap_bps" in r and "ok_gap_bps" in r]
only_kr = [r["coin"] for r in rows if "bn_gap_bps" not in r and "by_gap_bps" not in r and "ok_gap_bps" not in r]
liquid = [r for r in rows if r["kr_vol_usd"] >= 5e6]
print("crypto PF with a two-sided book:", crypto_pf, "also on Binance USD-M:", len(on_bn), "on all four:", len(on_all))
print("Kraken-only crypto coins:", len(only_kr), only_kr[:30])
print("liquid (>= 5M USD 24h on Kraken):", len(liquid))
print()
print("coin  kr_vol_M  kr_spr  bn_spr  gap_bn  gap_by  gap_ok  kr_f/h(bps)  bn_f/h  by_f/h  ok_f/h")
for r in sorted(rows, key=lambda r: -r["kr_vol_usd"])[:25]:
    def g(k):
        v = r.get(k)
        return f"{v:7.2f}" if isinstance(v, float) else "     - "
    krh = (r["kr_fund_rel_h"] or 0) * 1e4
    bnh = r.get("bn_fund_8h", 0) / 8 * 1e4 if "bn_fund_8h" in r else None
    byh = r["by_fund"] / r["by_int_h"] * 1e4 if "by_fund" in r else None
    okh = r["ok_fund"] / r["ok_int_h"] * 1e4 if "ok_fund" in r and r.get("ok_int_h") else None
    f = lambda v: f"{v:7.3f}" if v is not None else "     - "
    print(f"{r['coin']:6}{r['kr_vol_usd'] / 1e6:8.1f} {r['kr_spread_bps']:7.2f} {g('bn_spread_bps')} {g('bn_gap_bps')} {g('by_gap_bps')} {g('ok_gap_bps')}  {f(krh)}  {f(bnh)} {f(byh)} {f(okh)}")
gb = [abs(r["bn_gap_bps"]) for r in on_bn]
gl = [abs(r["bn_gap_bps"]) for r in liquid if "bn_gap_bps" in r]
print()
print("|gap to Binance| bps, all common:", "median", round(st.median(gb), 2), "p90", round(sorted(gb)[int(0.9 * len(gb))], 2), "n", len(gb))
print("|gap to Binance| bps, Kraken-liquid:", "median", round(st.median(gl), 2), "max", round(max(gl), 2), "n", len(gl))
with open(L + "../snap_summary.json", "w", encoding="utf-8") as f:
    json.dump({"usdtusd_mid": usdtusd, "rows": rows, "only_kraken": only_kr}, f, indent=0)

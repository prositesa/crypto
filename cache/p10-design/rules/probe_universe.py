"""Phase 10-11 rules design: one public, keyless snapshot of the universe (2026-10-15).

Requests (6 in total, about 60 weight): fapi exchangeInfo (1), dapi exchangeInfo (1),
fapi ticker/24hr all (40), fapi bookTicker all (5), fapi premiumIndex all (10), fapi fundingInfo (0, shared 500/5min).
Prints: tradable counts per family, 24h quote volume quantiles, spread quantiles, how many pairs pass the
Phase 4 AMENDMENT 1 proposed liquidity limits, funding interval distribution and |funding| quantiles.
Writes the raw rows next to this file for the design record.
"""

import json
import statistics
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
used = {}


def get(host: str, path: str):
    url = f"https://{host}{path}"
    req = urllib.request.Request(url, headers={"User-Agent": "p10-rules-design/1"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https host
        used[path] = r.headers.get("X-MBX-USED-WEIGHT-1M")
        return json.loads(r.read())


def q(xs, ps=(0.1, 0.25, 0.5, 0.75, 0.9)):
    xs = sorted(xs)
    return {p: xs[min(len(xs) - 1, int(p * len(xs)))] for p in ps} if xs else {}


def main() -> None:
    t0 = time.time()
    fi = get("fapi.binance.com", "/fapi/v1/exchangeInfo")
    di = get("dapi.binance.com", "/dapi/v1/exchangeInfo")
    tick = get("fapi.binance.com", "/fapi/v1/ticker/24hr")
    book = get("fapi.binance.com", "/fapi/v1/ticker/bookTicker")
    prem = get("fapi.binance.com", "/fapi/v1/premiumIndex")
    finfo = get("fapi.binance.com", "/fapi/v1/fundingInfo")
    for name, obj in (("fapi_exchangeInfo", fi), ("dapi_exchangeInfo", di), ("fapi_ticker24h", tick),
                      ("fapi_bookTicker", book), ("fapi_premiumIndex", prem), ("fapi_fundingInfo", finfo)):
        (HERE / f"{name}.json").write_text(json.dumps(obj))
    fsy = [s for s in fi["symbols"] if s.get("status") == "TRADING"]
    dsy = [s for s in di["symbols"] if s.get("contractStatus") == "TRADING"]
    fam = {}
    for s in fsy:
        k = ("USD-M", s.get("contractType"), s.get("underlyingType"), s.get("quoteAsset"))
        fam[k] = fam.get(k, 0) + 1
    for s in dsy:
        k = ("COIN-M", s.get("contractType"), s.get("underlyingType"), s.get("quoteAsset"))
        fam[k] = fam.get(k, 0) + 1
    print("TRADING usd-m", len(fsy), "coin-m", len(dsy), "total", len(fsy) + len(dsy))
    for k, v in sorted(fam.items(), key=lambda x: -x[1]):
        print("  ", k, v)
    trading = {s["symbol"]: s for s in fsy}
    vol = {t["symbol"]: float(t["quoteVolume"]) for t in tick if t["symbol"] in trading}
    bk = {}
    for b in book:
        if b["symbol"] in trading:
            bid, ask = float(b["bidPrice"]), float(b["askPrice"])
            if bid > 0 and ask > 0:
                bk[b["symbol"]] = (ask - bid) / ((ask + bid) / 2) * 1e4
    perp = [s for s in trading if trading[s].get("contractType") in ("PERPETUAL", "TRADIFI_PERPETUAL")]
    vols = [vol[s] for s in perp if s in vol]
    sprs = [bk[s] for s in perp if s in bk]
    print("usd-m perpetual-type TRADING", len(perp), "with 24h volume", len(vols))
    print("  24h quote volume quantiles (USD):", {k: round(v) for k, v in q(vols).items()})
    print("  spread quantiles (bps):", {k: round(v, 2) for k, v in q(sprs).items()})
    now_ms = int(time.time() * 1000)
    passing = []
    for s in perp:
        ct = trading[s].get("contractType")
        cap = 30 if ct == "TRADIFI_PERPETUAL" else 15
        onboard = int(trading[s].get("onboardDate") or 0)
        ok_v = vol.get(s, 0) >= 5_000_000
        ok_s = bk.get(s, 1e9) <= cap
        ok_l = now_ms - onboard >= 72 * 3_600_000
        if ok_v and ok_s and ok_l:
            passing.append(s)
    print("  pass P4 AMENDMENT 1 volume>=5M, spread cap, 72h listing:", len(passing))
    for thr in (1e6, 5e6, 2e7, 1e8, 1e9):
        print(f"  24h volume >= {thr:,.0f}:", sum(1 for v in vols if v >= thr))
    # Funding
    fr = {p["symbol"]: float(p["lastFundingRate"]) for p in prem if p["symbol"] in trading and p.get("lastFundingRate") not in (None, "")}
    nxt = {p["symbol"]: int(p.get("nextFundingTime") or 0) for p in prem if p["symbol"] in trading}
    interval = {f["symbol"]: int(f.get("fundingIntervalHours") or 8) for f in finfo}
    caps = [(f["symbol"], f.get("adjustedFundingRateCap"), f.get("adjustedFundingRateFloor")) for f in finfo]
    ivs = {}
    for s in perp:
        h = interval.get(s, 8)
        ivs[h] = ivs.get(h, 0) + 1
    print("funding interval hours over usd-m perpetual-type (fundingInfo lists", len(finfo), "adjusted symbols):", ivs)
    absfr = [abs(fr[s]) * 1e4 for s in perp if s in fr]
    print("  |lastFundingRate| quantiles (bps per interval):", {k: round(v, 2) for k, v in q(absfr, (0.5, 0.75, 0.9, 0.95, 0.99)).items()})
    big = sorted(((s, fr[s] * 1e4, interval.get(s, 8)) for s in perp if s in fr), key=lambda x: -abs(x[1]))[:10]
    print("  largest |funding| now:", [(s, round(b, 1), h) for s, b, h in big])
    print("  next funding times (distinct, UTC):", sorted({time.strftime('%H:%M', time.gmtime(v / 1000)) for v in nxt.values() if v}))
    print("  sample caps:", caps[:5])
    print("used weight per request:", used, "elapsed", round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()

import json, sys, datetime as dt
d = sys.argv[1]
def ts(ms):
    return dt.datetime.fromtimestamp(int(ms)/1000, dt.UTC).strftime('%Y-%m-%d %H:%M')
def load(n):
    with open(f"{d}/{n}", encoding="utf-8") as f:
        return json.load(f)
kl = load("kl_btc_first.json"); print("BTCUSDT first 1d kline:", ts(kl[0][0]))
print("oih_old:", load("oih_old.json"))
o = load("oih_1d.json"); print("oih 1d rows", len(o), ts(o[0]["timestamp"]), "->", ts(o[-1]["timestamp"]), "keys", list(o[0]))
t = load("taker.json"); print("taker 5m keys", list(t[0]), t[0])
t1 = load("taker_1d.json"); print("taker 1d rows", len(t1), ts(t1[0]["timestamp"]), "->", ts(t1[-1]["timestamp"]))
b = load("basis.json"); print("basis 5m", b[0])
b1 = load("basis_1d.json"); print("basis 1d rows", len(b1), ts(b1[0]["timestamp"]), "->", ts(b1[-1]["timestamp"]))
fr = load("fr_first.json"); print("funding first", [ (r["symbol"], ts(r["fundingTime"]), r["fundingRate"]) for r in fr])
ei = load("ei.json")
syms = ei["symbols"]
ct = {}
for s in syms:
    ct.setdefault(s["contractType"], 0); ct[s["contractType"]] += 1
print("contractTypes", ct)
keys = set()
for s in syms: keys |= set(s)
print("symbol keys", sorted(keys))
for name in ("QQQUSDT","SPYUSDT","IWMUSDT","TBTUSDT","TSLAUSDT","XAUUSDT"):
    m = [s for s in syms if s["symbol"] == name]
    if m:
        s = m[0]
        print(name, s["contractType"], s["status"], s.get("underlyingType"), s.get("underlyingSubType"), ts(s["onboardDate"]))
    else:
        print(name, "absent")
tradfi = [s["symbol"] for s in syms if s["contractType"] == "TRADIFI_PERPETUAL" and s["status"] == "TRADING"]
print("TRADIFI_PERPETUAL TRADING count", len(tradfi), tradfi[:80])
q = [s["symbol"] for s in syms if s["contractType"] in ("CURRENT_QUARTER","NEXT_QUARTER")]
print("quarterlies", q)
perp = [s for s in syms if s["contractType"] == "PERPETUAL" and s["status"] == "TRADING" and s["quoteAsset"] == "USDT"]
print("USDT perpetual TRADING", len(perp))

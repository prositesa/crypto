import json, collections, urllib.request
from decimal import Decimal as D
UA={"User-Agent":"p10-architect-probe/1"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30) as r: return json.loads(r.read())
fi=get("https://fapi.binance.com/fapi/v1/exchangeInfo")
t24={t["symbol"]:t for t in get("https://fapi.binance.com/fapi/v1/ticker/24hr")}
bk={b["symbol"]:b for b in get("https://fapi.binance.com/fapi/v1/ticker/bookTicker")}
def fam(s):
    ct=s.get("contractType")
    if ct=="TRADIFI_PERPETUAL": return "TRADFI_PERP"
    if ct=="PERPETUAL": return "CRYPTO_PERP"
    return "QUARTERLY"
lim={"CRYPTO_PERP":15,"QUARTERLY":25,"TRADFI_PERP":30}
res=collections.defaultdict(lambda: collections.Counter())
for s in fi["symbols"]:
    if s.get("status")!="TRADING": continue
    f=fam(s); t=t24.get(s["symbol"]); b=bk.get(s["symbol"])
    res[f]["n"]+=1
    if not t: continue
    qv=D(t["quoteVolume"]); bid,ask=D(b["bidPrice"]),D(b["askPrice"]) if b else (D(0),D(0))
    sp=float((ask-bid)/((ask+bid)/2)*10000) if bid>0 and ask>0 else 999
    if qv>=5_000_000: res[f]["vol>=5M"]+=1
    if sp<=lim[f]: res[f]["spread_ok"]+=1
    if qv>=5_000_000 and sp<=lim[f]: res[f]["both"]+=1
    if qv>=50_000_000: res[f]["vol>=50M"]+=1
    res[f]["trades_per_s_x10"]+=round(int(t.get("count") or 0)/8640)
for f,c in res.items(): print(f, dict(c))

import json, collections, urllib.request, time
UA={"User-Agent":"p10-architect-probe/1"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30) as r: return json.loads(r.read())
fi=get("https://fapi.binance.com/fapi/v1/exchangeInfo")
c=collections.Counter((s.get("contractType"), s.get("underlyingType"), s.get("quoteAsset")) for s in fi["symbols"] if s.get("status")=="TRADING")
for k,v in sorted(c.items(), key=lambda x:-x[1]): print(v,k)

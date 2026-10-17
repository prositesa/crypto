import json, math, urllib.request
UA={"User-Agent":"p10-architect-probe/1"}
with urllib.request.urlopen(urllib.request.Request("https://fapi.binance.com/fapi/v1/ticker/24hr",headers=UA),timeout=30) as r: t=json.loads(r.read())
rates=[int(x.get("count") or 0)/86400 for x in t if float(x.get("quoteVolume") or 0)>0]
msgs=sum(10*(1-math.exp(-r/10)) for r in rates)
msgs5m=sum(10*(1-math.exp(-r/10)) for x,r in zip(t,[int(x.get("count") or 0)/86400 for x in t]) if float(x.get("quoteVolume") or 0)>=5e6)
print("symbols",len(rates),"avg aggTrade msgs/s all",round(msgs),"avg msgs/s vol>=5M",round(msgs5m))
for k in (3,5):
    print("burst x",k, round(sum(10*(1-math.exp(-k*r/10)) for r in rates)))
json.dump({"symbols":len(rates),"agg_msgs_per_s_avg_all":round(msgs),"agg_msgs_per_s_avg_vol5m":round(msgs5m)},open("aggrate.json","w"))

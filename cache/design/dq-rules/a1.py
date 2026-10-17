import json, collections, time, statistics
D = ".cache/design/dq-rules/"
log = [json.loads(l) for l in open(D+"rest_log.jsonl", encoding="utf-8")]
def at(path_prefix):
    r = [x for x in log if x["path"].startswith(path_prefix)][-1]
    # exchange time at response arrival ~ PC wall time at midpoint minus offset (PC ahead 129 ms)
    mid = (r["t0_wall_ns"] + r["t1_wall_ns"]) // 2 // 1_000_000
    return mid - 129
ei = json.load(open(D+"fapi_exchangeInfo.json", encoding="utf-8"))
bt = json.load(open(D+"fapi_bookTicker.json", encoding="utf-8"))
pi = json.load(open(D+"fapi_premiumIndex.json", encoding="utf-8"))
syms = {s["symbol"]: s for s in ei["symbols"]}
rows = {r["symbol"]: r for r in bt}
t_bt = at("/fapi/v1/ticker/bookTicker")
print("bookTicker fetch exchange-time est", t_bt)
ages = []
for sym, s in syms.items():
    if s["status"]=="TRADING":
        r = rows.get(sym)
        ages.append((t_bt - r["time"], sym, s["contractType"]))
ages.sort(reverse=True)
def q(v, qs=(0,0.1,0.5,0.9,0.99,1)):
    v = sorted(v); return [round(v[int(x*(len(v)-1))]) for x in qs]
perp = [a for a,s,c in ages if c=="PERPETUAL"]
tfa = [a for a,s,c in ages if c=="TRADIFI_PERPETUAL"]
qtr = [(a,s) for a,s,c in ages if c.endswith("QUARTER")]
print("PERP n", len(perp), "book age ms [min,p10,p50,p90,p99,max]", q(perp))
print("TRADFI n", len(tfa), "book age ms", q(tfa))
print("quarterly", qtr)
print("n book age > 60s:", sum(1 for a,_,_ in ages if a>60000), " >10min:", sum(1 for a,_,_ in ages if a>600000), " >30s", sum(1 for a,_,_ in ages if a>30000))
print("perp >60s:", [(round(a/1000),s) for a,s,c in ages if a>60000 and c=="PERPETUAL"])
print("tradfi oldest 12:", [(round(a/1000),s) for a,s,c in ages if c=="TRADIFI_PERPETUAL"][:12])
# negative ages (book stamped after fetch estimate)
print("min age (neg => ahead):", min(a for a,_,_ in ages))
# markPrice 'time'
t_pi = at("/fapi/v1/premiumIndex")
pia = [(t_pi - r["time"], r["symbol"]) for r in pi]
print("premiumIndex rows", len(pi), "age ms quantiles", q([a for a,_ in pia]))
syms_pi = {r["symbol"] for r in pi}
print("in premiumIndex but not in exchangeInfo:", sorted(syms_pi-set(syms))[:20], len(syms_pi-set(syms)))
print("TRADING not in premiumIndex:", [s for s,v in syms.items() if v["status"]=="TRADING" and s not in syms_pi][:20])
print("SETTLING in premiumIndex:", sum(1 for s,v in syms.items() if v["status"]!="TRADING" and s in syms_pi))
old = sorted(pia, reverse=True)[:8]
print("oldest premium", [(a, s.encode('ascii','replace').decode()) for a,s in old])
pit = {r["symbol"]: r for r in pi}
for sym in ("XAUUSDT","TSLAUSDT","BTCUSDT","NETUSDT"):
    print(sym, pit.get(sym), rows.get(sym))
# tick size relative to price -> bps
bps = []
for sym, s in syms.items():
    if s["status"]!="TRADING": continue
    f = {x["filterType"]: x for x in s["filters"]}
    tick = float(f["PRICE_FILTER"]["tickSize"]); r = rows[sym]
    mid = (float(r["bidPrice"])+float(r["askPrice"]))/2
    if mid>0: bps.append((tick/mid*1e4, sym, s["contractType"]))
bps.sort(reverse=True)
print("tick/mid in bps: top", [(round(a,1), s.encode('ascii','replace').decode(), c[:5]) for a,s,c in bps[:8]], "median", round(statistics.median(a for a,_,_ in bps),3))
# spread bps
sp = []
for sym, r in rows.items():
    b, a = float(r["bidPrice"]), float(r["askPrice"])
    if b>0 and a>0: sp.append(((a-b)/((a+b)/2)*1e4, sym, syms.get(sym,{}).get("contractType","?")))
print("spread bps quantiles all:", [round(sorted(x for x,_,_ in sp)[int(qq*(len(sp)-1))],2) for qq in (0,0.5,0.9,0.99,1)])
print("widest", [(round(a,1), s.encode('ascii','replace').decode(), c) for a,s,c in sorted(sp, reverse=True)[:8]])
crossed = [(s,r) for s,r in rows.items() if float(r["bidPrice"])>=float(r["askPrice"]) and float(r["bidPrice"])>0]
print("crossed/locked rows:", crossed[:5])
zero = [s for s,r in rows.items() if float(r["bidPrice"])==0 or float(r["askPrice"])==0]
print("zero price rows:", [z.encode('ascii','replace').decode() for z in zero])
# onboard dates: youngest
ob = sorted(((v.get("onboardDate",0), s) for s,v in syms.items() if v["status"]=="TRADING"), reverse=True)[:6]
print("youngest onboard", [(time.strftime("%Y-%m-%d %H:%M", time.gmtime(o/1000)), s.encode('ascii','replace').decode()) for o,s in ob])
pend = [s for s,v in syms.items() if v["status"]=="PENDING_TRADING"]
print("PENDING_TRADING", [(s.encode('ascii','replace').decode(), time.strftime("%Y-%m-%d %H:%M", time.gmtime(syms[s]['onboardDate']/1000))) for s in pend], "has book row:", [s in rows for s in pend], "in premium:", [s in syms_pi for s in pend])

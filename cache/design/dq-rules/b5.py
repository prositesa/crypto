import json, collections, statistics, time
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c2.jsonl", encoding="utf-8")]
snap = [r for r in recs if r["kind"]=="snapshot"][0]
print("snapshot:", {k:v for k,v in snap.items() if k!="rest"}, "rest rtt", snap["rest"]["rtt_ms"], "weight hdr", snap["rest"]["used_weight_1m"])
msgs = [r for r in recs if r["kind"]=="msg"]
def hms(ms): return time.strftime("%H:%M:%S", time.gmtime(ms/1000)) + f".{ms%1000:03d}"
for st in ("btcusdt@depth@100ms","ethusdt@depth@100ms","xauusdt@depth@100ms","pundixusdt@depth@500ms","netusdt@depth@500ms","btcusdt_261225@depth@500ms"):
    ms = [m for m in msgs if m["st"]==st]
    breaks = [(i, x["u"], y["pu"]) for i,(x,y) in enumerate(zip(ms, ms[1:])) if y["pu"] != x["u"]]
    firstU = ms[0]["U"]; firstu = ms[0]["u"]
    Es = [m["E"] for m in ms]; Ts = [m["T"] for m in ms]
    print(f"{st:30s} n={len(ms)} pu-chain breaks={len(breaks)} U==prev_u+1 holds={sum(1 for x,y in zip(ms,ms[1:]) if y['U']==x['u']+1)}/{len(ms)-1}  E-T ms min/med/max={min(e-t for e,t in zip(Es,Ts))}/{statistics.median(e-t for e,t in zip(Es,Ts))}/{max(e-t for e,t in zip(Es,Ts))}  E nonmono={sum(1 for a,b in zip(Es,Es[1:]) if b<a)} neg_qty_events={sum(1 for m in ms if m['negq'])}  levels/event med={statistics.median(m['nb']+m['na'] for m in ms)} max={max(m['nb']+m['na'] for m in ms)}")
    if breaks: print("   breaks:", breaks[:5])
    print("   first event U,u:", firstU, firstu, "E", hms(ms[0]["E"]), " last u", ms[-1]["u"])
# alignment with snapshot for BTC
btc = [m for m in msgs if m["st"]=="btcusdt@depth@100ms"]
L = snap["lastUpdateId"]
print("BTC snapshot lastUpdateId", L, " snapshot T", hms(snap["T"]), "E", hms(snap["E"]))
first_ok = None
for i,m in enumerate(btc):
    if m["U"] <= L <= m["u"]:
        first_ok = i; break
print("first event with U<=L<=u: index", first_ok, "event", (btc[first_ok]["U"], btc[first_ok]["u"], hms(btc[first_ok]["E"])) if first_ok is not None else None)
before = [m for m in btc if m["u"] < L]
print("events with u < L (to drop):", len(before), " first event of stream U/u:", btc[0]["U"], btc[0]["u"], "(snapshot arrived", hms(snap["rest"]["t1_wall_ns"]//1_000_000), "PC time)")
# event rate vs snapshot age
# bookTicker u vs depth u relation
bk = [m for m in msgs if m["st"]=="btcusdt@bookTicker"]
print("btc bookTicker n", len(bk), " u range", bk[0]["u"], bk[-1]["u"], "depth u range", btc[0]["u"], btc[-1]["u"])
# crossed top-of-book in bookTicker
crossed = sum(1 for m in bk if float(m["b"]) >= float(m["a"]))
print("btc bookTicker crossed:", crossed)
# !bookTicker coverage
allbk = [m for m in msgs if m["st"]=="!bookTicker"]
syms = collections.Counter(m["s"] for m in allbk)
print("!bookTicker distinct symbols in window:", len(syms), "top", syms.most_common(3), "btc in !bookTicker", syms["BTCUSDT"], "vs @bookTicker", len(bk))
print("!bookTicker sample msg:", {k:v for k,v in allbk[0].items()})
print("fields e values:", collections.Counter(m.get("e") for m in allbk))
# per symbol quiet intervals within !bookTicker
last = {}
maxgap = collections.defaultdict(float)
for m in allbk:
    s = m["s"]
    if s in last: maxgap[s] = max(maxgap[s], (m["rw"]-last[s])/1e9)
    last[s] = m["rw"]
print("symbols seen only once in window:", sum(1 for s,c in syms.items() if c==1), " seen >=10 times:", sum(1 for s,c in syms.items() if c>=10))

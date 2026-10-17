import json, collections, statistics
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c2.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
allbk = [m for m in msgs if m["st"]=="!bookTicker"]
per = collections.defaultdict(list)
for m in allbk: per[m["s"]].append(m)
for s in ("BTCUSDT","PUNDIXUSDT","NETUSDT","XAUUSDT","ETHUSDT_270326","TSLAUSDT","ETHU"):
    ms = per.get(s, [])
    gaps = [(b["rw"]-a["rw"])/1e9 for a,b in zip(ms, ms[1:])]
    repeats = sum(1 for a,b in zip(ms, ms[1:]) if a["u"]==b["u"])
    own = [m for m in msgs if m["st"]==f"{s.lower()}@bookTicker"]
    print(s, "!bookTicker n", len(ms), "gap min/med/max s", (round(min(gaps),2), round(statistics.median(gaps),2), round(max(gaps),2)) if gaps else None, "repeat-u", repeats, "| own @bookTicker n", len(own))
allgaps = []
for s, ms in per.items():
    allgaps += [(b["rw"]-a["rw"])/1e9 for a,b in zip(ms, ms[1:])]
allgaps.sort()
print("!bookTicker per-symbol gaps s: min", round(allgaps[0],2), "p10", round(allgaps[len(allgaps)//10],2), "p50", round(allgaps[len(allgaps)//2],2), "p90", round(allgaps[int(len(allgaps)*0.9)],2), "max", round(allgaps[-1],2))
# symbols never seen vs exchangeInfo TRADING
ei = json.load(open(D+"fapi_exchangeInfo.json", encoding="utf-8"))
trading = {s["symbol"] for s in ei["symbols"] if s["status"]=="TRADING"}
seen = set(per)
print("TRADING never seen on !bookTicker in 78 s:", sorted(x.encode('unicode_escape').decode() for x in trading - seen))
print("seen but not TRADING:", sorted(x.encode('unicode_escape').decode() for x in seen - trading)[:20], len(seen-trading))
# E vs T for !bookTicker, and 'u' ordering
d = [m["E"]-m["T"] for m in allbk]
print("!bookTicker E-T ms min/med/max", min(d), statistics.median(d), max(d))
# lag in !bookTicker E (E = engine time of last change?) compare: (rw - E)
lag = sorted(m["rw"]/1e6 - m["E"] for m in allbk)
print("!bookTicker raw lag ms p50/p90/p99/max", [round(lag[int(q*(len(lag)-1))],1) for q in (0.5,0.9,0.99,1)])
# E staleness inside !bookTicker : age of E relative to receive when the symbol is quiet (E may be old)
old = [(m["rw"]/1e6 - m["E"], m["s"]) for m in allbk if (m["rw"]/1e6 - m["E"]) > 2000]
print("!bookTicker msgs whose E is older than 2 s at receive:", len(old), old[:5])

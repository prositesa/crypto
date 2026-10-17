import json, collections, bisect
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c7.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
by = collections.defaultdict(list)
for m in msgs: by[m["s"]].append(m)
restq = [r for r in recs if r["kind"]=="restbt"]
off = -129
for rq in restq:
    k = rq["k"]; rest = rq["rest"]
    rows = {r["symbol"]: r for r in json.load(open(D+f"restbt_c7_{k}.json", encoding="utf-8"))}
    t_arr = rest["t1_wall_ns"]; t_req = rest["t0_wall_ns"]
    print(f"REST #{k} sent {(t_req - msgs[0]['rw'])/1e9:.2f}s after first msg, answered {(t_arr - msgs[0]['rw'])/1e9:.2f}s; rtt {rest['rtt_ms']} ms")
    for s in ("BTCUSDT","ETHUSDT","PUNDIXUSDT","NETUSDT","XAUUSDT","TSLAUSDT","BTCUSDT_261225","ETHUSDT_270326","SOLUSDT","DOGEUSDT","USDBRLUSDT","ETHU"):
        r = rows.get(s)
        ms = by.get(s.upper(), [])
        if r is None: print("  ", s, "no REST row"); continue
        L = r["lastUpdateId"]; T = r["time"]
        exact = [m for m in ms if m["u"] == L]
        # last stream msg with receive time <= REST answer arrival
        before = [m for m in ms if m["rw"] <= t_req]   # received before the REST request was sent
        last_before = before[-1] if before else None
        after_req = [m for m in ms if m["rw"] > t_req]
        info = f"REST L={L} T={T} bid={r['bidPrice']} ask={r['askPrice']}"
        if exact:
            m = exact[0]
            info += f" | stream msg with u==L found: T match={m['T']==T} prices match={(m['b']==r['bidPrice'] and m['a']==r['askPrice'])} qty match={(m['B']==r['bidQty'] and m['A']==r['askQty'])}; stream recv-vs-REST-send: {(m['rw']-t_req)/1e6:.0f} ms"
        else:
            if last_before:
                info += f" | no stream msg u==L; last stream msg before REST sent: u={last_before['u']} (u<L? {last_before['u']<L}) T={last_before['T']} (Δu={L-last_before['u']}, ΔT={T-last_before['T']} ms)"
            else:
                info += " | no stream message before REST sent"
            if after_req: info += f" ; first stream msg after: u={after_req[0]['u']} T={after_req[0]['T']}"
        print("  ", s, info)

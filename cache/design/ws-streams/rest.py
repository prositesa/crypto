import urllib.request, time, json, sys, ssl
def get(path, host="fapi.binance.com"):
    url=f"https://{host}{path}"
    req=urllib.request.Request(url, headers={"User-Agent":"design-probe/1.0","Accept":"application/json"})
    t0=time.time_ns()
    with urllib.request.urlopen(req, timeout=20) as r:
        body=r.read()
        t1=time.time_ns()
        hdr={k.lower():v for k,v in r.headers.items()}
        return r.status, hdr, body, t0, t1
if __name__=="__main__":
    path="/"+sys.argv[1].lstrip("/"); out=sys.argv[2] if len(sys.argv)>2 else None
    st,h,b,t0,t1=get(path)
    print(st, len(b), "rtt_ms=%.1f"%((t1-t0)/1e6), {k:v for k,v in h.items() if k.startswith('x-mbx') or k in('content-type','content-encoding','server','date')})
    if out: open(out,'wb').write(b)
    else: print(b[:300])

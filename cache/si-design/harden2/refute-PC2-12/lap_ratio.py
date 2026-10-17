# Throwaway, no network. Same method as p10 bench_router.py for the two arrays, then the tables,
# so the router figure for a table = table_here * (router_arr / arr_here).
import json, math, time
from pathlib import Path
from collections import defaultdict
C = Path("C:/Users/NSDAA/CRYPTO/.cache")
H = C/"p10-design/marketdata-feasibility"
frames = defaultdict(list)
for name in ("f_market", "f_public"):
    for line in (H/"cap"/f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if "m" in x:
            d = json.loads(x["m"])
            if "stream" in d: frames[d["stream"]].append(x["m"])
def per_frame_us(items, repeat=3):
    best = math.inf
    for _ in range(repeat):
        t0 = time.perf_counter()
        for it in items: json.loads(it)
        best = min(best, time.perf_counter() - t0)
    return best/len(items)*1e6
router = {"!markPrice@arr@1s": 2564.5, "!ticker@arr": 1721.4}
fac = []
for s in router:
    it = frames[s][:2000]
    here = per_frame_us(it)
    avg = sum(map(len, it))/len(it)
    fac.append(router[s]/here)
    print(s, "frames", len(it), "avg bytes", int(avg), "here us", round(here,1), "router us", router[s], "factor", round(router[s]/here,2))
for n,p in (("bn_exchangeInfo", C/"p4-design/binance-risk-mechanics/fapi_exchangeInfo.json"), ("kr_instruments", C/"kr-design/harden/exchange-facts/instruments.json")):
    s = p.read_text(encoding="utf-8"); here = per_frame_us([s]*10)/1e3
    print(n, len(s), "here ms", round(here,2), "router est ms", round(here*min(fac),1), "-", round(here*max(fac),1))

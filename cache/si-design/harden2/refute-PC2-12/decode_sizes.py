# Throwaway, no network. json.loads cost of the real tables and the real all-market frames.
import json, time, sys, statistics
from pathlib import Path
C = Path("/home/user/crypto/.cache")
files = {
 "bn_exchangeInfo_1151285": C/"p4-design/binance-risk-mechanics/fapi_exchangeInfo.json",
 "bn_exchangeInfo_1147714": C/"binance-read/exchangeInfo.json",
 "kr_instruments_863347": C/"kr-design/harden/exchange-facts/instruments.json",
}
def t(s, k=20):
    ts=[]
    for _ in range(k):
        a=time.perf_counter(); json.loads(s); ts.append(time.perf_counter()-a)
    return round(min(ts)*1e3,2), round(statistics.median(ts)*1e3,2)
print(sys.version)
for n,p in files.items():
    s=p.read_text(encoding="utf-8")
    print(n, len(s), "min/median ms", t(s))
# real captured frames
mk=[];tk=[]
for line in (C/"p10-design/marketdata-feasibility/cap/f_market.jsonl").read_text().splitlines():
    x=json.loads(line)
    if "m" in x:
        m=x["m"]
        if m.startswith('{"stream":"!markPrice@arr@1s"'): mk.append(m)
        elif m.startswith('{"stream":"!ticker@arr"'): tk.append(m)
for n,lst in (("markarr",mk),("tickerarr",tk)):
    if lst:
        print(n, "frames", len(lst), "bytes median", int(statistics.median(len(x) for x in lst)), "decode min/median ms", t(lst[len(lst)//2], 200))

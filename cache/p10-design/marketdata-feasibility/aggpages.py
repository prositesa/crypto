"""aggTrades for whole spike minutes, paged by fromId; paced to 12 requests (240 weight) per minute."""
import json, time, urllib.request
from pathlib import Path
EVENTS = [("GOATUSDT", 1792066620000), ("GOATUSDT", 1792064220000), ("AGTUSDT", 1792083000000),
          ("AGTUSDT", 1792076820000), ("NXPCUSDT", 1792082700000), ("NXPCUSDT", 1792083540000),
          ("AGTUSDT", 1792079220000)]
MAX_PAGES = 4
sent = []
def get(url):
    now = time.time()
    while len([t for t in sent if now - t < 61]) >= 12:
        time.sleep(1); now = time.time()
    sent.append(now)
    req = urllib.request.Request(url, headers={"User-Agent": "p10-feasibility/1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read(); w = r.headers.get("x-mbx-used-weight-1m")
    print(url[40:140], len(body), "w1m", w, flush=True)
    return json.loads(body)
for sym, t0 in EVENTS:
    start, end = t0 - 20000, t0 + 60000
    rows = get(f"https://fapi.binance.com/fapi/v1/aggTrades?symbol={sym}&startTime={start}&endTime={end}&limit=1000")
    pages = 1
    while rows and rows[-1]["T"] < end and len(rows) % 1000 == 0 and pages < MAX_PAGES:
        more = get(f"https://fapi.binance.com/fapi/v1/aggTrades?symbol={sym}&fromId={rows[-1]['a'] + 1}&limit=1000")
        pages += 1
        if not more: break
        rows += more
    rows = [r for r in rows if r["T"] <= end]
    Path(f"rest/agg2/{sym}_{t0}.json").write_text(json.dumps(rows))
    print(sym, t0, "trades", len(rows), "covers s", (rows[-1]["T"] - rows[0]["T"]) / 1000 if rows else 0, "pages", pages)

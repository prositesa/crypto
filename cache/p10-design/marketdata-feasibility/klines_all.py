"""1000 one-minute bars (weight 5 each) for every TRADING USD-M symbol with 24 h quote volume >= 5M.
Paced to 25 requests (125 weight) per minute. Resumable: skips files already present."""
import json, time, urllib.request
from pathlib import Path
fx = json.load(open("rest/fapi_exchangeInfo.json")); ft = {r["symbol"]: r for r in json.load(open("rest/fapi_24hr.json"))}
syms = sorted((s["symbol"] for s in fx["symbols"] if s["status"] == "TRADING" and s["symbol"] in ft and float(ft[s["symbol"]]["quoteVolume"]) >= 5e6),
              key=lambda s: -float(ft[s]["quoteVolume"]))
end = int(time.time() * 1000) - 1030
start = end - 1000 * 60000
sent = []
print("symbols", len(syms), flush=True)
for i, s in enumerate(syms):
    p = Path(f"rest/k1000/{s}.json")
    if p.exists():
        continue
    now = time.time()
    while len([t for t in sent if now - t < 61]) >= 25:
        time.sleep(0.5); now = time.time()
    sent.append(now)
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={s}&interval=1m&startTime={start}&limit=1000"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "p10-feasibility/1"}), timeout=20) as r:
            body = r.read(); w = r.headers.get("x-mbx-used-weight-1m")
        p.write_bytes(body)
        if i % 25 == 0:
            print(i, s, "w1m", w, flush=True)
        if w and int(w) > 1800:
            print("IP weight high, pausing 60 s", flush=True); time.sleep(60)
    except Exception as e:
        print("ERR", s, repr(e), flush=True)
        if "418" in repr(e) or "429" in repr(e):
            break
print("done", flush=True)

import asyncio, json, time, websockets
from pathlib import Path
OUT = Path("cap2"); OUT.mkdir(exist_ok=True)
URLS = {"d_legacy_ws_force": "wss://dstream.binance.com/ws/!forceOrder@arr",
        "f_market_ws_force": "wss://fstream.binance.com/market/ws/!forceOrder@arr"}
async def run(n, u, dl):
    with (OUT / f"{n}.jsonl").open("w", encoding="utf-8") as fh:
        try:
            async with websockets.connect(u, open_timeout=20, close_timeout=5, ping_interval=None) as ws:
                fh.write(json.dumps({"rt": time.time()*1000, "event": "open"})+"\n")
                while (left := dl - time.time()) > 0:
                    try: m = await asyncio.wait_for(ws.recv(), timeout=left)
                    except asyncio.TimeoutError: break
                    fh.write(json.dumps({"rt": time.time()*1000, "m": m})+"\n")
        except Exception as e:
            fh.write(json.dumps({"event": "error", "e": repr(e)})+"\n")
async def main():
    dl = time.time() + 75
    await asyncio.gather(*(run(n, u, dl) for n, u in URLS.items()))
asyncio.run(main())
for p in sorted(OUT.glob("*.jsonl")):
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]
    msgs = [json.loads(r["m"]) for r in rows if "m" in r]
    syms = sorted({m["o"]["s"] for m in msgs if "o" in m})
    print(p.stem, "frames", len(msgs), "symbols", len(syms), syms[:30], [r for r in rows if "event" in r][:2])

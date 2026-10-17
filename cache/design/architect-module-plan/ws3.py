import sys, pathlib, asyncio, json, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ws_probe import Probe
import rest
from decimal import Decimal
result = {}
async def script(p, ws):
    # combined form: no control frames needed; the streams are in the URL
    await asyncio.sleep(1.5)           # let a few diffs arrive first (buffering phase)
    t0 = time.monotonic()
    status, headers, body = await asyncio.to_thread(rest.get, "https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=1000", None, "sync snapshot")
    snap = json.loads(body, parse_float=Decimal)
    result["snapshot_ms"] = round((time.monotonic() - t0) * 1000)
    result["lastUpdateId"] = snap["lastUpdateId"]
    await asyncio.sleep(25)
p = Probe("wss://fstream.binance.com/public/stream?streams=btcusdt@depth@100ms/btcusdt@bookTicker", "ws3_public_stream_combined", duration=40)
asyncio.run(p.run(script))
ev = []
for mono, wall, t in p.frames:
    o = json.loads(t)
    if o["data"].get("e") == "depthUpdate":
        ev.append((mono, o["stream"], o["data"]))
print("wrapper keys of first frame:", sorted(json.loads(p.frames[0][2]).keys()), "stream names seen:", sorted({json.loads(t)["stream"] for _, _, t in p.frames}))
L = result["lastUpdateId"]
print("snapshot lastUpdateId", L, "fetch ms", result["snapshot_ms"], "events buffered:", len(ev))
first_idx = next((i for i, (_, _, d) in enumerate(ev) if d["U"] <= L <= d["u"]), None)
dropped = [i for i, (_, _, d) in enumerate(ev) if d["u"] < L]
print("events with u < lastUpdateId (dropped):", len(dropped), " first applicable event index:", first_idx)
if first_idx is not None:
    d0 = ev[first_idx][2]; print("first applicable: U", d0["U"], "u", d0["u"], "pu", d0["pu"], " (U<=L<=u:", d0["U"] <= L <= d0["u"], ")")
    breaks = 0; prev = d0["u"]
    for _, _, d in ev[first_idx + 1:]:
        if d["pu"] != prev: breaks += 1
        prev = d["u"]
    print("events applied after the first:", len(ev) - first_idx - 1, " pu breaks:", breaks)
else:
    # maybe all events are older or newer than the snapshot
    print("no event straddles lastUpdateId; first event U,u:", ev[0][2]["U"], ev[0][2]["u"], " last:", ev[-1][2]["U"], ev[-1][2]["u"])
# Does u of the event == lastUpdateId at some point (snapshot id equals an event end)?
print("any event with u == L:", any(d["u"] == L for _, _, d in ev), "; any with pu == L:", any(d["pu"] == L for _, _, d in ev))

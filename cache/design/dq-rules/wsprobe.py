"""Scratch WebSocket probe: public market streams only, read only.
Control frames sent: SUBSCRIBE / UNSUBSCRIBE / LIST_SUBSCRIPTIONS only (max 5 per second). One connection per run.
usage: wsprobe.py LABEL URL DURATION_S [--streams a,b,c] [--sub a,b,c] [--then-list] [--snap SYMBOL] [--detail SYM1,SYM2]
"""
import asyncio, json, sys, time, os
import websockets
from websockets.asyncio.client import connect

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

def arg(name, default=None):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return default

LABEL, URL, DUR = sys.argv[1], sys.argv[2], float(sys.argv[3])
SUBS = [s for s in (arg("--sub", "") or "").split(",") if s]
DETAIL = set(s.upper() for s in (arg("--detail", "") or "").split(",") if s)
FULL = set(s.upper() for s in (arg("--full", "") or "").split(",") if s)
SNAP = arg("--snap")
OUT = os.path.join(HERE, f"ws_{LABEL}.jsonl")
SNAP_HOST = arg("--snaphost", "fapi.binance.com")
SNAP_PATH = arg("--snappath", "/fapi/v1/depth")

def summarize(stream, d):
    """Compact record of one data payload."""
    if isinstance(d, list):
        rec = {"arr": len(d)}
        if d:
            Es = [x.get("E") for x in d if isinstance(x, dict) and "E" in x]
            Ts = [x.get("T") for x in d if isinstance(x, dict) and "T" in x]
            rec["E0"] = d[0].get("E") if isinstance(d[0], dict) else None
            if Es: rec["Emin"], rec["Emax"] = min(Es), max(Es)
            rec["e"] = d[0].get("e") if isinstance(d[0], dict) else None
            if DETAIL:
                rec["rows"] = [x for x in d if isinstance(x, dict) and str(x.get("s", "")).upper() in DETAIL]
        return rec
    if not isinstance(d, dict):
        return {"raw": str(d)[:200]}
    e = d.get("e")
    rec = {"e": e, "E": d.get("E"), "s": d.get("s")}
    if e == "depthUpdate":
        rec.update(T=d.get("T"), U=d.get("U"), u=d.get("u"), pu=d.get("pu"), nb=len(d.get("b", [])), na=len(d.get("a", [])), b0=(d.get("b") or [None])[0], a0=(d.get("a") or [None])[0])
        rec["negq"] = any(float(x[1]) < 0 for x in d.get("b", []) + d.get("a", []))
        if str(d.get("s", "")).upper() in FULL:
            rec["b"] = d.get("b"); rec["a"] = d.get("a")
    elif e == "kline":
        k = d["k"]
        rec.update(t=k["t"], T=k["T"], i=k["i"], x=k["x"], n=k["n"], f=k["f"], L=k["L"], o=k["o"], h=k["h"], l=k["l"], c=k["c"], v=k["v"], q=k["q"])
    elif e == "aggTrade":
        rec.update(a=d["a"], p=d["p"], q=d["q"], f=d["f"], l=d["l"], T=d["T"], m=d["m"])
    elif e in ("markPriceUpdate",):
        rec.update(p=d.get("p"), i=d.get("i"), P=d.get("P"), r=d.get("r"), T=d.get("T"), ap=d.get("ap"))
    elif e == "bookTicker":
        rec.update(u=d.get("u"), T=d.get("T"), b=d.get("b"), B=d.get("B"), a=d.get("a"), A=d.get("A"))
    else:
        rec["raw"] = json.dumps(d)[:600]
    return rec

async def main():
    out = open(OUT, "w", encoding="utf-8")
    t_start_wall = time.time_ns(); t0 = time.perf_counter()
    async with connect(URL, open_timeout=15, max_size=2**26, user_agent_header="dq-design-probe/1") as ws:
        hs = (time.perf_counter() - t0) * 1000
        out.write(json.dumps({"kind": "open", "url": URL, "handshake_ms": round(hs, 1), "wall_ns": time.time_ns()}) + "\n")
        sub_id = 100
        async def send(m):
            nonlocal sub_id
            sub_id += 1
            m["id"] = sub_id
            out.write(json.dumps({"kind": "send", "wall_ns": time.time_ns(), "frame": m}) + "\n")
            await ws.send(json.dumps(m))
            await asyncio.sleep(0.25)   # <= 4 control frames per second
        if SUBS:
            step = 1 if "--each" in sys.argv else 6
            for i in range(0, len(SUBS), step):
                await send({"method": "SUBSCRIBE", "params": SUBS[i:i+step]})
        snap_task = None
        if SNAP:
            async def snap():
                await asyncio.sleep(3.0)
                import rest
                loop = asyncio.get_running_loop()
                for item in SNAP.split(","):
                    sym = item.split(":")[0]; lim = item.split(":")[1] if ":" in item else "1000"
                    st, h, b, rec = await loop.run_in_executor(None, lambda: rest.get(SNAP_HOST, SNAP_PATH, {"symbol": sym, "limit": lim}, save=f"snap_{LABEL}_{sym}.json"))
                    j = json.loads(b)
                    out.write(json.dumps({"kind": "snapshot", "sym": sym, "lastUpdateId": j.get("lastUpdateId"), "E": j.get("E"), "T": j.get("T"), "nb": len(j["bids"]), "na": len(j["asks"]), "rest": rec}) + "\n")
                    await asyncio.sleep(0.5)
            snap_task = asyncio.create_task(snap())
        if "--restbt" in sys.argv:
            async def restbt():
                import rest
                loop = asyncio.get_running_loop()
                await asyncio.sleep(8.0)
                for k in range(int(arg("--restbt"))):
                    st, h, b, rec = await loop.run_in_executor(None, lambda: rest.get(SNAP_HOST, "/fapi/v1/ticker/bookTicker", save=f"restbt_{LABEL}_{k}.json"))
                    out.write(json.dumps({"kind": "restbt", "k": k, "rest": rec}) + "\n")
                    await asyncio.sleep(12.0)
            asyncio.create_task(restbt())
        if "--ping" in sys.argv:
            async def pinger():
                for _ in range(6):
                    await asyncio.sleep(8)
                    t = time.perf_counter()
                    try:
                        w = await ws.ping()
                        await asyncio.wait_for(w, 10)
                        out.write(json.dumps({"kind": "wsping", "rtt_ms": round((time.perf_counter() - t) * 1000, 1)}) + "\n")
                    except Exception as exc:
                        out.write(json.dumps({"kind": "wsping", "err": repr(exc)}) + "\n")
            asyncio.create_task(pinger())
        if "--then-list" in sys.argv:
            async def later():
                await asyncio.sleep(DUR * 0.4)
                await send({"method": "LIST_SUBSCRIPTIONS"})
                if "--unsub" in sys.argv:
                    await send({"method": "UNSUBSCRIBE", "params": [arg("--unsub")]})
                    await asyncio.sleep(1.0)
                    await send({"method": "LIST_SUBSCRIPTIONS"})
            asyncio.create_task(later())
        n = 0
        deadline = t0 + DUR
        while True:
            left = deadline - time.perf_counter()
            if left <= 0:
                break
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=left)
            except asyncio.TimeoutError:
                break
            rw = time.time_ns(); rm = time.perf_counter_ns()
            n += 1
            try:
                j = json.loads(raw)
            except Exception:
                out.write(json.dumps({"kind": "bad", "rw": rw, "raw": str(raw)[:200]}) + "\n"); continue
            if "stream" in j and "data" in j:
                rec = {"kind": "msg", "rw": rw, "rm": rm, "st": j["stream"], "sz": len(raw)}
                rec.update(summarize(j["stream"], j["data"]))
            else:
                rec = {"kind": "ctl", "rw": rw, "rm": rm, "j": j if len(str(j)) < 3000 else str(j)[:3000]}
            out.write(json.dumps(rec) + "\n")
        if snap_task: await snap_task
        out.write(json.dumps({"kind": "close", "wall_ns": time.time_ns(), "msgs": n, "elapsed_s": round(time.perf_counter() - t0, 2)}) + "\n")
        print(LABEL, "messages", n, "handshake_ms", round(hs, 1), "elapsed", round(time.perf_counter() - t0, 1))
    out.close()

asyncio.run(main())

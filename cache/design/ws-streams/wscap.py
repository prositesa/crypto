"""Read-only public WebSocket capture for the market-streams investigation.

Config JSON: {name, url, duration (<=90), actions:[{at, send|raw|ping}], compression, max_size}
Writes <name>.jsonl.gz (every received frame with local receive time) and <name>.meta.json.
Sends ONLY SUBSCRIBE / UNSUBSCRIBE / LIST_SUBSCRIPTIONS / (SET_PROPERTY / GET_PROPERTY control
frames, invalid-input probes for error replies) and protocol pings.  Never /private, no listenKey.
"""
import asyncio
import gzip
import json
import sys
import time
import datetime

from websockets.asyncio.client import connect

import os
HERE = os.path.dirname(os.path.abspath(__file__))


async def main(cfg_path):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    name = cfg["name"]
    url = cfg["url"]
    duration = min(float(cfg.get("duration", 60)), 90.0)
    actions = sorted(cfg.get("actions", []), key=lambda a: a["at"])
    assert "/private" not in url and "listenKey" not in url
    meta = {
        "name": name,
        "url": url,
        "start_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "duration_cfg": duration,
        "sent": [],
        "pings": [],
        "error": None,
    }
    with open(HERE + "/budget.log", "a", encoding="utf-8") as bl:
        bl.write(f"{meta['start_utc']} WS-CONNECT {url[:160]}\n")
    out = gzip.open(f"{HERE}/{name}.jsonl.gz", "wt", encoding="utf-8", compresslevel=1)
    t_conn0 = time.monotonic()
    try:
        kwargs = dict(
            ping_interval=None,
            max_size=int(cfg.get("max_size", 32 * 1024 * 1024)),
            open_timeout=20,
            close_timeout=5,
            user_agent_header="design-probe/1.0",
        )
        if cfg.get("compression", "deflate") in (None, "none"):
            kwargs["compression"] = None
        ws = await connect(url, **kwargs)
    except Exception as e:  # handshake failure is itself a result
        meta["error"] = f"{type(e).__name__}: {e}"
        r = getattr(e, "response", None)
        if r is not None:
            meta["handshake_status"] = r.status_code
            meta["handshake_headers"] = dict(r.headers.raw_items()) if hasattr(r.headers, "raw_items") else dict(r.headers)
            meta["handshake_body"] = (r.body or b"")[:500].decode("utf-8", "replace")
        meta["connect_ms"] = (time.monotonic() - t_conn0) * 1000
        json.dump(meta, open(f"{HERE}/{name}.meta.json", "w", encoding="utf-8"), indent=1)
        out.close()
        print("CONNECT FAILED:", meta["error"])
        return
    meta["connect_ms"] = (time.monotonic() - t_conn0) * 1000
    meta["resp_status"] = ws.response.status_code
    meta["resp_headers"] = {k: v for k, v in ws.response.headers.raw_items()}
    meta["extensions"] = [repr(x) for x in getattr(ws.protocol, "extensions", [])]
    t0 = time.monotonic()
    meta["t0_wall_ns"] = time.time_ns()
    n_frames = 0

    async def sender():
        last = 0.0
        for a in actions:
            delay = a["at"] - (time.monotonic() - t0)
            if delay > 0:
                await asyncio.sleep(delay)
            gap = time.monotonic() - last
            if gap < 0.3:
                await asyncio.sleep(0.3 - gap)
            last = time.monotonic()
            at = last - t0
            try:
                if "ping" in a:
                    ts = time.monotonic()
                    fut = await ws.ping()
                    await asyncio.wait_for(fut, 15)
                    meta["pings"].append({"at": at, "rtt_ms": (time.monotonic() - ts) * 1000})
                    continue
                payload = a["raw"] if "raw" in a else json.dumps(a["send"], separators=(",", ":"))
                await ws.send(payload)
                meta["sent"].append({"at": at, "wall_ns": time.time_ns(), "payload": payload[:600] + ("...(%d chars)" % len(payload) if len(payload) > 600 else "")})
            except Exception as e:
                meta["sent"].append({"at": at, "error": f"{type(e).__name__}: {e}"})
                return

    stask = asyncio.create_task(sender())
    try:
        while True:
            remaining = duration - (time.monotonic() - t0)
            if remaining <= 0:
                break
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=remaining)
            except asyncio.TimeoutError:
                break
            rn = time.time_ns()
            if isinstance(msg, bytes):
                kind = "b"
                s = msg.decode("utf-8", "replace")
                n = len(msg)
            else:
                kind = "t"
                s = msg
                n = len(msg.encode("utf-8"))
            out.write(json.dumps({"r": rn, "n": n, "k": kind, "m": s}, separators=(",", ":")) + "\n")
            n_frames += 1
    except Exception as e:
        meta["error"] = f"{type(e).__name__}: {e}"
    finally:
        stask.cancel()
        meta["elapsed"] = time.monotonic() - t0
        meta["frames"] = n_frames
        meta["close_code_before_close"] = ws.close_code
        meta["close_reason_before_close"] = ws.close_reason
        try:
            await ws.close()
        except Exception:
            pass
        meta["close_code"] = ws.close_code
        meta["close_reason"] = ws.close_reason
        out.close()
        json.dump(meta, open(f"{HERE}/{name}.meta.json", "w", encoding="utf-8"), indent=1)
        print(f"done {name}: frames={n_frames} elapsed={meta['elapsed']:.1f}s connect_ms={meta['connect_ms']:.0f} close={meta['close_code']} {meta['close_reason']!r} err={meta['error']}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))

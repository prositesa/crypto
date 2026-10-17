"""Scratch public WebSocket probe (COIN-M investigator). Read-only: sends ONLY SUBSCRIBE / UNSUBSCRIBE /
LIST_SUBSCRIPTIONS (at most 5 per second). One connection, bounded duration. No key, no private path.

usage: ws1.py LABEL URL SECONDS STREAMS_COMMA_OR_@FILE [--nosub] [--list] [--unsub=a,b@t=SEC] [--keep=N] [--dump]
"""
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict

import websockets
from websockets.asyncio.client import connect

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
ALLOWED_HOSTS = ("wss://dstream.binance.com", "wss://fstream.binance.com")
ALLOWED_METHODS = {"SUBSCRIBE", "UNSUBSCRIBE", "LIST_SUBSCRIPTIONS"}


async def main():
    label, url, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
    streams_arg = sys.argv[4]
    flags = sys.argv[5:]
    if not url.startswith(ALLOWED_HOSTS) or "/private" in url or "listenKey" in url:
        print("refusing url", url)
        sys.exit(2)
    if streams_arg.startswith("@"):
        streams = [x.strip() for x in open(streams_arg[1:], encoding="utf-8").read().split() if x.strip()]
    else:
        streams = [x for x in streams_arg.split(",") if x]
    nosub = "--nosub" in flags
    do_list = "--list" in flags
    dump = "--dump" in flags
    keep = 3
    for f in flags:
        if f.startswith("--keep="):
            keep = int(f.split("=")[1])
    unsub_spec = None
    for f in flags:
        if f.startswith("--unsub="):
            names, at = f[len("--unsub="):].split("@t=")
            unsub_spec = (names.split(","), float(at))

    sent_ctl = []  # (monotonic, method)

    async def send_ctl(ws, method, params=None, rid=1):
        assert method in ALLOWED_METHODS, method
        now = time.monotonic()
        recent = [t for t, _ in sent_ctl if now - t < 1.0]
        if len(recent) >= 4:
            await asyncio.sleep(0.5)
        msg = {"method": method, "id": rid}
        if params is not None:
            msg["params"] = params
        sent_ctl.append((time.monotonic(), method))
        print(f"[{label}] SEND {method} id={rid} n_params={len(params) if params else 0}")
        await ws.send(json.dumps(msg))

    t_conn0 = time.monotonic()
    try:
        ws = await connect(url, open_timeout=20, max_size=None, close_timeout=2)
    except Exception as e:  # noqa: BLE001
        print(f"[{label}] CONNECT FAILED {type(e).__name__}: {e}")
        resp = getattr(e, "response", None)
        if resp is not None:
            print("   status", getattr(resp, "status_code", None), "body", getattr(resp, "body", b"")[:300])
        return
    t_open = time.monotonic() - t_conn0
    print(f"[{label}] CONNECTED {url} in {t_open*1000:.0f} ms; protocol headers:",
          {k: v for k, v in ws.response.headers.items() if k.lower() in ("server", "date", "via", "x-cache", "content-type")})

    counts = Counter()
    bytes_by = Counter()
    first_payload = {}
    samples = defaultdict(list)
    per_sec = defaultdict(Counter)
    lag = defaultdict(list)       # local_ms - E
    t_lag = defaultdict(list)     # E - T
    ctl_replies = []
    dumpf = open(os.path.join(OUT, f"ws_{label}_dump.jsonl"), "w", encoding="utf-8") if dump else None
    t0 = time.monotonic()

    if not nosub and streams:
        await send_ctl(ws, "SUBSCRIBE", streams, rid=1)
    sent_list = False
    sent_unsub = False
    closed_reason = None
    try:
        while True:
            now = time.monotonic()
            el = now - t0
            if el >= seconds:
                break
            if do_list and not sent_list and el > 6:
                await send_ctl(ws, "LIST_SUBSCRIPTIONS", rid=2)
                sent_list = True
            if unsub_spec and not sent_unsub and el > unsub_spec[1]:
                await send_ctl(ws, "UNSUBSCRIBE", unsub_spec[0], rid=3)
                sent_unsub = True
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=min(1.0, seconds - el))
            except asyncio.TimeoutError:
                continue
            recv_ms = time.time() * 1000
            sec = int(time.monotonic() - t0)
            try:
                m = json.loads(raw)
            except Exception:  # noqa: BLE001
                counts["<nonjson>"] += 1
                continue
            if "result" in m and "id" in m and "stream" not in m:
                ctl_replies.append((round(time.monotonic() - t0, 2), m if len(json.dumps(m)) < 3000 else {"id": m["id"], "result_len": len(m["result"] or [])}))
                print(f"[{label}] CTL REPLY at {time.monotonic()-t0:.2f}s:", json.dumps(m)[:700])
                continue
            if "code" in m and "msg" in m and "stream" not in m:
                ctl_replies.append((round(time.monotonic() - t0, 2), m))
                print(f"[{label}] ERROR FRAME:", json.dumps(m)[:500])
                continue
            if "stream" in m and "data" in m:
                name, data = m["stream"], m["data"]
            else:
                data = m
                name = "<raw>:" + (data.get("e") or "?") + ":" + str(data.get("s") or data.get("ps") or data.get("i") or "")
            counts[name] += 1
            bytes_by[name] += len(raw)
            per_sec[name][sec] += 1
            if name not in first_payload:
                first_payload[name] = raw if len(raw) < 2500 else raw[:2500] + "..."
            if len(samples[name]) < keep:
                samples[name].append(raw if len(raw) < 1500 else raw[:1500] + "...")
            if dump and dumpf:
                dumpf.write(raw + "\n")
            items = data if isinstance(data, list) else [data]
            if items and isinstance(items[0], dict):
                d0 = items[0]
                if "E" in d0 and isinstance(d0["E"], int):
                    lag[name].append(recv_ms - d0["E"])
                if "E" in d0 and "T" in d0 and isinstance(d0["T"], int) and isinstance(d0["E"], int):
                    t_lag[name].append(d0["E"] - d0["T"])
    except websockets.ConnectionClosed as e:
        closed_reason = f"closed by peer: code={getattr(e, 'code', None)} reason={getattr(e, 'reason', None)}"
        print(f"[{label}] {closed_reason}")
    finally:
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass
        if dumpf:
            dumpf.close()
    dur = time.monotonic() - t0
    print(f"\n[{label}] DURATION {dur:.1f}s, streams seen {len(counts)}, messages {sum(counts.values())}, bytes {sum(bytes_by.values())}")
    print(f"{'stream':58s} {'n':>6s} {'msg/s':>7s} {'maxPerSec':>9s} {'B/msg':>6s} {'lag_med':>8s} {'lag_p95':>8s} {'E-T_med':>7s}")
    summary = {}
    for name, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        ls = sorted(lag[name]) if lag[name] else []
        med = statistics.median(ls) if ls else None
        p95 = ls[int(len(ls) * 0.95) - 1] if len(ls) >= 20 else (ls[-1] if ls else None)
        et = statistics.median(t_lag[name]) if t_lag[name] else None
        mx = max(per_sec[name].values()) if per_sec[name] else 0
        summary[name] = {"n": n, "rate": round(n / dur, 3), "max_per_sec": mx, "bytes_per_msg": round(bytes_by[name] / n),
                         "lag_med": med, "lag_p95": p95, "E_minus_T_med": et}
        print(f"{name:58s} {n:6d} {n/dur:7.2f} {mx:9d} {bytes_by[name]/n:6.0f} {str(round(med)) if med is not None else '-':>8s} {str(round(p95)) if p95 is not None else '-':>8s} {str(et) if et is not None else '-':>7s}")
    with open(os.path.join(OUT, f"ws_{label}_summary.json"), "w", encoding="utf-8") as f:
        json.dump({"label": label, "url": url, "seconds": dur, "open_ms": round(t_open * 1000), "summary": summary,
                   "first_payload": first_payload, "samples": samples, "ctl": ctl_replies, "closed": closed_reason,
                   "subscribed": streams}, f, indent=1)
    print("first payloads:")
    for k, v in first_payload.items():
        print("  ", k, "=>", v[:600])


asyncio.run(main())

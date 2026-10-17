"""Stalled consumer: queue length, RSS, TCP window absorption, ping/pong handling, keepalive failure."""
import asyncio, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

HERE = os.path.dirname(os.path.abspath(__file__))
# argv: loop max_queue(16|1024|none) total size stall_s ping_interval(None|x) ping_timeout
loopname, mq, TOTAL, SIZE, STALL = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
PI = None if sys.argv[6] == "none" else float(sys.argv[6]); PT = None if sys.argv[7] == "none" else float(sys.argv[7])
max_queue = None if mq == "none" else int(mq)
TLS = os.environ.get('TLS') == '1'
TLSKW = {'ssl': common.client_ctx(), 'server_hostname': 'localhost'} if TLS else {}

async def main():
    import threading
    proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "srv_blast.py"), str(TOTAL), str(SIZE), "2.0"],
                            stdout=subprocess.PIPE, env={**os.environ, "PYTHONUTF8": "1", "TLS": "1" if TLS else "0"})
    events = []
    T0 = time.monotonic()
    def pump():
        for line in proc.stdout:
            events.append((round(time.monotonic() - T0, 2), json.loads(line)))
    th = threading.Thread(target=pump, daemon=True); th.start()
    while not any(e[1].get("ev") == "port" for e in events):
        await asyncio.sleep(0.05)
    port = next(e[1]["port"] for e in events if e[1].get("ev") == "port")
    rss0 = common.mem()
    result = {"loop": type(asyncio.get_running_loop()).__name__, "max_queue": mq, "total": TOTAL, "size": SIZE, "stall_s": STALL, "ping_interval": PI, "ping_timeout": PT, "rss_before_connect": rss0}
    pauses = {"pause": 0, "resume": 0}
    wall_resume = time.time()
    samples = []
    closed_early = None
    try:
        async with connect(f"{'wss' if TLS else 'ws'}://127.0.0.1:{port}/", **TLSKW, compression=None, max_queue=max_queue, max_size=None, ping_interval=PI, ping_timeout=PT, proxy=None) as ws:
            asm = ws.recv_messages
            if asm is not None:
                op, orr = asm.pause, asm.resume
                def p(): pauses["pause"] += 1; op()
                def r(): pauses["resume"] += 1; orr()
                asm.pause, asm.resume = p, r
            t_start = time.monotonic()
            while time.monotonic() - t_start < STALL:
                await asyncio.sleep(0.5)
                samples.append({"t": round(time.monotonic() - t_start, 1), "queued_frames": len(asm.frames), "paused": asm.paused,
                                "rss_mib": common.mem()[0], "state": ws.state.name})
                if ws.state.name == "CLOSED":
                    break
            result["during_stall_first_last"] = [samples[0], samples[-1]]
            result["max_queued_frames"] = max(s["queued_frames"] for s in samples)
            wall_resume = time.time()
            result["pause_resume_calls_during_stall"] = dict(pauses)
            result["rss_peak_during_stall_mib"] = max(s["rss_mib"] for s in samples)
            # now drain
            t_drain = time.monotonic(); got = 0
            try:
                while True:
                    await ws.recv(decode=False); got += 1
            except ConnectionClosed as e:
                result["drain_end"] = {"exc": type(e).__name__, "rcvd": str(e.rcvd), "sent": str(e.sent), "close_code": ws.close_code, "close_reason": ws.close_reason}
            result["drained_messages"] = got
            result["drain_s"] = round(time.monotonic() - t_drain, 2)
    except Exception as e:
        result["connect_or_exit_exc"] = f"{type(e).__name__}: {e}"
    result["rss_after"] = common.mem()
    result["pause_resume_total"] = dict(pauses)
    await asyncio.sleep(0.3)
    try: proc.kill()
    except Exception: pass
    th.join(2)
    result["server_events"] = [e for e in events if e[1].get("ev") in ("pong", "ping_failed", "send_failed", "all_sent", "closed")]
    prog = [e for e in events if e[1].get("ev") == "progress"]
    before = [e[1] for e in prog if e[1]["wall"] <= wall_resume]
    result["server_sent_before_client_resumed"] = before[-1] if before else None
    print(json.dumps(result))
common.run(main, loopname)

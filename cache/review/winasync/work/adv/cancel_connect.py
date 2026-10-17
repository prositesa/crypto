import asyncio
import sys
import tempfile
from pathlib import Path

from adv.common import *  # noqa: F403

TLS = make_tls(Path(tempfile.mkdtemp(prefix="advtls-")))


async def scenario(kind: str, k: int, extra_sleep: float = 0.0):
    info = {}
    if kind == "wss":
        server = ScriptedWsServer(tls=TLS)
        opts = {"trust_anchor_file": TLS.ca_file}
    elif kind == "hold":
        server = ScriptedWsServer(hold_upgrade=True, accept_after_hold=True)
        opts = {}
    elif kind == "deflate":
        server = ScriptedWsServer(compression=True)
        opts = {}
    else:
        server = ScriptedWsServer()
        opts = {}
    await server.start()
    origin = server.origin
    if kind == "localhost":
        origin = f"ws://localhost:{server.port}"
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(origin, **opts), clock)
    try:
        task = asyncio.create_task(transport.connect(StreamTarget(origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES))
        for _ in range(k):
            await asyncio.sleep(0)
        if extra_sleep:
            await asyncio.sleep(extra_sleep)
        task.cancel()
        try:
            session = await task
            info["outcome"] = "completed"
            await session.close()
        except asyncio.CancelledError:
            info["outcome"] = "cancelled"
            info["live"] = transport.live_session_count
            info["opening"] = transport._opening
            info["sessions"] = len(transport._sessions)
        except StreamFault as exc:
            info["outcome"] = f"fault:{exc.reason}"
        # server must see every connection end
        unfinished = 0
        for peer in server.peers:
            try:
                await asyncio.wait_for(peer.finished.wait(), 3)
            except TimeoutError:
                unfinished += 1
        info["peers"] = len(server.peers)
        info["unfinished"] = unfinished
    finally:
        await transport.aclose()
        try:
            await server.stop()
        except TimeoutError:
            info["server_stop_timeout"] = True
    return info


def main() -> None:
    kinds = sys.argv[1:] or ["plain", "wss", "localhost", "deflate"]
    for kind in kinds:
        ks = list(range(0, 120)) if kind != "hold" else list(range(0, 30))
        stats = {"cancelled": 0, "completed": 0, "bad": 0}
        bad = []
        completed_in_row = 0
        for k in ks:
            extra = 0.0
            out = run_isolated(lambda: scenario(kind, k, extra), name=f"{kind}/{k}")
            res = out.get("result", {})
            outcome = res.get("outcome", "?")
            problems = []
            if dirty(out):
                problems.append({x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs", "open_transports") if out.get(x)})
            if out.get("handles_delta", 0) > 0 or out.get("socks_delta", 0) > 0:
                problems.append({"handles_delta": out["handles_delta"], "socks_delta": out["socks_delta"]})
            if outcome == "cancelled" and (res.get("live") or res.get("opening") or res.get("sessions")):
                problems.append({"state_after_cancel": res})
            if res.get("unfinished") or res.get("server_stop_timeout"):
                problems.append({"server_side": res})
            if outcome in stats:
                stats[outcome] += 1
            if problems:
                stats["bad"] += 1
                bad.append((k, outcome, problems))
            completed_in_row = completed_in_row + 1 if outcome == "completed" else 0
            if completed_in_row >= 8:
                break
        print(kind, "k-tested", k + 1, stats)
        for b in bad[:8]:
            print("   BAD", str(b)[:200])


if __name__ == "__main__":
    run_isolated(lambda: scenario("plain", 5), name="warmup")
    main()

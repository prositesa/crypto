"""H3-A6: cancellation at every await.

(a) WebSocketStreamSession.close() cancelled after k loop turns (real transport, loopback; the
    server never answers Close so close() has to wait): is the socket aborted, does a second close()
    return, does the server see the end?
(b) MarketHub.start() cancelled after k loop turns (hub over fakes, virtual time): after a stop()
    nothing may be left (tasks, sessions).
(c) MarketHub.stop() cancelled after k loop turns, then stop() again: nothing may be left.
(d) WebSocketStreamTransport.aclose() cancelled after k turns with 3 sessions and 1 connect under way.
"""

import asyncio
import gc
import pathlib
import sys

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.loopback_kit import loopback, transport_closing  # noqa: E402
from tests.contract.stream.scripted_server import RawMode, RawWsServer, ScriptedWsServer  # noqa: E402
from tests.unit.marketdata.hubrig import make_hub  # noqa: E402
from tests.unit.marketdata.test_hub_day import small_universe  # noqa: E402
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport  # noqa: E402
from tests.contract.stream.loopback_kit import settings_for  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.stream_seam import (  # noqa: E402
    StreamClosedError,
    StreamDeadlines,
    StreamRoute,
    StreamTarget,
)


async def close_sweep(k: int) -> str:
    raw = RawWsServer(RawMode.NEVER_ANSWER_CLOSE)
    raw.start()
    transport = WebSocketStreamTransport(settings_for(raw.origin), ManualClock(1, start_monotonic_ns=1))
    session = await transport.connect(
        StreamTarget(raw.origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=5000, close_ms=1500)
    )
    closer = asyncio.create_task(session.close())
    for _ in range(k):
        await asyncio.sleep(0)
    closer.cancel()
    try:
        info = await closer
        first = f"returned {info}"
    except asyncio.CancelledError:
        first = "cancelled"
    aborted = transport_closing(session)
    try:
        async with asyncio.timeout(5):
            again = await session.close()
        second = f"{again.code}/{again.initiator.value}"
    except TimeoutError:
        second = "TIMEOUT"
    try:
        await session.receive()
        third = "frame?"
    except StreamClosedError:
        third = "StreamClosedError"
    except Exception as exc:  # noqa: BLE001
        third = type(exc).__name__
    live = transport.live_session_count
    await transport.aclose()
    await asyncio.to_thread(raw.join)
    return (f"k={k:2d} first={first[:40]:40s} aborted_after_cancel={aborted} second_close={second} "
            f"receive={third} live={live} server_saw_end={raw.observed.saw_end}")


async def hub_start_sweep(k: int) -> str:
    rig = make_hub()
    small_universe(rig)
    hub = rig.hub
    starter = asyncio.create_task(hub.start())
    for _ in range(k):
        await asyncio.sleep(0)
    starter.cancel()
    try:
        await starter
        first = "started"
    except asyncio.CancelledError:
        first = "cancelled"
    # let virtual time pass so connects can happen if anything is still running
    await rig.hold(5)
    mid_tasks, mid_sessions = hub.live_tasks, len(rig.transport.live_sessions)
    await hub.stop()
    return (f"k={k:2d} start->{first:9s} running={hub.running} after-5s tasks={mid_tasks} "
            f"sessions={mid_sessions} | after stop tasks={hub.live_tasks} "
            f"sessions={len(rig.transport.live_sessions)} leaked={hub.leaked_tasks}")


async def hub_stop_sweep(k: int) -> str:
    rig = make_hub()
    small_universe(rig)
    hub = rig.hub
    await hub.start()
    await rig.hold(20)
    stopper = asyncio.create_task(hub.stop())
    for _ in range(k):
        await asyncio.sleep(0)
    stopper.cancel()
    try:
        await stopper
        first = "stopped"
    except asyncio.CancelledError:
        first = "cancelled"
    await rig.hold(5)
    mid = (hub.live_tasks, len(rig.transport.live_sessions))
    await hub.stop()
    return (f"k={k:2d} stop->{first:9s} after-5s tasks/sessions={mid} | after 2nd stop "
            f"tasks={hub.live_tasks} sessions={len(rig.transport.live_sessions)} leaked={hub.leaked_tasks}")


async def aclose_sweep(k: int) -> str:
    server = ScriptedWsServer(hold_upgrade=True, accept_after_hold=True)
    async with loopback(server) as kit:
        server._hold = False
        sessions = [await kit.connect() for _ in range(3)]
        server.hold_upgrades()
        pending = asyncio.create_task(kit.connect())
        await server.wait_requests(4)
        closer = asyncio.create_task(kit.transport.aclose())
        for _ in range(k):
            await asyncio.sleep(0)
        closer.cancel()
        try:
            await closer
            first = "returned"
        except asyncio.CancelledError:
            first = "cancelled"
        aborted = [transport_closing(s) for s in sessions]
        server.release()
        try:
            async with asyncio.timeout(5):
                await pending
            pend = "SESSION"
        except StreamClosedError:
            pend = "StreamClosedError"
        except Exception as exc:  # noqa: BLE001
            pend = type(exc).__name__
        try:
            await kit.connect()
            later = "CONNECTED"
        except StreamClosedError:
            later = "StreamClosedError"
        await asyncio.sleep(0.3)
        return (f"k={k:2d} aclose->{first:9s} sessions_aborted={aborted} pending_connect={pend} "
                f"later_connect={later} server_open={server.open_connections}")


def main() -> None:
    if "d" in sys.argv[1:]:
        for k in range(0, 8):
            print("  ", asyncio.run(aclose_sweep(k)))
            gc.collect()
        return
    print("(a) close() cancelled after k turns, peer never answers Close")
    for k in range(0, 12):
        print("  ", asyncio.run(close_sweep(k)))
        gc.collect()
    print("(b) hub.start() cancelled after k turns")
    for k in list(range(0, 16)) + [20, 30, 50]:
        print("  ", asyncio.run(hub_start_sweep(k)))
        gc.collect()
    print("(c) hub.stop() cancelled after k turns, then stop() again")
    for k in list(range(0, 16)) + [20, 30, 50]:
        print("  ", asyncio.run(hub_stop_sweep(k)))
        gc.collect()
    print("(d) transport.aclose() cancelled after k turns")
    for k in range(0, 8):
        print("  ", asyncio.run(aclose_sweep(k)))
        gc.collect()


main()


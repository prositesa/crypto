"""S2: hub.stop() racing the end of a WebSocket handshake (amendment A3: stop closes every socket).

The stream servers run in the hub's own loop; when the server accepts the upgrade of the watched
link, it schedules ``hub.stop()`` N loop turns later. After stop (and after the runtime exit, which
closes the stream transport) the servers count the connections that are still open.
"""

import asyncio
import gc
import pathlib
import sys

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from s1_soak import Feed, serve_peer  # noqa: E402
from tests.contract.stream.scripted_server import ScriptedWsServer  # noqa: E402
from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from tests.unit.ctl.test_market_loopback_hub import serve_rest  # noqa: E402
from trader.admin.ctl.market_real_wiring import (  # noqa: E402
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader_domain.clock import SystemClock  # noqa: E402
from trader_domain.market_models import StreamHost  # noqa: E402


async def one(rig, turns: int, which_upgrade: int) -> str:  # type: ignore[no-untyped-def]
    loop = asyncio.get_running_loop()
    servers = {host: ScriptedWsServer(compression=True) for host in (StreamHost.FSTREAM, StreamHost.DSTREAM)}
    clock = SystemClock()
    feed = Feed()
    helpers: list[asyncio.Task[None]] = []
    state = {"upgrades": 0, "stop": None}
    hub_box: list[object] = []

    def hook(server: ScriptedWsServer) -> None:
        original = server._process_request

        async def hooked(connection, request):  # type: ignore[no-untyped-def]
            result = await original(connection, request)
            state["upgrades"] += 1
            if state["upgrades"] == which_upgrade and state["stop"] is None:

                def hop(n: int) -> None:
                    if n == 0:
                        state["stop"] = asyncio.ensure_future(hub_box[0].stop())  # type: ignore[attr-defined]
                    else:
                        loop.call_soon(hop, n - 1)

                loop.call_soon(hop, turns)
            if result is None:
                async def start_feed() -> None:
                    await asyncio.sleep(0.05)
                    helpers.append(asyncio.ensure_future(serve_peer(server.latest, clock, feed)))
                helpers.append(asyncio.ensure_future(start_feed()))
            return result

        server._process_request = hooked  # type: ignore[method-assign]

    for server in servers.values():
        hook(server)
        await server.start()
    read = production_read_settings().model_copy(
        update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
    )
    wiring = BinanceMarketWiring(
        production_market_config(), read,
        stream_origins={host: s.origin for host, s in servers.items()},
        allow_plaintext_loopback=True,
    )
    async with wiring.runtime(clock) as runtime:
        hub = runtime.hub
        hub_box.append(hub)
        transport = hub._supervisor._parts.transport
        await hub.start()
        for _ in range(200):
            if state["stop"] is not None:
                break
            await asyncio.sleep(0.05)
        if state["stop"] is not None:
            await state["stop"]
        await asyncio.sleep(1.0)
        open_after_stop = sum(s.open_connections for s in servers.values())
        sessions = transport.live_session_count
        tasks = hub.live_tasks
    await asyncio.sleep(0.5)
    open_after_exit = sum(s.open_connections for s in servers.values())
    for task in helpers:
        task.cancel()
    await asyncio.gather(*helpers, return_exceptions=True)
    for server in servers.values():
        await server.stop()
    gc.collect()
    tag = "LEAK" if open_after_stop or open_after_exit else ""
    return (
        f"upgrade#{which_upgrade} turns={turns:2d} upgrades_seen={state['upgrades']} "
        f"server_open_after_stop={open_after_stop} live_sessions={sessions} hub_tasks={tasks} "
        f"server_open_after_runtime_exit={open_after_exit} {tag}"
    )


def main() -> int:
    which = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    with loopback_rig() as rig:
        serve_rest(rig)
        for turns in range(0, 10):
            print(asyncio.run(one(rig, turns, which)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

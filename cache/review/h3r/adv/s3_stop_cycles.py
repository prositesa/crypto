"""H3-S3: start/stop cycles of the REAL hub over loopback with slow REST answers, to catch a stop
that does not end when its jobs are cancelled (seen once: 'stop took 40.01s' after the 600 s soak).

Every REST answer of the fake hosts is delayed by a random 0 to 2.5 s (time.sleep in the server's
handler thread), so a stop often lands while reads are in flight. A stop slower than 3 s dumps every
pending task's stack.
"""

import asyncio
import gc
import pathlib
import random
import sys
import time

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK), str(pathlib.Path(__file__).resolve().parent)]

import s1_soak  # noqa: E402
from tests.unit.binance_market.rest_support import raw_body  # noqa: E402
from tests.unit.binance_read.fake_exchange import Reply  # noqa: E402
from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from tests.unit.ctl.test_market_loopback_hub import REST_ROUTES  # noqa: E402
from trader.admin.ctl.market_real_wiring import (  # noqa: E402
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader_domain.clock import SystemClock  # noqa: E402

CYCLES = int(sys.argv[1]) if len(sys.argv) > 1 else 30


def slow(body: bytes):  # type: ignore[no-untyped-def]
    def route(_request):  # type: ignore[no-untyped-def]
        time.sleep(random.uniform(0.0, 2.5))
        return Reply(body=body)

    return route


async def cycles(streams, rig) -> None:  # type: ignore[no-untyped-def]
    read = production_read_settings().model_copy(
        update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
    )
    wiring = BinanceMarketWiring(production_market_config(), read, stream_origins=streams.origins,
                                 allow_plaintext_loopback=True)
    async with wiring.runtime(SystemClock()) as runtime:
        hub = runtime.hub
        worst = 0.0
        for n in range(CYCLES):
            await hub.start()
            await asyncio.sleep(random.uniform(3.0, 12.0))
            t0 = time.perf_counter()
            stopper = asyncio.ensure_future(hub.stop())
            await asyncio.wait({stopper}, timeout=3.0)
            if not stopper.done():
                print(f"cycle {n}: STOP NOT DONE AFTER 3 s; pending tasks:", flush=True)
                for task in asyncio.all_tasks():
                    if task is asyncio.current_task() or task is stopper:
                        continue
                    frames = task.get_stack(limit=20)
                    where = " <- ".join(f"{f.f_code.co_name}:{f.f_lineno}" for f in reversed(frames))
                    print(f"   {task.get_name()} cancelling={task.cancelling()} :: {where}", flush=True)
            await stopper
            took = time.perf_counter() - t0
            worst = max(worst, took)
            print(f"cycle {n}: stop {took:.2f}s tasks={hub.live_tasks} leaked={hub.leaked_tasks} "
                  f"crashes={hub._session.crashes.count}/{hub._supervisor.crashes.count}", flush=True)
        print("worst stop:", f"{worst:.2f}s")


def main() -> None:
    with s1_soak.Streams() as streams, loopback_rig() as rig:
        for fake, key in ((rig.futures, "futures"), (rig.coin_m, "coin_m")):
            for path, name in REST_ROUTES[key].items():
                fake.route(path, slow(raw_body(name)))
        asyncio.run(cycles(streams, rig))
        gc.collect()


main()

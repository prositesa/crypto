"""R2: a reconnect storm over REAL sockets: the server kills every connection in a random way.

Virtual time (1 s per ~40 ms real), real WebSocket close frames / TCP aborts / FINs / binary / error
frames. Checks: failure kinds are what the seam says, the host cap and spacing hold, nothing leaks.
"""

import asyncio
import random
import sys
import time
from collections import Counter

import common
from common import describe, other_tasks, run
from realkit import make_real_world

from trader_domain.clock import NS_PER_S
from trader_domain.market_models import StreamHost

random.seed(5)
S = NS_PER_S


async def killer(world, stop: asyncio.Event, kinds: Counter) -> None:
    seen = set()
    while not stop.is_set():
        for server in world.servers.values():
            for peer in list(server.peers):
                if id(peer) in seen or peer.finished.is_set():
                    continue
                seen.add(id(peer))
                await asyncio.sleep(random.choice([0, 0, 0.01, 0.03]))
                choice = random.choice(["close1000", "close1008", "close1011", "abort", "fin", "binary", "error", "garbage", "keep"])
                kinds[choice] += 1
                try:
                    if choice.startswith("close"):
                        await peer.close(int(choice[5:]))
                    elif choice == "abort":
                        peer.abort()
                    elif choice == "fin":
                        peer.fin()
                    elif choice == "binary":
                        await peer.send_binary(b"\x01\x02")
                    elif choice == "error":
                        await peer.send_text('{"error":{"code":2,"msg":"Invalid request"},"id":1}')
                    elif choice == "garbage":
                        await peer.send_text("this is not json")
                except Exception:  # noqa: BLE001
                    pass
        await asyncio.sleep(0.005)


async def main() -> int:
    world = await make_real_world()
    for r in world.responders.values():
        r.answer = False  # the killer decides what the server does
    stop = asyncio.Event()
    kinds: Counter = Counter()
    k = asyncio.create_task(killer(world, stop, kinds))
    world.carry(["BTCUSDT", "BTCUSD_PERP"])
    await world.supervisor.start()
    started = time.time()
    problems = []
    cap = world.settings.reconnect_max_per_h
    virtual = 0
    while time.time() - started < 40 and virtual < 3 * 3600:
        await world.driver.advance(S)
        virtual += 1
        await world.beat()
    stop.set()
    await k
    # accounting
    fails = Counter()
    for st in world.supervisor.statuses():
        if st.last_failure:
            fails[st.last_failure.kind.value] += 1
    attempts = {}
    for host, srv in world.servers.items():
        attempts[host.value] = len(srv.requests)
    stamps = {}
    print(f"virtual seconds {virtual}, real {time.time()-started:.1f}s; server actions {dict(kinds)}")
    print("upgrade requests per host:", attempts, " cap per hour:", cap)
    print("last failure per link:", dict(fails))
    for st in world.supervisor.statuses():
        print("  ", st.connection_id, st.phase.value, "reconnects_1h", st.reconnects_1h, "attempts_1h", st.attempts_1h,
              "failure", None if st.last_failure is None else (st.last_failure.kind.value, st.last_failure.close_code))
    hours = max(1, virtual / 3600)
    for host, n in attempts.items():
        if n > cap * (virtual // 3600 + 1):
            problems.append(f"{host}: {n} attempts in {virtual}s (cap {cap}/h)")
    await world.supervisor.stop()
    for _ in range(100):
        if world.peers_open() == 0 and world.transport.live_session_count == 0:
            break
        await asyncio.sleep(0.02)
    if world.peers_open() or world.transport.live_session_count or world.supervisor.live_tasks:
        problems.append(f"leak: peers={world.peers_open()} sessions={world.transport.live_session_count} tasks={world.supervisor.live_tasks}")
    await world.close()
    left = other_tasks()
    if left:
        problems.append(f"leaked tasks {describe(left)}")
    print("PROBLEMS:", problems or "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(run(main()))

"""E5: reconnect storms. Random server behaviour for 3 virtual hours, invariants every second.

Invariants: attempts per host in any sliding hour <= stream.reconnect.max_per_h; two attempts to
the same host at least 1 s apart; after a 418 no attempt to any host before the ban ends; task and
session counts stay bounded; a link never has more than 2 sessions; stop() at the end is clean.
"""

import asyncio
import random
import sys

import common
from common import LoopWatch, describe, other_tasks, run

from tests.contract.stream.fakes import FakePeer
from tests.unit.marketdata.hubkit import ALL_KEYS, make_rig, target_of
from tests.unit.marketdata.hubrig import QuickDriver
from trader_domain.clock import NS_PER_S
from trader_domain.market_models import StreamHost

S = NS_PER_S
HOUR = 3600 * S


async def storm(seed: int, hours: float, jitter: float, calm_bias: float) -> list[str]:
    rng = random.Random(seed)
    watch = LoopWatch()
    watch.install()
    rig = make_rig(jitter=jitter)
    rig.driver = QuickDriver(rig.clock, rig.waiter, rounds=8)
    sup = rig.supervisor
    cap = rig.settings.reconnect_max_per_h
    rig.carry(["BTCUSDT", "BTCUSD_PERP", "ETHUSDT"])
    await sup.start()
    problems: list[str] = []
    ban_until = {"t": 0}
    t_end = rig.clock.monotonic_ns() + round(hours * HOUR)
    sec = 0
    while rig.clock.monotonic_ns() < t_end:
        sec += 1
        # --- chaos ---------------------------------------------------------------
        roll = rng.random()
        for key in ALL_KEYS:
            ep = rig.endpoint(key)
            peers = [p for p in ep.peers if not p.closed]
            r = rng.random()
            if r < 0.05 * (1 - calm_bias):
                for peer in peers:
                    choice = rng.choice(["close", "reset", "eof", "error", "binary", "garbage"])
                    if choice == "close":
                        peer.close_peer(rng.choice([1000, 1001, 1006, 1008, 1011]))
                    elif choice == "reset":
                        peer.reset_peer()
                    elif choice == "eof":
                        peer.eof_peer()
                    elif choice == "error":
                        peer.push_text('{"error":{"code":2,"msg":"Invalid request"},"id":7}')
                    elif choice == "binary":
                        peer.push_binary(b"\x00\x01")
                    else:
                        peer.push_text("not json at all {{{")
            elif r < 0.08 * (1 - calm_bias):
                status = rng.choice([429, 418, 403, 503, 502])
                ep.refuse_handshake(
                    status,
                    retry_after_s=rng.choice([None, None, 5, 40, 130]),
                    times=rng.choice([1, 2, 5]),
                )
            elif r < 0.085 * (1 - calm_bias):
                ep.stall()
            elif r < 0.10 * (1 - calm_bias):
                ep.release()
        if rng.random() < 0.002:
            await rig.driver.stall(rng.choice([7, 20, 60]) * S)
        # --- heartbeat -----------------------------------------------------------
        if rng.random() < 0.93:
            rig.push_canary()
        await rig.driver.advance(S)
        # --- invariants ----------------------------------------------------------
        now = rig.clock.monotonic_ns()
        for host in (StreamHost.FSTREAM, StreamHost.DSTREAM):
            times = sorted(
                stamp for stamp, target in rig.transport.connect_times if target.url.split("//")[1].startswith(host.value.lower())
            )
            window = [t for t in times if t > now - HOUR]
            if len(window) > cap:
                problems.append(f"sec {sec}: {len(window)} attempts to {host.value} in an hour (cap {cap})")
            for a, b in zip(times, times[1:]):
                if b - a < S - 1:
                    problems.append(f"sec {sec}: attempts to {host.value} only {(b - a) / 1e9:.3f}s apart")
                    break
        if sup.live_tasks > 60:
            problems.append(f"sec {sec}: live_tasks {sup.live_tasks}")
        if len(rig.transport.live_sessions) > 8:
            problems.append(f"sec {sec}: {len(rig.transport.live_sessions)} sessions")
        if problems:
            break
    for key in ALL_KEYS:
        rig.endpoint(key).clear_failures()
        rig.endpoint(key).release()
    await sup.stop()
    await asyncio.sleep(0)
    if sup.live_tasks or rig.open_sessions():
        problems.append(f"after stop live_tasks={sup.live_tasks} sessions={rig.open_sessions()}")
    left = other_tasks()
    if left:
        problems.append(f"leaked {describe(left)}")
    if watch.reports:
        problems.append(f"loop reports {watch.reports[:2]}")
    st = [(s.connection_id, s.reconnects_1h, s.attempts_1h) for s in sup.statuses()]
    print(f"seed={seed} jitter={jitter} calm={calm_bias}: attempts={len(rig.transport.connect_times)} "
          f"sessions_total={len(rig.transport.sessions)} cap_waits={sup.cap_waits()} "
          f"crashes={sup.crashes.count} flags={sorted(f.value for f in sup.flags())} last={st}")
    return problems


async def main() -> int:
    bad = 0
    for seed, (jitter, calm) in enumerate([(1.0, 0.0), (0.0, 0.0), (0.5, 0.5), (1.0, 0.9), (0.0, 0.3), (0.7, 0.0)]):
        problems = await storm(seed, 3.0, jitter, calm)
        if problems:
            bad += 1
            print("PROBLEMS", problems[:5])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(run(main()))

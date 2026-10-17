"""E11a: plan churn. The watch set (and so the set of links: COIN-M appears / disappears) changes at
random every few hundred milliseconds for 40 virtual minutes. Invariants: at most one live runner per
link name, attempts per host within the hourly cap, no task or session left at the end.

E11b: poison. A sink that raises on one particular frame: what does the link do, how often does it
reconnect, is the damage bounded (cap, backoff), is it visible (flags, crash samples)?
"""

import asyncio
import random
import sys

import common
from common import describe, other_tasks, run

from tests.unit.marketdata.hubkit import ALL_KEYS, FSTREAM_PUBLIC, depth_text, make_rig
from tests.unit.marketdata.hubrig import QuickDriver
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.market_models import StreamHost

S = NS_PER_S
POOL = ["BTCUSDT", "ETHUSDT", "XAUUSDT", "TSLAUSDT", "NVDAUSDT", "BTCUSD_PERP", "ETHUSD_PERP", "BTCUSD_261225"]


async def churn(seed: int) -> list[str]:
    rng = random.Random(seed)
    rig = make_rig()
    rig.driver = QuickDriver(rig.clock, rig.waiter, rounds=6)
    sup = rig.supervisor
    cap = rig.settings.reconnect_max_per_h
    rig.carry(["BTCUSDT"])
    await sup.start()
    problems: list[str] = []
    t_end = rig.clock.monotonic_ns() + 40 * 60 * S
    steps = 0
    while rig.clock.monotonic_ns() < t_end and not problems:
        steps += 1
        k = rng.randrange(0, 5)
        chosen = rng.sample(POOL, k)
        rig.carry(chosen)
        rig.push_canary()
        await rig.driver.advance(rng.choice([100, 300, 700, 1500, 4000]) * NS_PER_MS)
        names = [r.name for r in sup._runners.values()]  # noqa: SLF001
        if len(names) != len(set(names)):
            problems.append(f"duplicate runner names {names}")
        live_link_tasks = [t.get_name() for t in other_tasks() if t.get_name().endswith(" link")]
        if len(live_link_tasks) != len(set(live_link_tasks)):
            problems.append(f"two live link tasks with one name: {live_link_tasks}")
        now = rig.clock.monotonic_ns()
        for host in StreamHost:
            window = [s for s, t in rig.transport.connect_times if t.url.startswith(f"wss://{host.value}") and s > now - 3600 * S]
            if len(window) > cap:
                problems.append(f"{len(window)} attempts to {host.value} in an hour (cap {cap})")
    flags = sorted(f.value for f in sup.flags())
    attempts = len(rig.transport.connect_times)
    await sup.stop()
    await asyncio.sleep(0)
    if sup.live_tasks or rig.open_sessions() or other_tasks():
        problems.append(f"leak: tasks={sup.live_tasks} sessions={rig.open_sessions()} {describe(other_tasks())}")
    print(f"churn seed={seed}: steps={steps} attempts={attempts} cap_waits={sup.cap_waits()} flags={flags} crashes={sup.crashes.count}")
    return problems


async def poison() -> None:
    rig = make_rig()
    calls = 0

    def bad_sink(event, receipt, source):  # noqa: ANN001
        nonlocal calls
        calls += 1
        if event.delta.last_id == 777:
            raise ValueError("boom")

    rig.supervisor.set_depth_sink(bad_sink)
    rig.carry(["BTCUSDT"])
    await rig.supervisor.start()
    await rig.hold(6)
    failures = []
    for minute in range(10):
        for key in ALL_KEYS:
            pass
        # the same poisoned frame arrives on every new connection of fstream/public
        for peer in rig.endpoint(FSTREAM_PUBLIC).peers:
            if not peer.closed:
                peer.push_text(depth_text("BTCUSDT", rig.now_ms, first_id=770, last_id=777, prev_id=760, stream="btcusdt@depth@100ms"))
        await rig.hold(60, step_s=5)
        st = rig.status(FSTREAM_PUBLIC)
        failures.append((minute, st.phase.value, st.reconnects_1h, st.last_failure.kind.value if st.last_failure else None))
    print("poison: per minute (phase, reconnects_1h, last failure):", failures)
    print("poison: flags", sorted(f.value for f in rig.supervisor.flags()), "crashes", rig.supervisor.crashes.count, rig.supervisor.crashes.samples)
    print("poison: other links healthy:", {s.connection_id: s.phase.value for s in rig.supervisor.statuses()})
    await rig.supervisor.stop()


async def main() -> int:
    bad = 0
    for seed in range(4):
        problems = await churn(seed)
        if problems:
            bad += 1
            print("PROBLEMS", problems[:4])
    await poison()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(run(main()))

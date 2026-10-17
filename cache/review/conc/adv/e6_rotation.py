"""E6: rotation (make-before-break) under adverse conditions, supervisor level, fake transport.

rotate_after is 230 virtual seconds here (HOUR_NS patched while the rig is built).
"""

import asyncio
import sys

import common
from common import describe, other_tasks, run

import trader.marketdata.link as link_module
from tests.contract.stream.fakes import FakeStreamSession
from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    LoggedSession,
    make_rig,
)
from trader_domain.clock import NS_PER_S
from trader_domain.stream_seam import CloseInfo

S = NS_PER_S
KEY = FSTREAM_PUBLIC


def fast_rig(**kwargs):
    saved = link_module.HOUR_NS
    link_module.HOUR_NS = 10 * S
    try:
        return make_rig(**kwargs)
    finally:
        link_module.HOUR_NS = saved


def state(rig, key=KEY):
    s = rig.status(key)
    return (s.phase.value, s.rotations.started, s.rotations.switched, s.rotations.abandoned, s.generation)


async def until_rotation_starts(rig, key=KEY, limit=400):
    for _ in range(limit):
        await rig.hold(1, step_s=1)
        if rig.status(key).rotations.started:
            return True
    return False


async def scenario_a_old_dies_during_rotation():
    rig = fast_rig()
    rig.carry(["BTCUSDT"])
    await rig.supervisor.start()
    await rig.hold(228)
    # rotation starts at ~230 s: hold the replacement's canary back, kill the old one
    rig.endpoint(KEY)
    started = False
    for _ in range(30):
        await rig.hold(1, step_s=1, keys=[k for k in (FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET)])
        if rig.status(KEY).rotations.started:
            started = True
            break
        rig.push_canary(KEY)
    print("A started:", started, state(rig))
    old = rig.endpoint(KEY).peers[0]
    old.reset_peer()
    await rig.hold(20, step_s=1)
    print("A after old died:", state(rig), "open sessions on key:", sum(1 for p in rig.endpoint(KEY).peers if not p.closed))
    print("A hook calls:", [c for c in rig.hook.calls if c[1] == KEY.name])
    print("A flags:", sorted(f.value for f in rig.supervisor.flags()), "tasks:", rig.supervisor.live_tasks)
    await rig.supervisor.stop()
    print("A leaked:", describe(other_tasks()))


async def scenario_b_replacement_refused():
    rig = fast_rig()
    rig.carry(["BTCUSDT"])
    await rig.supervisor.start()
    await rig.hold(100)
    rig.endpoint(KEY).refuse_handshake(503, times=3)
    await rig.hold(260)
    print("B after refusals:", state(rig), "attempts:", len(rig.transport.attempts(KEY)))
    await rig.hold(400)
    print("B later:", state(rig), "attempts:", len(rig.transport.attempts(KEY)))
    await rig.supervisor.stop()
    print("B leaked:", describe(other_tasks()))


async def scenario_c_replacement_silent():
    rig = fast_rig()
    rig.carry(["BTCUSDT"])
    await rig.supervisor.start()
    await rig.hold(228)
    # from now on the NEW peer of KEY gets no canary frames (acknowledged, silent)
    for i in range(160):
        for key in (FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET):
            rig.push_canary(key)
        # canary only to the first (old) peer of KEY
        old = rig.endpoint(KEY).peers[0]
        if not old.closed:
            old.push_text(rig.canary_text(KEY))
        await rig.driver.advance(S)
    print("C:", state(rig), "hook:", [c for c in rig.hook.calls if c[1] == KEY.name],
          "sessions on key:", [(i, p.closed) for i, p in enumerate(rig.endpoint(KEY).peers)])
    await rig.supervisor.stop()
    print("C leaked:", describe(other_tasks()))


class HangingPrepare:
    def __init__(self, events):
        self.events = events
        self.calls = []

    async def prepare(self, link, generation):
        self.calls.append(("prepare", link, generation))
        await asyncio.Event().wait()
        return True

    def commit(self, link, generation):
        self.calls.append(("commit", link, generation))

    def discard(self, link, generation):
        self.calls.append(("discard", link, generation))


async def scenario_d_prepare_hangs():
    rig = fast_rig()
    hang = HangingPrepare(rig.events)
    rig.parts = rig.parts  # parts are frozen: rebuild a supervisor with the hanging hook
    from dataclasses import replace

    from trader.marketdata.supervisor import ConnectionSupervisor

    parts = replace(rig.parts, generations=hang)
    saved = link_module.HOUR_NS
    link_module.HOUR_NS = 10 * S
    try:
        sup = ConnectionSupervisor(parts, rig.config)
    finally:
        link_module.HOUR_NS = saved
    rig.supervisor = sup
    rig.carry(["BTCUSDT"])
    await sup.start()
    await rig.hold(400)
    print("D:", state(rig), hang.calls[:4])
    await sup.stop()
    print("D leaked:", describe(other_tasks()))


async def scenario_g_stall_in_each_stage():
    results = []
    for offset in (0, 1, 2, 3, 5, 8, 20, 60):
        rig = fast_rig()
        rig.carry(["BTCUSDT"])
        await rig.supervisor.start()
        await rig.hold(229 + 1)
        await rig.hold(offset or 0.5, step_s=1)
        await rig.driver.stall(30 * S)
        await rig.hold(30, step_s=1)
        await rig.supervisor.stop()
        left = describe(other_tasks())
        results.append((offset, state(rig), left, [c[0] for c in rig.hook.calls if c[1] == KEY.name]))
    for r in results:
        print("G", r)


class SlowCloseSession(LoggedSession):
    pass


async def scenario_i_new_fails_during_retire():
    """The replacement fails while the old connection is being closed (close yields for a while)."""
    rig = fast_rig()
    rig.carry(["BTCUSDT"])
    gate = asyncio.Event()
    original_close = FakeStreamSession.close

    async def slow_close(self):
        if self.peer.endpoint.target == rig.endpoint(KEY).target and not gate.is_set():
            await gate.wait()  # the old session's close() blocks until we say so
        return await original_close(self)

    FakeStreamSession.close = slow_close  # type: ignore[method-assign]
    try:
        await rig.supervisor.start()
        await rig.hold(228)
        for _ in range(40):
            await rig.hold(1, step_s=1)
            if any(c[0] == "commit" and c[1] == KEY.name for c in rig.hook.calls):
                break
        print("I committed:", [c for c in rig.hook.calls if c[1] == KEY.name], state(rig))
        # the old close is stuck in _retire; now the NEW connection (current) dies
        new_peer = rig.endpoint(KEY).latest
        new_peer.reset_peer()
        await rig.hold(3, step_s=1)
        names = describe(other_tasks())
        print("I tasks while old close is blocked:", [n for n in names if "fstream/public" in n])
        gate.set()
        await rig.hold(10, step_s=1)
        names = describe(other_tasks())
        print("I tasks after releasing close:", [n for n in names if "fstream/public" in n])
        print("I state:", state(rig), "open peers on key:", [(i, p.closed) for i, p in enumerate(rig.endpoint(KEY).peers)])
        print("I live sessions:", [(s.peer.endpoint.target.route.value) for s in rig.transport.live_sessions])
    finally:
        FakeStreamSession.close = original_close  # type: ignore[method-assign]
        gate.set()
        await rig.supervisor.stop()
    print("I leaked after stop:", describe(other_tasks()))


async def main():
    for name, fn in [
        ("A", scenario_a_old_dies_during_rotation),
        ("B", scenario_b_replacement_refused),
        ("C", scenario_c_replacement_silent),
        ("D", scenario_d_prepare_hangs),
        ("G", scenario_g_stall_in_each_stage),
        ("I", scenario_i_new_fails_during_retire),
    ]:
        if len(sys.argv) > 1 and name not in sys.argv[1:]:
            continue
        print("=== scenario", name)
        await fn()


run(main())

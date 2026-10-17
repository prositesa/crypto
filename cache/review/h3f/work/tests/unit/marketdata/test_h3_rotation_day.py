"""H3 audit (scratch, copy only): the real 23 h rotation over a simulated day, four links, and a
PC sleep (loop stall) that lands in the middle of a rotation."""

from tests.unit.marketdata.hubkit import ALL_KEYS, FSTREAM_MARKET, S, make_rig
from tests.unit.marketdata.support import run_async
from trader_domain.market_quality import LinkPhase

HOUR = 3600 * S


def test_a_day_with_the_default_23_hour_rotation_on_four_links() -> None:
    rig = make_rig()  # registry default: stream.rotate_after_h = 23
    samples: list[tuple[float, int, int, int]] = []

    async def main() -> None:
        rig.carry(["BTCUSD_PERP"])  # a COIN-M symbol: the two dstream links exist too
        async with rig.supervisor:
            for _hour in range(24):
                await rig.hold(3600, step_s=10)
                samples.append(
                    (
                        (rig.clock.monotonic_ns() // S) / 3600,
                        rig.supervisor.live_tasks,
                        rig.open_sessions(),
                        len(rig.listener.lost),
                    )
                )
            statuses = {s.connection_id: s for s in rig.supervisor.statuses()}
            print("\nstatuses:", {k: (v.phase.value, v.generation, v.rotations, v.reconnects_1h) for k, v in statuses.items()})
            print("samples (h, tasks, sessions, lost):", samples[-3:], "max tasks", max(s[1] for s in samples), "max sessions", max(s[2] for s in samples))
            assert set(statuses) == {key.name for key in ALL_KEYS}
            for status in statuses.values():
                assert status.phase is LinkPhase.LIVE
                assert status.rotations.switched == 1, status
                assert status.generation == 2
        assert rig.listener.lost == []
        assert rig.supervisor.live_tasks == 0

    run_async(main())


def test_a_pc_sleep_in_the_middle_of_a_rotation() -> None:
    rig = make_rig(settings_overrides={"rotate_after_h": 1})

    async def main() -> None:
        rig.carry(["BTCUSD_PERP"])
        async with rig.supervisor:
            await rig.hold(1)
            first = rig.transport.attempts(FSTREAM_MARKET)[0]
            await rig.hold((first + HOUR - 3 * S - rig.clock.monotonic_ns()) / S, step_s=5)
            # the replacement connects; only the OLD connections get canary frames for 4 s
            for _ in range(4):
                for key in ALL_KEYS:
                    peers = [p for p in rig.endpoint(key).peers if not p.closed]
                    if peers:
                        peers[0].push_text(rig.canary_text(key))
                await rig.driver.seconds(1)
            during = rig.status(FSTREAM_MARKET)
            print("\nduring rotation:", during.rotations, "open peers", len([p for p in rig.endpoint(FSTREAM_MARKET).peers if not p.closed]))
            tasks_before = rig.supervisor.live_tasks
            await rig.driver.stall(40 * S)  # the PC slept 40 s
            await rig.hold(30)
            after = {s.connection_id: (s.phase.value, s.generation, s.rotations) for s in rig.supervisor.statuses()}
            print("after the sleep:", after, "resumes", rig.supervisor.resumes)
            print("tasks before/after", tasks_before, rig.supervisor.live_tasks, "open sessions", rig.open_sessions(), "crashes", rig.supervisor.crashes.count)
            print("hook calls", [c for c in rig.hook.calls if c[1] == "fstream/market"])
            assert rig.supervisor.resumes >= 1
            assert all(phase == "LIVE" for phase, _, _ in after.values())
            assert rig.open_sessions() == len(ALL_KEYS)
            assert rig.supervisor.crashes.count == 0
        assert rig.supervisor.live_tasks == 0
        assert rig.open_sessions() == 0

    run_async(main())

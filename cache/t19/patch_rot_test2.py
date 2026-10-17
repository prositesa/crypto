from pathlib import Path

p = Path("tests/unit/marketdata/test_supervisor_rotation.py")
s = p.read_text(encoding="utf-8")
start = s.index("def test_a_failure_of_the_new_connection_during_the_old_close_is_noticed_at_once")
new_test = '''def test_a_failure_of_the_new_connection_during_the_old_close_is_noticed_at_once() -> None:
    """Concurrency review F4: ``_serve`` kept waiting for the OLD connection after the hand-over,
    so the end of the NEW one went unnoticed until the old close returned (up to the deadline)."""
    rig = rotating_rig()
    gate = asyncio.Event()
    lost_before_the_old_close_ended: list[tuple[str, int]] = []

    async def scenario() -> None:
        await until_rotation_starts(rig)
        [old] = [session for session in rig.transport.logged if session.label == f"{MARKET}#1"]
        real_close = old.close

        async def slow_close() -> object:
            await gate.wait()
            return await real_close()

        old.close = slow_close  # type: ignore[method-assign]
        for _ in range(20):  # a canary a second until the replacement has taken over
            rig.push_canary()
            await rig.driver.seconds(1)
            if rig.status(FSTREAM_MARKET).generation == 2:
                break
        assert rig.status(FSTREAM_MARKET).generation == 2
        assert ("commit", "fstream/market", 2) in rig.hook.calls  # handed over, the old close waits
        assert f"close {MARKET}#1" not in rig.events  # (it logs only when it gets past the gate)
        rig.endpoint(FSTREAM_MARKET).peers[-1].reset_peer()  # the NEW connection dies
        await rig.driver.seconds(1)
        lost_before_the_old_close_ended.extend((link, gen) for link, gen, _ in rig.listener.lost)
        gate.set()
        await rig.driver.seconds(3)
        assert rig.status(FSTREAM_MARKET).phase is LinkPhase.LIVE  # and the link recovered

    run(rig, scenario)
    assert lost_before_the_old_close_ended == [("fstream/market", 2)]
'''
s = s[:start] + new_test
p.write_text(s, encoding="utf-8", newline="\n")

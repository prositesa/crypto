from pathlib import Path

p = Path("tests/unit/marketdata/test_supervisor_rotation.py")
s = p.read_text(encoding="utf-8")


def rep(old, new, count=1):
    global s
    assert s.count(old) == count, (s.count(old), old[:70])
    s = s.replace(old, new)


rep("        runner = rig.supervisor._runners[FSTREAM_MARKET]\n", "        await rig.hold(2)  # the links connect\n        runner = rig.supervisor._runners[FSTREAM_MARKET]\n", 2)
rep("        old.close = slow_close  # type: ignore[method-assign]", "        old.close = slow_close  # type: ignore[method-assign,assignment]")
rep(
    "        new.task = asyncio.ensure_future(asyncio.sleep(3600))\n",
    "        new.task = asyncio.ensure_future(still_connected())\n",
)
rep(
    "def finished_connection_task() -> asyncio.Task[LinkFailure]:",
    '''async def still_connected() -> LinkFailure:
    await asyncio.sleep(3600)
    return LinkFailure(LinkFailureKind.NETWORK, "test: never reached")


def finished_connection_task() -> asyncio.Task[LinkFailure]:''',
)
p.write_text(s, encoding="utf-8", newline="\n")

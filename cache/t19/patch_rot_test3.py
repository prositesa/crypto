from pathlib import Path

p = Path("tests/unit/marketdata/test_supervisor_rotation.py")
s = p.read_text(encoding="utf-8")
s = s.replace('def finished_connection_task(rig: Rig) -> "asyncio.Task[LinkFailure]":', "def finished_connection_task() -> asyncio.Task[LinkFailure]:")
s = s.replace("finished_connection_task(rig)", "finished_connection_task()")
old = "from trader.marketdata.link import LinkFailureKind\n"
new = "from trader.marketdata.link import LinkFailure, LinkFailureKind\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")

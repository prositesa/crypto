from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
old = '''    text = "7" * (2 * ONE_MIB)  # the library default cap is 1 MiB; ours is 4 MiB

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(compression=compression)) as kit:
'''
new = '''    text = "7" * (2 * ONE_MIB)  # the library default cap is 1 MiB; the setting here is 4 MiB

    async def scenario() -> None:
        async with loopback(
            ScriptedWsServer(compression=compression), max_frame_bytes=4 * ONE_MIB
        ) as kit:
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")

from pathlib import Path

p = Path("tests/unit/marketdata/test_refresh.py")
s = p.read_text(encoding="utf-8")
old = '''    async def main() -> bool:
        return await fallback.poll_once(USD)

    result = asyncio.run(main())
    assert result is False
'''
new = '''    async def main() -> bool:
        return await drive(setup.world.driver, fallback.poll_once(USD), 1)

    result = run_async(main())
    assert result is False
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")

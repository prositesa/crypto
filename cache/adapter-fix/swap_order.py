import pathlib, sys
p = pathlib.Path("src/trader/adapters/binance/adapter.py")
s = p.read_text(encoding="utf-8")
new = "        algo_payload = await self._get(WORKING_ALGO_ORDERS, params)\n        normal_payload = await self._get(WORKING_ORDERS, params)\n"
old = "        normal_payload = await self._get(WORKING_ORDERS, params)\n        algo_payload = await self._get(WORKING_ALGO_ORDERS, params)\n"
if sys.argv[1] == "old":
    assert new in s
    s = s.replace(new, old)
else:
    assert old in s
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")

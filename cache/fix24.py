from pathlib import Path

p = Path("tests/unit/ctl/test_market_loopback_hub.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub("def controls_of(peer: ScriptedPeer) -> list[dict[str, object]]:", "def controls_of(peer: ScriptedPeer) -> list[dict[str, Any]]:")
sub("from typing import Final, Self\n", "from typing import Any, Final, Self\n")
sub(
    '''        data = {"e": "EquityUpdate", "E": now_ms, "t": now_ms - 3_600_000, "T": now_ms + 3_600_000, "S": "NO_TRADING"}  # fmt: skip
''',
    '''        data = {
            "e": "EquityUpdate", "E": now_ms, "t": now_ms - HOUR_MS, "T": now_ms + HOUR_MS,
            "S": "NO_TRADING",
        }  # fmt: skip
''',
)
sub(
    '''            "e": "markPriceUpdate", "E": now_ms, "s": "BTCUSD_PERP", "p": "82786.2", "ap": "82786.2",
            "P": "82779.5", "i": "82830.8", "r": "0.00010000", "T": now_ms + 3_600_000, "st": 2,
''',
    '''            "e": "markPriceUpdate", "E": now_ms, "s": "BTCUSD_PERP", "p": "82786.2",
            "ap": "82786.2", "P": "82779.5", "i": "82830.8", "r": "0.00010000",
            "T": now_ms + HOUR_MS, "st": 2,
''',
)
sub('                "T": now_ms + 3_600_000, "st": 1,\n', '                "T": now_ms + HOUR_MS, "st": 1,\n')
sub("JOIN_S: Final = 30\n", "JOIN_S: Final = 30\nHOUR_MS: Final = 3_600_000\n")
sub(
    "        feeders = [asyncio.ensure_future(feed(self.fstream)), asyncio.ensure_future(feed(self.dstream))]\n",
    "        feeders = [\n            asyncio.ensure_future(feed(self.fstream)),\n            asyncio.ensure_future(feed(self.dstream)),\n        ]\n",
) if "        feeders = [asyncio.ensure_future(feed(self.fstream)), asyncio.ensure_future(feed(self.dstream))]\n" in s else None
p.write_text(s, encoding="utf-8", newline="\n")

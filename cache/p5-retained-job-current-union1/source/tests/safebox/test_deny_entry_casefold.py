"""The SI2 permanent batch deny rule compares paths without case."""

from trader_safebox.venues.common import DenyEntry, DenyMatch


def test_permanent_deny_matches_uppercase_path() -> None:
    entry = DenyEntry(
        match=DenyMatch.SUBSTRING,
        value="batch",
        methods=frozenset({"*"}),
        excepts=(),
        why="4.6: batch requests are refused by name",
    )
    assert entry.refuses("GET", "fapi.binance.com", "/fapi/v1/BATCHORDERS", {})

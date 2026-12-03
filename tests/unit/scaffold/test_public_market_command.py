"""The one public-market command forwards each router job to its module."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts import public_market

if TYPE_CHECKING:
    import pytest


class Tool:
    def __init__(self) -> None:
        self.argv: list[str] | None = None
        self.bare = False

    def main(self, argv: list[str] | None = None) -> int:
        self.argv = argv
        self.bare = argv is None
        return 0


def test_one_command_forwards_each_job(monkeypatch: pytest.MonkeyPatch) -> None:
    names = ("public_market_history", "venues", "history_move", "public_market_reconcile")
    tools = {name: Tool() for name in names}
    monkeypatch.setattr(public_market, "load", lambda name: tools[name])
    assert public_market.main(["archive", "loop", "--config", "c"]) == 0
    assert tools["public_market_history"].argv == ["loop", "--config", "c"]
    assert public_market.main(["venues", "loop", "--config", "c"]) == 0
    assert tools["venues"].argv == ["loop", "--config", "c"]
    assert public_market.main(["reconcile", "loop", "--config", "c"]) == 0
    assert tools["public_market_reconcile"].argv == ["loop", "--config", "c"]
    assert public_market.main(["roll", "--config", "c"]) == 0
    assert tools["history_move"].argv == ["--config", "c", "roll"]
    assert public_market.main(["nope"]) == 2

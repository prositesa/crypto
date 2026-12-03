"""One public-market program for every venue.

The router starts this file for live recording, the Binance archive, the other
venues' archives, reconciliation and the yearly roll. Those jobs stay in their
modules and are loaded from this command, so the start script no longer names
a different program for each one.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

RECORDER = frozenset({"live", "ratios", "history", "check-config"})
DIRECT = frozenset({"reconcile", "archive", "venues", "mirror"})
ARGV_MAIN = {
    "reconcile": "public_market_reconcile",
    "archive": "public_market_history",
    "venues": "venues",
    "mirror": "mirror",
}
BARE = {"deribit": "public_deribit_recorder", "liquidations": "public_liquidation_recorder"}


def load(name: str) -> ModuleType:
    """Load one sibling tool. deploy/router holds the tools not copied beside this file yet."""
    here = Path(__file__).resolve().parent
    extra = here.parent / "deploy" / "router"
    if not (here / f"{name}.py").is_file() and (extra / f"{name}.py").is_file():
        folder = str(extra)
        if folder not in sys.path:
            sys.path.insert(0, folder)
    return importlib.import_module(name)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("public-market command required", file=sys.stderr)
        return 2
    command, rest = args[0], args[1:]
    if command in RECORDER:
        sys.argv = [sys.argv[0], *args]
        return int(load("public_market_recorder").main())
    if command in DIRECT:
        return int(load(ARGV_MAIN[command]).main(rest))
    if command in BARE:
        sys.argv = [sys.argv[0], *rest]
        return int(load(BARE[command]).main())
    if command == "roll":
        forwarded = rest if "roll" in rest else [*rest, "roll"]
        return int(load("history_move").main(forwarded))
    print(f"public-market command refused: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

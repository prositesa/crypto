"""R0 scratch: which src (and tests/scripts) names the Phase 4 money tokens would flag."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tests.architecture.rules import money  # noqa: E402
from tests.architecture.rules.sources import python_files, scan_files  # noqa: E402

NEW = frozenset(
    {
        "stop", "entry", "exit", "liq", "liquidation", "exposure", "loss", "losses", "profit",
        "mark", "bid", "ask", "upnl", "drawdown", "hwm", "risk",
    }
)  # fmt: skip

before = scan_files(money.scan_money_floats, python_files("src"))
print("before (src):", len(before))
for finding in before:
    print("  ", finding.render())
money.MONEY_TOKENS = money.MONEY_TOKENS | NEW
for roots in (("src",), ("tests", "scripts", "tools")):
    after = scan_files(money.scan_money_floats, python_files(*roots))
    print(f"after {roots}:", len(after))
    for finding in after:
        print("  ", finding.render())

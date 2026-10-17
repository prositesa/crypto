"""Scratch (H7, M§73 / exit codes): a symbol is called "not listed" when its listing was never read.

Offline rig. Case A: the internet is down from the start (every read fails, every connect is
refused). Case B: only the COIN-M listing read (dapi exchangeInfo) fails, everything else works.
Spec: a failed read is UNKNOWN (exit 3, BX-DC-06); M§73: never state exchange facts that were not
read. Prints the exit code and the MD.watch / BOOK lines.
"""

import sys

sys.path.insert(0, ".")

from down_from_start import cut  # noqa: E402

from tests.unit.ctl.market_support import make_wiring, run_market_ctl  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.market_ports import MarketRestError, MarketRestFault  # noqa: E402

TIMEOUT = MarketRestError(MarketRestFault.TIMEOUT, "read timed out")
CASES = {
    "A-down": (
        ["market", "book", "BTCUSDT", "--seconds", "20"],
        ["market", "check", "--seconds", "30", "--symbols", "BTCUSDT,BTCUSD_PERP"],
        ["market", "watch", "--seconds", "20", "--interval-s", "10", "--symbols", "BTCUSDT"],
    ),
    "B-dapi-listing": (
        ["market", "book", "BTCUSD_PERP", "--seconds", "20"],
        ["market", "check", "--seconds", "30", "--symbols", "BTCUSDT,BTCUSD_PERP"],
    ),
}

for case, commands in CASES.items():
    for argv in commands:
        wiring = make_wiring(sessions=True)
        if case == "A-down":
            cut(wiring)
        else:
            wiring.rig.rest.listing_errors[ContractVenue.COIN_M] = TIMEOUT
        result = run_market_ctl(argv, wiring)
        print(f"### {case}: {' '.join(argv)} -> exit {result.code}")
        lines = result.stdout.splitlines()
        for index, line in enumerate(lines):
            if line.startswith(("BOOK    ", "  [FAIL]", "  [UNKNOWN] MD.watch", "  [UNKNOWN] MD.hub")):
                print("  |", line)
                for follow in lines[index + 1 : index + 5]:
                    if follow.startswith("             "):
                        print("  |", follow)
            if line.startswith(("  FAILED", "  NOT VERIFIED", "  PASSED")):
                print("  R|", line)

"""Scratch (H7, M§73): `market universe` and `market bootstrap` when only the COIN-M listing fails.

Offline rig. Does a family whose listing was not read print as zero (an invented fact) or as
"not read"?
"""

from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault

TIMEOUT = MarketRestError(MarketRestFault.TIMEOUT, "read timed out")
for argv in (["market", "universe"], ["market", "bootstrap"], ["market", "universe", "--family", "coinm"]):
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.listing_errors[ContractVenue.COIN_M] = TIMEOUT
    result = run_market_ctl(argv, wiring)
    print(f"### {' '.join(argv)} -> exit {result.code}")
    for line in result.stdout.splitlines()[:40]:
        print("  |", line)

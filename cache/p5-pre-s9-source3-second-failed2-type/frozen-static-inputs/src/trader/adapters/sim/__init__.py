"""SimExchange: deterministic simulated exchange with fault injection.

Owner document: EXECUTION.md and RECONCILIATION.md (fault test catalogue).
Filled in: Phase 5 (AR-P-05).
Step 1b adds nothing here unless the phase above names Phase 1.
"""

from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript, PriceScript, PriceStep
from trader.adapters.sim.settings import SimCapital, SimSettings

__all__ = (
    "Fault",
    "FaultKind",
    "FaultScript",
    "PriceScript",
    "PriceStep",
    "SimCapital",
    "SimExchange",
    "SimSettings",
)

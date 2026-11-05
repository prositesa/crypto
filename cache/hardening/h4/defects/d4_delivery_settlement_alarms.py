"""H4-D4: a quarterly delivery settlement raises the alarm D15 says it must not.

Plan: .cache/p5-design/PLAN.md 7.5 D15 "quarterly delivery: classified DELIVERY_SETTLEMENT
(prefix, else contract status plus flat), no alarm".

Product: src/trader_domain/recon_model.py ``_compare_position`` (~lines 2466-2504) counts only
OWN and GUARD_BACKSTOP fills as the explanation of a position change; the exchange's
``settlement_autoclose-`` fill (Ownership.EXCHANGE_SETTLEMENT) explains nothing, even with the
adapter's ContractFact(delivered=True). The settled position is D2 MISMATCH:
NTC.UNKNOWN_POSITION_STATE, the EXCHANGE_FAULT input, and HALTED at recon.max_resolve_s. Once
the history window passes the settlement fill, the same trade is reported again as
EXTERNAL_CLOSE (H4-D8).
"""

from decimal import Decimal

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import Shown, h4_rig, outside_close  # noqa: E402
from trader_domain.exec_ids import Ownership  # noqa: E402
from trader_domain.recon_model import ContractFact  # noqa: E402
from trader_domain.risk_codes import RiskCode  # noqa: E402

h4 = h4_rig()
h4.settle()
real = outside_close(h4, Decimal("0.030"))
h4.usd.rename[real] = Shown("settlement_autoclose-SIM-1", Ownership.EXCHANGE_SETTLEMENT)
h4.local.contracts = (ContractFact(scope=h4.scope, key=h4.key, delivered=True, session_open=None),)
runs = []
for _ in range(3):
    h4.advance_s(61)
    runs.append(h4.must_full())
first, last = runs[0], runs[-1]
present = (
    RiskCode.UNKNOWN_POSITION_STATE in first.verdicts.ntc
    or first.exchange_fault
    or h4.recon.halted
)
verdict(
    "H4-D4",
    present,
    f"closures={first.closures} then {last.closures}; ntc={[c.value for c in first.verdicts.ntc]}"
    f"; exchange_fault={first.exchange_fault}; halted after {61 * 3} s={h4.recon.halted}",
    "DELIVERY_SETTLEMENT with no alarm: no UNKNOWN_POSITION_STATE, no EXCHANGE_FAULT input, "
    "never HALTED, the classification kept",
)

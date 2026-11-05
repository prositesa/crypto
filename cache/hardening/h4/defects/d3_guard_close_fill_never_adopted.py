"""H4-D3: a gfl (or gfd) close that sbox SENT is never adopted: its fill never explains D2.

Plan: .cache/p5-design/PLAN.md AMENDMENT 5 section 5 E3: "a gfl or gfd order is adopted as a
reduce-only close, and its fills explain D2; all report NTC.GUARD_BACKSTOP, with no
DURABILITY_VIOLATION, no EXCHANGE_FAULT input, no HALTED and no N13 sweep"; its test "a gfl
fill with no core journal row explains the position change".

Product: src/trader/recon/recon.py ``Recon._sent_bindings`` (~lines 2001-2030) asks sbox's
write.status only about guard ids found in the OPEN order and algo stores (``packet.orders``,
``packet.algos``). A gfl/gfd reduce-only MARKET close fills at once and is seen only in
userTrades and allOrders, so sbox is never asked, its binding is never in
``ReadSet.sbox_sent_cids``, and recon_model treats the fill as ORPHAN_OURS: D2 MISMATCH,
NTC.UNKNOWN_POSITION_STATE, the EXCHANGE_FAULT input, HALTED at recon.max_resolve_s. (The
recon_model unit test passes because it builds sbox_sent_cids by hand.)
"""

from decimal import Decimal

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import Shown, gfl_id, h4_rig, outside_close  # noqa: E402
from trader_domain.exec_ids import Ownership  # noqa: E402
from trader_domain.risk_codes import RiskCode  # noqa: E402

h4 = h4_rig()
h4.settle()
real = outside_close(h4, Decimal("0.030"))  # sbox's guard flatten of the whole position
h4.usd.rename[real] = Shown(gfl_id(), Ownership.OWN)
h4.sbox.answer(h4.scope, h4.key, gfl_id(), value=True)  # sbox: SENT
h4.advance_s(6)
result = h4.must_full()
asked = [b.client_id for b in h4.sbox.asked]
present = (
    RiskCode.UNKNOWN_POSITION_STATE in result.verdicts.ntc
    or result.exchange_fault
    or RiskCode.GUARD_BACKSTOP not in result.verdicts.ntc
)
verdict(
    "H4-D3",
    present,
    f"sbox asked {asked}; ntc={[c.value for c in result.verdicts.ntc]}; "
    f"exchange_fault={result.exchange_fault}; closures={result.closures}",
    "sbox is asked about the gfl id; NTC.GUARD_BACKSTOP; D2 explained (ADOPT_TRADE); no "
    "UNKNOWN_POSITION_STATE, no EXCHANGE_FAULT input",
)

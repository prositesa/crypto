"""H4-D2: the history cursors move past windows whose reads failed.

(a) src/trader/recon/recon.py ``Recon._segment`` (~line 1846): the cursor proposal checks only
    userTrades, allOrders and income; a failed allAlgoOrders or forceOrders read still moves
    the instrument's cursor, so that window is never read again.
(b) src/trader/recon/recon.py ``Recon._segment`` (~1851) and ``_run`` (~1341): the income
    cursor ``_income_since_ms`` is ONE value for both listing segments; the other segment's
    complete reads move it past this segment's failed income read. A funding fee inside the
    failed window is never read again: the later wallet drift is unexplained
    (NTC.EXCHANGE_INCONSISTENT, HALTED at recon.max_resolve_s), instead of explained by income.

Plan: H4 "fail closed on any failed read"; E13 "the history cursors move only once the read was
judged and adopted (a pass thrown away ... keeps the old window)"; 7.5 D5.
"""

import asyncio
from decimal import Decimal

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import FAILURES, h4_rig  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.risk_codes import RiskCode  # noqa: E402
from trader_domain.risk_inputs import PoolBalance  # noqa: E402

# (a) a failed forceOrders read moves the instrument cursor
h4 = h4_rig()
h4.settle()
before = h4.recon._cursor_ms[h4.key]
h4.usd.fail["liquidations_since"] = FAILURES["RETRYABLE_503"]
h4.advance_s(200)
h4.must_full()
moved_a = h4.recon._cursor_ms[h4.key] - before

# (b) a failed USD-M income read; the funding fee inside its window is never read again
h4 = h4_rig()
h4.settle()
rows = asyncio.run(h4.venue.balances(deadline_ns=h4.clock.monotonic_ns() + 10**9))
assert rows.snapshot is not None
wallet = next(r.wallet_balance for r in rows.snapshot if r.asset == "USDT")
h4.local.base.expected_pools = (
    PoolBalance(
        venue=ContractVenue.USD_M,
        asset="USDT",
        wallet_balance=wallet,
        margin_balance=wallet,
        available_balance=wallet,
    ),
)
h4.advance_s(30)
h4.venue.funding(h4.key, "fund-h4-d2", Decimal("0.03"), utc_ns=h4.clock.now_utc_ns())
h4.advance_s(170)
h4.usd.fail["income_window"] = FAILURES["RETRYABLE_503"]
h4.usd.fail["balances"] = FAILURES["RETRYABLE_503"]
h4.must_full()
h4.usd.fail.clear()
h4.advance_s(1)
healed = h4.must_full()
unexplained = RiskCode.EXCHANGE_INCONSISTENT in healed.verdicts.ntc

verdict(
    "H4-D2",
    moved_a > 0 or unexplained,
    f"(a) cursor moved {moved_a} ms past a failed forceOrders read; (b) after a failed income "
    f"read the funding fee is unexplained: ntc={[c.value for c in healed.verdicts.ntc]}",
    "no cursor moves past a failed history read; the healed run reads the funding fee and "
    "explains the wallet change (D5 DRIFT RC-O09:explained, ADOPT_BALANCE)",
)

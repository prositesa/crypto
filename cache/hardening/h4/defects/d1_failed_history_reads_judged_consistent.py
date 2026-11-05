"""H4-D1: a FULL run whose allOrders, allAlgoOrders, forceOrders or income read failed is
judged CONSISTENT; entries stay allowed (fail open).

Plan: .cache/p5-design/PLAN.md H4 "fail closed on any failed read"; 7.3 "UNKNOWN (a read
failed: never 'missing', never 'flat')"; 7.2 L-E (FULL adds userTrades, income, allOrders and
forceOrders). Product: src/trader_domain/recon_model.py ``_read_view``/``compare`` emit UNKNOWN
for failed orders/algos/positions (RC-02), fills (D10), balances (D5) and configs (D6) only;
a failed ``all_orders`` or ``income`` read is never judged. src/trader/recon/recon.py
``Recon._segment`` (lines ~1788-1804) reads allAlgoOrders and forceOrders but only counts them
(``_count``); they never reach the packet, so their failure is invisible to the verdict.
"""

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import FAILURES, h4_rig  # noqa: E402

open_reads = []
for read in ("orders_since", "algos_since", "liquidations_since", "income_window"):
    h4 = h4_rig()
    h4.settle()
    h4.usd.fail[read] = FAILURES["RETRYABLE_503"]
    h4.advance_s(6)
    result = h4.must_full()
    if result.consistent and h4.recon.entries_allowed():
        open_reads.append(read)

verdict(
    "H4-D1",
    bool(open_reads),
    f"FULL run consistent, entries_allowed() True after a failed {open_reads}",
    "the run is not consistent (an UNKNOWN verdict) and risk-increasing entries are refused",
)

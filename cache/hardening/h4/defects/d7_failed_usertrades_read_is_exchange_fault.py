"""H4-D7: a failed userTrades read turns our own stop's close into an unexplained D2 MISMATCH
with the EXCHANGE_FAULT trip input, instead of UNKNOWN.

Plan: 7.3 "UNKNOWN (a read failed: never 'missing', never 'flat')"; 7.5 D2 (unexplained means
userTrades do not explain it, not that userTrades could not be read); PLAN 7.8 EXCHANGE_FAULT.

Product: src/trader_domain/recon_model.py ``_compare_position`` (~lines 2470-2504):
``explained = v.fills is not None and old_qty + explained_delta == actual_qty``; with the fills
read failed ``explained`` is False, so the verdict is MISMATCH (RC-O06), NTC.UNKNOWN_POSITION_STATE
and ``c.exchange_fault = True``. One transient 503 on userTrades right after our stop filled
raises the EXCHANGE_FAULT input; an outage beyond recon.max_resolve_s HALTS the venue.
"""

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import FAILURES, h4_rig, not_match  # noqa: E402

h4 = h4_rig()
h4.settle()
h4.rig.mark("81000.00")  # our own stop fills
h4.usd.fail["fills_since"] = FAILURES["RETRYABLE_503"]
h4.advance_s(6)
result = h4.must_full()
d2 = [row for row in not_match(result) if row[0] == "D2"]
verdict(
    "H4-D7",
    result.exchange_fault or any(row[1] == "MISMATCH" for row in d2),
    f"D2={d2}, exchange_fault={result.exchange_fault}",
    "D2 UNKNOWN while the fills are unread; no EXCHANGE_FAULT input from a failed read",
)

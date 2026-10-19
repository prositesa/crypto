"""Record only source locations of Decimal exceptions in the new public D4 fixtures."""
from decimal import ROUND_UP, Context, DecimalException, Inexact, Rounded, localcontext
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))
from tests.unit.risk.test_r10_numeric_context import _case
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import DecisionContext

rows = {}
for kind in ("inverse_perpetual", "inverse_delivery"):
    case = _case(kind)
    context = DecisionContext.capture(*case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns)
    events = []
    def trace(frame, event, arg):
        if event == "exception" and isinstance(arg[1], DecimalException):
            path = Path(frame.f_code.co_filename).resolve()
            if path.is_relative_to(REPO / "src"):
                row = {"file": str(path.relative_to(REPO)), "line": frame.f_lineno,
                       "function": frame.f_code.co_name, "exception": type(arg[1]).__name__}
                if row not in events and len(events) < 20:
                    events.append(row)
        return trace
    with localcontext(Context(prec=6, rounding=ROUND_UP, Emin=-9, Emax=9)) as hostile:
        hostile.traps[Inexact] = True
        hostile.traps[Rounded] = True
        sys.settrace(trace)
        try:
            result = context.replay()
        finally:
            sys.settrace(None)
    rows[kind] = {"decimal_exception_locations": events,
                  "decision": result.answer.verdict.decision.value,
                  "codes": [code.value for code in result.answer.verdict.reason_codes]}
target = HERE / "numeric-context-first-exception-trace.json"
with target.open("x", encoding="utf-8") as f:
    json.dump(rows, f, indent=2)
print(json.dumps(rows))

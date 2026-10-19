"""Local synthetic-only failure trace; wrappers preserve the original return/exception."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from tests.unit.risk.test_r10_gate_contracts import _multi_account_case
from trader_domain import risk_evaluate, risk_verify

original_entry = risk_evaluate._entry
original_verify = risk_verify.verify_approval

def traced_entry(*args, **kwargs):
    try:
        return original_entry(*args, **kwargs)
    except Exception:
        traceback.print_exc()
        raise

def traced_verify(intent, inputs, limits, state, derived, policy, answer):
    result = original_verify(intent, inputs, limits, state, derived, policy, answer)
    if not result:
        try:
            risk_verify._RawGates(intent, inputs, limits, policy).run()
            risk_verify._Check(intent, inputs, limits, state, derived, policy, answer).run()
        except Exception:
            traceback.print_exc()
    return result

risk_evaluate._entry = traced_entry
risk_verify.verify_approval = traced_verify
_multi_account_case()

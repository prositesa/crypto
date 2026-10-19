"""Positive controls for the two explicitly repaired synthetic R10 fixtures."""
import hashlib
import json
import sys
import traceback
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.test_verify_independence import _case
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval

out = {'python': sys.version, 'results': {}}
for name, builder in (
    ('verifier_case', _case),
    ('tradfi_family', lambda: family_case(family_spec('XAU', ContractFamily.TRADIFI_PERPETUAL), price=Decimal(100))),
):
    result = {}
    try:
        raw = builder()
        case = raw[:6]
        report = evaluate_gates(case[0], case[1], case[2], case[3], case[5])
        answer = raw[6] if len(raw) == 7 else evaluate(*case)
        result = {'gates_open': report.open, 'gate_codes': [c.value for c in report.codes],
                  'decision': answer.verdict.decision.value,
                  'reason_codes': [c.value for c in answer.verdict.reason_codes],
                  'has_approval': answer.approval is not None,
                  'independent_verify': verify_approval(*case, answer)}
        result['passed'] = (report.open and answer.approval is not None and result['independent_verify']
                            and answer.verdict.decision in (VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED))
    except Exception as exc:
        result = {'passed': False, 'exception': type(exc).__name__, 'text': str(exc),
                  'traceback': traceback.format_exc()}
    out['results'][name] = result
out['source_hashes'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in (
    'tests/unit/risk/family_support.py', 'tests/unit/risk/test_verify_independence.py',
    'tests/unit/risk/test_verify_gates.py', 'tests/unit/risk/test_engine_family_gates.py',
    'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py')}
(Path(__file__).parent / 'fixture-baseline.json').write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps(out, indent=2))
raise SystemExit(0 if all(row['passed'] for row in out['results'].values()) else 1)

"""First unfinished R10 baseline diagnosis; no source edits, synthetic fact repairs or gate bypass."""
import datetime as dt
import hashlib
import inspect
import json
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
OUT = Path(__file__).resolve().parent

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk import test_verify_independence as verifier_fixture
from trader_domain import risk_evaluate
from trader_domain.risk_verify import verify_approval

PATHS = (
    'src/trader_domain/risk_ceilings.py', 'src/trader_domain/risk_evaluate.py',
    'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_verdict.py',
    'src/trader_domain/risk_verify.py', 'tests/unit/risk/engine_support.py',
    'tests/unit/risk/family_support.py', 'tests/unit/risk/input_support.py',
    'tests/unit/risk/test_verify_gates.py', 'tests/unit/risk/test_verify_independence.py',
)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in PATHS}


def report_dict(report):
    return {'open': report.open, 'codes': [code.value for code in report.codes],
            'notes': list(report.notes)}


def facts(case):
    _, inputs, _, _, _, policy = case[:6]
    spec = inputs.instruments[0]
    return {'book': inputs.book.value, 'now_utc_ns': inputs.now_utc_ns,
            'instrument_as_of_utc_ns': spec.as_of_utc_ns,
            'instrument_age_ns': inputs.now_utc_ns - spec.as_of_utc_ns,
            'instrument_policy_max_age_ns': policy.gate_policy.instrument_max_age_ns,
            'guard_as_of_ns': policy.guard.as_of_ns,
            'guard_origin_source': policy.guard_origin.source.value,
            'guard_origin_book': policy.guard_origin.book.value,
            'mapping_count': len(inputs.coin_mappings)}


receipt = {'checked_at': dt.datetime.now(dt.timezone.utc).isoformat(),
           'runtime': sys.version, 'executable': sys.executable,
           'scope': 'entry_case positive baseline and existing independent-verifier _case constructor only',
           'hashes_before': hashes(), 'entry': {}, 'verifier_fixture': {}}
failed_requires = []
real_require = risk_evaluate._GateRun.require


def recording_require(self, condition, code):
    if not condition:
        frame = inspect.currentframe().f_back
        failed_requires.append({'gate_method': frame.f_code.co_name,
                                'source_line': frame.f_lineno, 'code': code.value})
    return real_require(self, condition, code)


with patch.object(risk_evaluate._GateRun, 'require', recording_require):
    try:
        case = entry_case()
        report = risk_evaluate.evaluate_gates(case[0], case[1], case[2], case[3], case[5])
        receipt['entry']['facts'] = facts(case)
        receipt['entry']['gates'] = report_dict(report)
        receipt['entry']['failed_require_checks'] = list(failed_requires)
        failed_requires.clear()
        answer = risk_evaluate.evaluate(*case)
        receipt['entry']['decision'] = answer.verdict.decision.value
        receipt['entry']['reason_codes'] = [code.value for code in answer.verdict.reason_codes]
        receipt['entry']['has_approval'] = answer.approval is not None
        receipt['entry']['approved_quantity'] = str(answer.verdict.approved_quantity)
        receipt['entry']['independent_verify'] = verify_approval(*case, answer)
    except Exception as exc:
        receipt['entry']['exception'] = {'type': type(exc).__name__, 'text': str(exc),
                                          'traceback': traceback.format_exc()}

    failed_requires.clear()
    actual_gate = verifier_fixture.evaluate_gates

    def recording_verifier_gate(intent, inputs, limits, state, policy):
        report = actual_gate(intent, inputs, limits, state, policy)
        receipt['verifier_fixture']['facts'] = facts((intent, inputs, limits, state, None, policy))
        receipt['verifier_fixture']['gates'] = report_dict(report)
        receipt['verifier_fixture']['failed_require_checks'] = list(failed_requires)
        return report  # No repair, bypass or altered return value.

    try:
        with patch.object(verifier_fixture, 'evaluate_gates', recording_verifier_gate):
            case = verifier_fixture._case()
        receipt['verifier_fixture']['decision'] = case[6].verdict.decision.value
        receipt['verifier_fixture']['independent_verify'] = verify_approval(*case)
    except Exception as exc:
        receipt['verifier_fixture']['exception'] = {
            'type': type(exc).__name__, 'text': str(exc), 'traceback': traceback.format_exc()}

receipt['hashes_after'] = hashes()
receipt['source_files_unchanged'] = receipt['hashes_before'] == receipt['hashes_after']
receipt['diagnostic_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
(OUT / 'baseline-diagnostic.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))

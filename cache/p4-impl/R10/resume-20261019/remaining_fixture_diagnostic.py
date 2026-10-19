"""Diagnose focused R10 residuals without repairing facts, gates or expectations."""
import hashlib
import inspect
import json
import linecache
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from tests.unit.risk import test_verify_independence as testmod
from trader_domain import risk_verify
from trader_domain.risk_evaluate import evaluate_gates

results = []
failed_checks = []
original_require = risk_verify._require
original_known = risk_verify._known
original_verify = testmod.verify_approval


def caller():
    f = inspect.currentframe().f_back.f_back
    return {'method': f.f_code.co_name, 'line': f.f_lineno,
            'source': linecache.getline(f.f_code.co_filename, f.f_lineno).strip()}


def require(condition):
    if not condition:
        failed_checks.append({'failure': '_require', **caller()})
    return original_require(condition)


def known(value):
    if value is None:
        failed_checks.append({'failure': '_known(None)', **caller()})
    return original_known(value)


def verify(*args):
    result = original_verify(*args)
    report = evaluate_gates(args[0], args[1], args[2], args[3], args[5])
    answer = args[6]
    results[-1]['calls'].append({'verified': result, 'verifier_failures': list(failed_checks),
                                'raw_gate_codes': [c.value for c in report.codes],
                                'raw_gate_notes': list(report.notes),
                                'recorded_verdict_gates': None if answer.verdict.gates is None else answer.verdict.gates.model_dump(mode='json'),
                                'origin_book': args[5].guard_origin.book.value,
                                'origin_source': args[5].guard_origin.source.value,
                                'intent_book': args[0].book.value})
    failed_checks.clear()
    return result


with patch.object(risk_verify, '_require', require), patch.object(risk_verify, '_known', known), patch.object(testmod, 'verify_approval', verify):
    for name in (
        'test_management_checks_whole_held_risk_and_downward_brakes',
        'test_live_consent_binds_ceiling_hash_instead_of_current_working_limits',
        'test_management_risk_keeps_raw_declared_stop_after_tick_rounding',
        'test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget',
    ):
        results.append({'test': name, 'calls': []})
        failed_checks.clear()
        try:
            getattr(testmod, name)()
        except Exception as exc:
            results[-1]['test_exception'] = {'type': type(exc).__name__, 'text': str(exc)}

out = {'results': results,
       'source_hashes': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in (
           'tests/unit/risk/family_support.py', 'tests/unit/risk/test_verify_independence.py',
           'tests/unit/risk/test_verify_gates.py', 'tests/unit/risk/test_engine_family_gates.py',
           'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py')}}
(Path(__file__).parent / 'remaining-fixture-diagnostic.json').write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps(out, indent=2))

"""Capture actual raw gate reports for the changed synthetic LIVE consent fixture."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tests.unit.risk import test_verify_independence as testmod

reports = []
real = testmod.evaluate_gates


def gate(*args):
    report = real(*args)
    reports.append({'book': args[0].book.value, 'report': report.model_dump(mode='json')})
    return report


out = {'reports': reports}
try:
    with patch.object(testmod, 'evaluate_gates', gate):
        testmod.test_live_consent_binds_ceiling_hash_instead_of_current_working_limits()
except Exception as exc:
    out['exception'] = {'type': type(exc).__name__, 'text': str(exc)}
(Path(__file__).parent / 'live-fixture-diagnostic.json').write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps(out, indent=2))

"""Retain unexecuted GREEN auditor, prepare a strictly bounded actual RED audit."""
import hashlib
from pathlib import Path

here = Path(__file__).resolve().parent
prior = here / 'audit_whole_root_01a16039.py'
assert hashlib.sha256(prior.read_bytes()).hexdigest() == '4774eeb2eda149e215895064261d73b9561d4f688ba54e06fb16051a36e3fcda'
text = prior.read_text(encoding='utf-8')
changes = {
    "assert observed == expected": "extra_id = 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src'\n        extra = [v for v in report['failures'] if v['id'] == extra_id]\n        assert len(extra) == 1 and extra[0]['kind'] == 'failed'\n        assert observed == expected + Counter((v['id'], v['kind'], v['fingerprint']) for v in extra)\n        assert \"src/trader/risk/paper_guard.py:2461 [HYG-1] statement runs at import\" in raw",
    "{'collect': 3, 'failed': 5, 'passed': 24165, 'skipped': 115}": "{'collect': 3, 'failed': 6, 'passed': 24164, 'skipped': 115}",
    "'all8_raw_failure_fingerprints_and_ids_exact': True": "'known8_raw_failure_fingerprints_and_ids_exact': True, 'new_exact_failure': extra[0]",
    "eligible = summary['verdict'] == 'GREEN' and not summary['findings'] and host['exit'] == 0": "assert summary['verdict'] == 'RED' and host['exit'] == 1\nassert summary['findings'] == ['new pytest failed in leg ' + leg + ': tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src' for leg in ('A', 'B')]\neligible = False",
    "'whole-root-audit-01a16039-v1.json'": "'whole-root-RED-audit-01a16039-v1.json'",
    "'Guard risk policy custody component source epoch; not full R11, ENTRY, Linux vault/mail or economic acceptance.'": "'Actual guard component whole gate RED: sole new HYG-1 bare module metadata binder call in both legs. No acceptance or ledger waiver. Repair requires explicit claim and focused regression plus whole recheck.'"
}
for old, new in changes.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new)
target = here / 'audit_whole_RED_root_01a16039.py'
assert not target.exists()
target.write_text(text, encoding='utf-8')
compile(text, str(target), 'exec')
print(hashlib.sha256(target.read_bytes()).hexdigest())

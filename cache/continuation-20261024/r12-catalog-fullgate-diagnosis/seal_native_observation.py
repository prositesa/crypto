"""Saved native single-case acceptance only; do not infer old full-load failure repaired."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
archive = ROOT / '.cache/continuation-20261024/linux-archives/P4-REPAIR13-6D8'
run = archive / 'P4-CATALOG-OBS13'
manifest = json.loads((archive / 'manifest.json').read_bytes())
result = json.loads((run / 'result.json').read_bytes())
raw = (run / 'run.log').read_text(encoding='utf-8')
native = json.loads(re.search(r'^LINUX-GATE-RESULT (.*)$', raw, re.M).group(1))
report = native['steps']['pytest-B']['report']
assert result['exit'] == 0 and result['source_unchanged'] is True
assert report['outcomes'] == {'passed': 1} and report['deselected'] == 0
assert not report['failures'] and not report['skips']
assert '1 passed in 8.68s' in raw
document = {
    'status': 'EXACT_CURRENT_NATIVE_CASE_ACCEPTED_HISTORICAL_FULL_LOAD_CAUSE_STILL_OPEN',
    'head': manifest['head'], 'files': len(manifest['files']),
    'manifest_sha256': hashlib.sha256((archive / 'manifest.json').read_bytes()).hexdigest(),
    'archive_sha256': manifest['archive_sha256'],
    'raw_result': str(run / 'result.json'), 'raw_log_sha256': result['log_sha256'],
    'actual_report': report, 'actual_case_seconds': '8.68', 'native_pytest_step_seconds_rounded': '10.6',
    'native_python': native['python'], 'machine': native['machine'], 'all_1279_pins_unchanged': True,
    'case': 'tests/unit/ctl/test_risk_command.py::test_r12_catalog_read_recovery_requires_a_fresh_native_publication[1-False-True]',
    'logical_values_proved_by_passing_unchanged_assertions': {'exit': 0, 'risk_catalog_reads': 2, 'native_clock_interleavings': [True], 'dry_run': True, 'reservation_id': None, 'ledger_items': [], 'repository_records': []},
    'actual_timestamp_root_id_metadata': 'NOT EXPORTED: stored in pytest assertion context and not emitted by passing case. No fabricated per-read/deadline times.',
    'old_A70_full_load_failure_remains_actual': True,
    'old_exact_cause_proven_or_fixed_by_this_result': False,
    'completed_case_repeat_requested': False,
    'tracked_source_Git_docs_Docker_control_or_network_changes_by_receipt': 0,
}
out = HERE / 'native-observation-1.json'
assert not out.exists()
out.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))

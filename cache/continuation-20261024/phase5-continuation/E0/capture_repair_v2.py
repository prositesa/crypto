import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
wt = root / '.claude/worktrees/codex-p5-e0-guardrails'
archive = root / '.cache/continuation-20261024/linux-archives/P5-E0-048CEF'
out = Path(__file__).resolve().parent / 'repair-v2'
out.mkdir(exist_ok=False)
manifest = json.loads((archive / 'manifest.json').read_bytes())
summary_path = archive / 'source/.cache/linux-gate/P5-E0-FOCUSED/run-0001/summary.json'
summary = json.loads(summary_path.read_bytes())
result_path = archive / 'P5-E0-FOCUSED/result.json'
result = json.loads(result_path.read_bytes())
report = summary['steps']['pytest-B']['report']
assert report['outcomes'] == {'failed': 7, 'passed': 321}
assert not report['skips'] and not report['deselected']
assert result['source_unchanged'] and result['exit'] == 1
assert all(row['kind'] == 'failed' and any('AssertionError' in line for line in row['lines']) for row in report['failures'])
paths = ('pyproject.toml', 'tests/architecture/rules/contracts.py',
         'tests/architecture/rules/exec_static.py', 'tests/architecture/test_import_contracts.py')
pins = {}
for name in paths:
    raw = (wt / name).read_bytes()
    pin = hashlib.sha256(raw).hexdigest()
    assert pin == manifest['files'][name]
    target = out / ('before-' + name.replace('/', '__'))
    target.write_bytes(raw)
    pins[name] = {'sha256': pin, 'snapshot': str(target)}
receipt = {'status': 'BASELINE_321_PASS_7_CALL_ASSERTION_FAIL_NO_MUTANTS',
           'source_head': manifest['head'], 'source_files': len(manifest['files']),
           'source_unchanged': result['source_unchanged'], 'counts': report['outcomes'],
           'failures': report['failures'], 'skips': 0, 'collection_setup_import_errors': 0,
           'native_wrapper_result': {'path': str(result_path), 'sha256': hashlib.sha256(result_path.read_bytes()).hexdigest()},
           'official_gate_summary': {'path': str(summary_path), 'sha256': hashlib.sha256(summary_path.read_bytes()).hexdigest()},
           'raw_log_sha256': result['log_sha256'], 'preimages': pins,
           'cause': '** consumes at least one whole module segment; direct planned source leaves were unmatched, so both real fixtures were incorrectly KEPT.',
           'matching_probe': 'native-048cef/matching-probe.json', 'mutants_run': 0}
path = out / 'baseline-review.json'
path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(path, hashlib.sha256(path.read_bytes()).hexdigest())

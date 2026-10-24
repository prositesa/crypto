"""Seal already completed B6 native evidence; never runs project code or tests."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
OUT = ROOT / 'p6-b6-component/native-a81ed4de70'
ARCHIVE = ROOT / 'linux-archives/P6-B6-COMPONENT'
HEAD = 'a81ed4de72f6f87c98753155eb28b2fe683b29af'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


manifest_path = ARCHIVE / 'manifest.json'
manifest = read(manifest_path)
result = read(OUT / 'result.json')
before = read(OUT / 'source-before.json')
after = read(OUT / 'source-after.json')
assert manifest['head'] == result['head'] == HEAD
assert len(manifest['files']) == 1254
assert before == after == manifest['files']
assert all(sha(ARCHIVE / 'source' / name) == pin for name, pin in after.items())
assert result['exit'] == 0 and result['source_unchanged'] is True
assert result['runner_result']['exit'] == 0
native = ARCHIVE / 'source/.cache/linux-gate/P6-B6-COMPONENT-70/run-0001'
summary_path = native / 'summary.json'
summary = read(summary_path)
report = summary['steps']['pytest-B']['report']
assert summary['verdict'] == 'GREEN'
assert summary['machine'] == 'x86_64' and summary['python'] == '3.14.8'
assert summary['steps']['snapshot']['files'] == 1254
assert summary['steps']['snapshot']['skipped'] == 0
assert report == {'exit_status': 0, 'outcomes': {'passed': 70}, 'deselected': 0, 'failures': [], 'skips': {}}
raw_path = native / 'pytest-B.log'
assert '70 passed in 16.81s' in raw_path.read_text(encoding='utf-8')
selection_path = OUT / 'selection.json'
selection = read(selection_path)
original_plan_path = ROOT / 'p6-b6-component/native-selection.json'
plan = read(original_plan_path)
assert selection['selectors'] == plan['selectors']
assert selection['expected_cases'] == 70
runner_result_path = ARCHIVE / 'P6-B6-COMPONENT-70/result.json'
runner_log_path = ARCHIVE / 'P6-B6-COMPONENT-70/run.log'
assert sha(runner_log_path) == result['runner_result']['log_sha256']
receipt = {
    'status': 'B6_COMPONENT_NATIVE_70_GREEN',
    'head': HEAD, 'source_manifest': str(manifest_path),
    'source_manifest_sha256': sha(manifest_path), 'source_file_count': 1254,
    'all_source_pins_verified_before_after_and_at_seal': True,
    'selection': str(selection_path), 'selection_sha256': sha(selection_path),
    'original_plan_sha256': sha(original_plan_path),
    'result': str(OUT / 'result.json'), 'result_sha256': sha(OUT / 'result.json'),
    'process': str(OUT / 'process.json'), 'process_sha256': sha(OUT / 'process.json'),
    'source_before_sha256': sha(OUT / 'source-before.json'),
    'source_after_sha256': sha(OUT / 'source-after.json'),
    'native_summary': str(summary_path), 'native_summary_sha256': sha(summary_path),
    'native_raw_log': str(raw_path), 'native_raw_log_sha256': sha(raw_path),
    'runner_result_sha256': sha(runner_result_path), 'runner_log_sha256': sha(runner_log_path),
    'actual_outcomes': report, 'actual_pytest_seconds': 16.81,
    'runtime': {'python': summary['python'], 'machine': summary['machine']},
    'archive_binding_note': 'The official archived gate summary reports head=unknown; immutable manifest and launcher pin bind the tested source to the stated commit.',
    'scope': {'new_cases': 63, 'affected_existing_cases': 7, 'distinct_cases': 70,
              'no_wholesale_145_or_97_replay': True, 'no_auto_retry': True},
    'acceptance_limits': ['component only', 'no concrete execution backend', 'no global SlotPool/custody/attestation acceptance',
                          'no Grok tool watcher or S09 acceptance', 'no full B6 or Phase6 acceptance'],
}
target = OUT / 'native-verification.json'
assert not target.exists()
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'receipt': str(target), 'sha256': sha(target),
                  'native_raw_log_sha256': receipt['native_raw_log_sha256'],
                  'source_files_unchanged': 1254, 'passed': 70}))

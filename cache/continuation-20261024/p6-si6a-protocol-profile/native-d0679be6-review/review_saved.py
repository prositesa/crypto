"""Seal independent SI6A component native evidence; no project imports or checks run."""
import hashlib
import json
import re
from pathlib import Path

BASE = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
ARCHIVE = BASE / 'linux-archives/P6-SI6A-PROTOCOL'
SOURCE = ARCHIVE / 'source'
NATIVE = ARCHIVE / 'P6-SI6A-NATIVE'
OUT = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


manifest = load(ARCHIVE / 'manifest.json')
result = load(NATIVE / 'result.json')
selection = load(NATIVE / 'selection.json')
plan = load(BASE / 'p6-si6a-protocol-profile/native-selection.json')
checkpoint = load(BASE / 'p6-si6a-protocol-profile/checkpoint-main-integration/receipt.json')
report_path = SOURCE / '.cache/linux-gate/P6-SI6A-NATIVE/run-0001/summary.json'
report = load(report_path)
assert manifest['head'] == result['head'] == selection['head'] == checkpoint['head'] == 'd0679be6c7c07e69b093812d9c5942d4dffd65ee'
assert len(manifest['files']) == 1356
assert sha(ARCHIVE / 'source.zip') == manifest['archive_sha256'] == 'c8cb5858baff3795c9fb954007aa57c996984d7dca5ae59c5da0eb333fe759b1'
assert result['exit'] == 0 and result['source_unchanged']
assert sha(NATIVE / 'run.log') == result['log_sha256'] == '7b91fdb1e4063fddecda330597a9c5a227b9c8da4cb11e37dc977c02de27a7bd'
command = selection['command']
assert command[:2] == ['C:\\Python314\\python.exe', '-I']
assert Path(command[2]) == SOURCE / 'scripts/linux_gate.py'
assert command[3:10] == ['pytest', '--leg', 'B', '--label', 'P6-SI6A-NATIVE', '--', *plan['selectors'][:1]]
assert command[9:] == plan['selectors']
assert len(plan['selectors']) == 10
assert report['verdict'] == 'GREEN' and report['findings'] == []
assert report['head'] == 'unknown'  # Archive has no .git; only the manifest/wrapper binds its head.
assert report['machine'] == 'x86_64' and report['python'] == '3.14.8'
assert report['steps']['snapshot']['files'] == 1356 and report['steps']['snapshot']['skipped'] == 0
assert report['steps']['snapshot']['exit'] == report['steps']['install']['exit'] == 0
pytest = report['steps']['pytest-B']
assert pytest['exit'] == 0 and pytest['report'] == {
    'exit_status': 0, 'outcomes': {'passed': 149}, 'deselected': 0, 'failures': [], 'skips': {}}
raw = (SOURCE / '.cache/linux-gate/P6-SI6A-NATIVE/run-0001/pytest-B.log').read_text(encoding='utf-8')
assert len(re.findall(r'^149 passed in [0-9.]+s$', raw, re.M)) == 1
native_result = [line.removeprefix('LINUX-GATE-RESULT ') for line in raw.splitlines()
                 if line.startswith('LINUX-GATE-RESULT ')]
assert len(native_result) == 1 and json.loads(native_result[0])['steps'] == report['steps']
for path, digest in manifest['files'].items():
    assert sha(SOURCE / path) == digest, path
for field in ('owned_pins', 'dependencies_preserved'):
    for path, digest in checkpoint[field].items():
        assert manifest['files'][path] == digest
receipt = {
    'status': 'CLOSED', 'issues': [], 'source_head': manifest['head'],
    'manifest': pin(ARCHIVE / 'manifest.json'), 'source_archive_sha256': manifest['archive_sha256'],
    'full_source_inventory_rehashed': 1356, 'owned8_exact_frozen_pins': checkpoint['owned_pins'],
    'prior_dependencies_preserved': checkpoint['dependencies_preserved'],
    'result': pin(NATIVE / 'result.json'), 'selection': pin(NATIVE / 'selection.json'),
    'plan': pin(BASE / 'p6-si6a-protocol-profile/native-selection.json'),
    'outer_raw': pin(NATIVE / 'run.log'), 'native_report': pin(report_path),
    'native_raw': pin(SOURCE / '.cache/linux-gate/P6-SI6A-NATIVE/run-0001/pytest-B.log'),
    'actual': {'passed': 149, 'failed': 0, 'errors': 0, 'skips': 0, 'deselected': 0,
               'machine': 'x86_64', 'python': '3.14.8', 'native_pytest_step_seconds': pytest['seconds']},
    'inner_head': 'unknown, honestly retained; wrapper+manifest bind committed source',
    'static_counts': 'Proposal estimates such as156 never override actual149; no per-pass node ledger or new unique-case breakdown invented from aggregate dots.',
    'boundary': 'Only frozen protocol/profile and selected existing boundary/architecture controls. Not full SI6A/server/IMAGE/attestation/S09/B6/Phase6 acceptance.',
    'new_test_executions_by_auditor': 0, 'replays': 0, 'tracked_edits': 0,
}
destination = OUT / 'review.json'
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': 'CLOSED', 'path': str(destination), 'sha256': sha(destination),
                  'passed': 149, 'source_files': 1356, 'issues': []}))

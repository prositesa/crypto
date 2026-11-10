from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24'
HEAD = '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
assert sys.argv[1:] in [['A'], ['B']], 'One actual completed leg A or B is required'
leg = sys.argv[1]
label = f'PRE-P6-COHERENT-6A24-X86-{leg}'
N = Q / f'affected-{leg}'
actual_outer = N / 'OUTER_RESULT.json'
if not actual_outer.exists():
    print('NOT_TERMINAL; no interpretation, archive, test replay or readiness')
    raise SystemExit(2)
outer = json.loads(actual_outer.read_bytes())
assert outer['head'] == HEAD and outer['label'] == label and outer['all2512_RAW_before_after_exact']
F = R / ('.claude/worktrees/run-p6-coherent-6a24-pg' if leg == 'A' else '.claude/worktrees/run-p6-coherent-6a24-x86b')
source = F / '.cache/linux-gate' / label / 'run-0001'
summary = json.loads((source / 'summary.json').read_bytes())
receipt_path = R / '.cache/integration/receipts' / (label + '.json')
receipt = json.loads(receipt_path.read_bytes())
pg = json.loads((Q / 'RESULT.json').read_bytes())
assert receipt['before']['head'] == receipt['after']['head'] == HEAD
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert type(receipt['scope']) is dict and receipt['scope']['delta'] is False
assert receipt['scope']['required'] == pg['actual_affected_paths']
assert len(receipt['scope']['required']) == 63
assert receipt['exit'] == outer['exit']
assert summary['machine'] == 'x86_64' and summary['python'] == '3.14.8'
step = summary['steps'][f'pytest-{leg}']
report = step['report']
raw_log = source / f'pytest-{leg}.log'
assert raw_log.is_file()
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after == json.loads((Q / 'AFTER.json').read_bytes())
assert before['tracked_files'] == 2512
assert report['exit_status'] == step['exit']
out = N / 'actual-results'
assert not out.exists(), 'An actual archive is immutable; inspect its saved result instead of replaying'
out.mkdir()
items = {path.name: path for path in source.iterdir() if path.is_file()}
items.update({'receipt.json': receipt_path, 'physical_BEFORE.json': N / 'BEFORE.json', 'physical_AFTER.json': N / 'AFTER.json', 'OUTER_RESULT.json': actual_outer, 'OUTER.stdout.log': N / 'OUTER.stdout.log', 'OUTER.stderr.log': N / 'OUTER.stderr.log'})
hashes = {}
for name, path in items.items():
    assert not path.is_symlink()
    target = out / name
    shutil.copyfile(path, target)
    original = path.read_bytes()
    assert target.read_bytes() == original
    hashes[name] = {'bytes': len(original), 'sha256': hashlib.sha256(original).hexdigest()}
actual = {
    'head': HEAD, 'label': label, 'leg': leg, 'scope': 'CURRENT_NORMAL_FULL_TOOL_AFFECTED_63_PATHS; NOT whole final train or full phase',
    'exit': outer['exit'], 'verdict': summary['verdict'], 'identity': receipt['identity'], 'source_all2512_RAW_before_after_exact': True,
    'actual_affected_paths': receipt['scope']['required'], 'machine': summary['machine'], 'python': summary['python'],
    'outcomes': report['outcomes'], 'deselected': report.get('deselected'), 'skips': report.get('skips'), 'skip_ids': report.get('skip_ids'),
    'failures': report.get('failures'), 'seconds': step['seconds'], 'findings': summary.get('findings'), 'actual_artifacts': hashes,
    'not_done': ['Image build/current wheel/native Root roles/device/RouterOS acceptance', 'ONE final current whole train/integrated review/verified merges/release/deploy/full5/6'],
}
result = N / 'ROOT_ACTUAL_RESULT.json'
assert not result.exists()
result.write_text(json.dumps(actual, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': HEAD, 'label': label, 'exit': actual['exit'], 'verdict': actual['verdict'], 'outcomes': actual['outcomes'], 'seconds': actual['seconds'], 'artifact_count': len(hashes), 'result_sha256': hashlib.sha256(result.read_bytes()).hexdigest()}))
raise SystemExit(actual['exit'])

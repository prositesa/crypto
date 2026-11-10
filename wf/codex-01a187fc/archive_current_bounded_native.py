from pathlib import Path
import hashlib
import json
import shutil
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
assert len(sys.argv) == 2
def extended_io(path, root=R / '.cache'):
    raw = str(path)
    if raw.startswith('\\\\?\\'):
        raw = raw[4:]
    normal = Path(raw)
    assert root.is_absolute() and root.is_relative_to(R) and '..' not in root.parts
    assert normal.is_absolute() and normal.is_relative_to(root) and '..' not in normal.parts
    return Path('\\\\?\\' + str(normal)) if sys.platform == 'win32' else normal

N = extended_io(R / sys.argv[1], R / '.cache/p6-full-closure')
start = json.loads((N / 'START.json').read_bytes())
outer = json.loads((N / 'OUTER_RESULT.json').read_bytes())
assert start['head'] == outer['head'] and outer['included_RAW_and_all_metadata_before_after_exact']
assert start['command'][0] == 'router-pytest'
leg = start['command'][2]
assert leg in {'A', 'B'}
label = start['label']
F = Path(start['worktree'])
assert F.is_relative_to(R / '.claude/worktrees')
source = extended_io(F / '.cache/linux-gate' / label / 'run-0001', F / '.cache/linux-gate')
summary = json.loads((source / 'summary.json').read_bytes())
native = json.loads((source / 'router-result.json').read_bytes())
receipt_path = extended_io(R / '.cache/integration/receipts' / (label + '.json'))
receipt = json.loads(receipt_path.read_bytes())
assert receipt['before']['head'] == receipt['after']['head'] == start['head']
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert receipt['exit'] == outer['exit']
assert summary['machine'] == native['machine'] == 'aarch64'
assert summary['python'] == native['python'] == '3.14.8'
assert summary['complete'] is True and native['complete'] is True
assert summary['router']['removed'] is True
assert Path(summary['router']['run']).name == native['router']['run']
assert summary['router']['stale_lock'] == native['router']['stale_lock']
assert summary['router']['swept'] == native['router']['swept']
assert summary['steps'] == native['steps']
assert summary['router']['host'] == 'root@172.31.0.3'
assert summary['policy']['mode'] == 'strict'
step = summary['steps']['pytest-' + leg]
report = step['report']
assert report['exit_status'] == step['exit'] == outer['exit']
assert summary['pack']['skipped'] == 0 and summary['steps']['snapshot']['skipped'] == 0
assert summary['pack']['files'] == summary['steps']['snapshot']['files'] == summary['steps']['tree-' + leg]['files']
assert json.loads((N / 'BEFORE.json').read_bytes()) == json.loads((N / 'AFTER.json').read_bytes())
out = N / 'actual-results'
out = extended_io(out)
assert not out.is_symlink()
out.mkdir(exist_ok=True)
items = {path.name: path for path in source.iterdir() if path.is_file()}
items.update({'receipt.json': receipt_path})
for name in ('START.json', 'BEFORE.json', 'AFTER.json', 'OUTER_RESULT.json', 'OUTER.stdout.log', 'OUTER.stderr.log'):
    items['ROOT_' + name] = N / name
assert {path.name for path in out.iterdir()} <= set(items)
hashes = {}
for name, path in items.items():
    assert not path.is_symlink()
    raw = path.read_bytes()
    target = out / name
    assert not target.is_symlink()
    if target.exists():
        assert target.read_bytes() == raw  # Resume only exact partial archive bytes.
    else:
        shutil.copyfile(path, target)
    assert target.read_bytes() == raw
    hashes[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
result = {'head': start['head'], 'tree': start['tree'], 'label': label, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'identity': receipt['identity'], 'exit': outer['exit'], 'verdict': summary['verdict'], 'outcomes': report['outcomes'], 'deselected': report['deselected'], 'failures': report['failures'], 'skips': report['skips'], 'seconds': step['seconds'], 'machine': summary['machine'], 'python': summary['python'], 'complete': summary['complete'], 'router': summary['router'], 'pack': summary['pack'], 'included_RAW_and_all_metadata_before_after_exact': True, 'protected_physical': start['protected_physical'], 'actual_artifacts': hashes, 'not_done': ['Required final whole gates, integrated acceptance, verified merges, deployment and full phases5/6']}
path = extended_io(N / 'ROOT_ACTUAL_RESULT.json')
assert not path.exists()
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result[key] for key in ('head', 'label', 'exit', 'outcomes', 'deselected', 'seconds', 'pack', 'router')}))
print('RESULT_SHA256', hashlib.sha256(path.read_bytes()).hexdigest())

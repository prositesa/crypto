from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

C = Path(__file__).parent
P = C.parent
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/c85-targets-standalone'
MAIN = '26e25763635393fbf231bfbbd94b194acb3bc5be'
HEAD = '02267e5406657259eaf9013068e9d03b85562768'
assert hashlib.sha256((P / 'DISPATCHER.py').read_bytes()).hexdigest() == 'f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209'
spec = importlib.util.spec_from_file_location('join_safe_metadata', P / 'DISPATCHER.py')
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args])
def save(name, raw):
    path = C / name
    assert not path.exists()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert git('rev-parse', 'refs/remotes/origin/main').decode().strip() == MAIN
before = git('ls-tree', '-r', '-z', 'HEAD')
rows = d.metadata(before)
index = git('ls-files', '--stage', '-z')
assert d.metadata(index, index=True) == rows and len(rows) == 2487
main_rows = d.metadata(git('ls-tree', '-r', '-z', MAIN))
assert len(main_rows) == 2487
assert not git('status', '--porcelain').strip()
save('BEFORE.tree-metadata.bin', before)
save('BEFORE.index-metadata.bin', index)
save('HANDOFF.before.md', (W / 'docs/HANDOFF.md').read_bytes())
operation = subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), 'merge', '--no-commit', '--no-ff', MAIN], capture_output=True)
save('merge.stdout', operation.stdout)
save('merge.stderr', operation.stderr)
assert operation.returncode in (0, 1)
conflicts = git('ls-files', '--unmerged', '-z')
save('UNMERGED.metadata.bin', conflicts)
stages = []
for entry in conflicts.split(b'\0'):
    if not entry:
        continue
    fields, raw_name = entry.split(b'\t', 1)
    mode, oid, stage = fields.decode('ascii').split()
    name = d.safe_name(raw_name.decode('utf-8'))
    assert name == 'docs/HANDOFF.md' and mode == '100644' and oid != d.DENIED
    body = git('cat-file', 'blob', oid)
    save('HANDOFF.stage' + stage + '.md', body)
    stages.append({'name': name, 'stage': int(stage), 'oid': oid})
if stages:
    save('HANDOFF.conflict.md', (W / 'docs/HANDOFF.md').read_bytes())
result = {'status': 'MERGE_PENDING_RECONCILIATION_AND_CLAIM', 'head_before': HEAD,
          'merge_main': MAIN, 'exit': operation.returncode, 'stages': stages,
          'source3_before': {name: rows[name] for name in d.SOURCE3},
          'count_before': len(rows), 'main_count': len(main_rows)}
save('MERGE_PREPARATION.json', (json.dumps(result, indent=2)+'\n').encode('utf-8'))
print(json.dumps(result))

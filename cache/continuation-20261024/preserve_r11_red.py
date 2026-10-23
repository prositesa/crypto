from pathlib import Path
import hashlib
import json
import shutil
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
snapshot = root / '.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/gate-root-P4-R11-r2'
run = snapshot / '.cache/linux-gate/P4-R11/run-0001'
out = root / '.cache/continuation-20261024/r11-original-final-red'
out.mkdir(exist_ok=False)
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert summary['verdict'] == 'RED'
copied = {}
for source in [*run.iterdir(), snapshot / 'gate-run.log']:
    if not source.is_file() or source.suffix not in {'.log', '.json'}:
        continue
    target = out / source.name
    shutil.copyfile(source, target)
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    assert hashlib.sha256(target.read_bytes()).hexdigest() == expected
    copied[source.name] = expected
commit = subprocess.check_output(['git', 'rev-parse', '26e5f6157^{commit}'], cwd=root).decode().strip()
tree = subprocess.check_output(['git', 'ls-tree', '-r', '-z', commit], cwd=root)
missing, mismatched = [], []
count = 0
for entry in tree.split(b'\0'):
    if not entry:
        continue
    metadata, rawname = entry.split(b'\t', 1)
    mode, kind, oid = metadata.split()
    name = rawname.decode('utf-8')
    path = snapshot / name
    if not path.exists():
        missing.append(name)
        continue
    data = path.read_bytes()
    actual = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    if actual != oid.decode():
        mismatched.append(name)
    count += 1
receipt = {'verdict': 'RED', 'summary_head_unknown_resolved_by_blob_audit': commit,
           'tracked_files_checked': count, 'missing': missing, 'mismatched': mismatched,
           'raw_evidence_sha256': copied, 'originals_preserved': str(run),
           'findings': summary['findings'], 'counts': summary['counts'],
           'focused_diagnostic': 'Canonical failed-only Linux legB:2passed; original RED not waived',
           'layout_cause': 'gate-run.log placed in snapshot top-level by previous launcher',
           'loopback_cause': 'unresolved; extra legal public path attempt, isolated test passes'}
(out / 'audit.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: receipt[k] for k in ['verdict','tracked_files_checked','missing','mismatched']}), flush=True)
assert not missing and not mismatched

import datetime
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/p5-native-paper-issuer'
proof_dir = root / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/native-flat-pool-v1/funding-dep-273'
proof_dir.mkdir(exist_ok=True)
ours = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
theirs = '273a420a9cd798df60cdcd9d523bd6e359e9f011'
assert ours == 'e0d40cec9e65e2119eebe2213053d5969fee9855'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=work, text=True)
base = subprocess.check_output(['git', 'merge-base', ours, theirs], cwd=work, text=True).strip()
names = subprocess.check_output(['git', 'diff', '--name-only', base, theirs], cwd=work, text=True).splitlines()
changes = {}
for index, name in enumerate(names):
    data = subprocess.check_output(['git', 'show', f'{theirs}:{name}'], cwd=work)
    (proof_dir / f'supplier{index}').write_bytes(data)
    changes[name] = hashlib.sha256(data).hexdigest()
before = {
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'ours': ours, 'theirs': theirs, 'base': base, 'supplier_bytes': changes,
    'scope': 'ORDINARY_DEVELOPMENT_CANDIDATE_ONLY_NO_NATIVE_AUTHORITY_OR_READY_CREDIT',
    'debt': 'Root37cases UNRUN/healthyI/O38th pending; selected-source currentness successor expected; public ABI stable.',
}
(proof_dir / 'BEFORE.json').write_text(json.dumps(before, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
result = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', theirs], cwd=work, capture_output=True, text=True, encoding='utf-8')
(proof_dir / 'MERGE.log').write_text(result.stdout + result.stderr, encoding='utf-8')
print(result.stdout + result.stderr)
unmerged = subprocess.check_output(['git', 'ls-files', '-u'], cwd=work, text=True)
(proof_dir / 'UNMERGED.txt').write_text(unmerged, encoding='utf-8')
for index, line in enumerate(unmerged.splitlines()):
    metadata, name = line.split('\t', 1)
    stage = metadata.split()[2]
    data = subprocess.check_output(['git', 'show', f':{stage}:{name}'], cwd=work)
    (proof_dir / f'conflict{index}-stage{stage}').write_bytes(data)
print('MERGE_EXIT', result.returncode)
print(unmerged)
if result.returncode not in (0, 1):
    raise SystemExit(result.returncode)

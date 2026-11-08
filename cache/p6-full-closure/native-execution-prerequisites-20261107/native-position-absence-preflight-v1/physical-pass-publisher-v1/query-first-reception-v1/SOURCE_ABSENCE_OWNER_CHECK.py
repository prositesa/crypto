import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).parent
GH = 'C:/Program Files/GitHub CLI/gh.exe'
files = ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/execution/protection.py']

def run(*args):
    return subprocess.check_output(list(args), cwd=ROOT).decode('utf-8').strip()

prs = json.loads(run(GH, 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open', '--limit', '100', '--json', 'number,headRefName,headRefOid'))
branches = {pr['headRefName'] for pr in prs} | {'main'}
rows = []
for block in run('git', 'worktree', 'list', '--porcelain').split('\n\n'):
    record = dict(line.split(' ', 1) for line in block.splitlines() if ' ' in line)
    branch = record.get('branch', '').removeprefix('refs/heads/')
    if branch not in branches:
        continue
    path = record['worktree']
    present = [name for name in files if (Path(path) / name).is_file()]
    status = run('git', '-C', path, 'status', '--porcelain=v1', '--', *present) if present else ''
    assert not status, (path, status)
    rows.append({'worktree': path, 'branch': branch, 'head': record['HEAD'], 'target_files_present': present, 'target_files_absent': sorted(set(files) - set(present)), 'target_files_dirty': status})
data = {'grade': 'BEFORE_SOURCE_WRITE_CURRENT_OPEN_BRANCH_TARGET_WRITER_INVENTORY', 'root_scope': 'ExplicitRoot592863source/newwholeabsence test release; no ownership inferred from clean inherited diffs.', 'open_prs': prs, 'registered_open_branch_trees_and_main': rows, 'targets': files, 'all_target_files_clean': True, 'new_test_path_absent': not (ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/tests/unit/service/test_native_recon_absence_receiver.py').exists(), 'source_claim': 'dbd674c91'}
path = Q.parent / 'SOURCE_ABSENCE_OWNER_CURRENT.json'
path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
print(len(prs), len(rows), hashlib.sha256(path.read_bytes()).hexdigest())

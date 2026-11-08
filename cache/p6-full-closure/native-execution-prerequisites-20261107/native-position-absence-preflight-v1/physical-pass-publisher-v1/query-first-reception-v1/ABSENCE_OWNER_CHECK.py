import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).parent
GH = 'C:/Program Files/GitHub CLI/gh.exe'
FILE = 'src/trader/store/repos/execution.py'

def run(*args):
    return subprocess.check_output(list(args), cwd=ROOT).decode('utf-8').strip()

def node_hash(source):
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'IntentRepository')
    node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'position_absence_pending')
    return hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()

prs = json.loads(run(GH, 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open', '--limit', '100', '--json', 'number,headRefName,headRefOid'))
rows = []
for pr in prs:
    assert run('git', 'cat-file', '-t', pr['headRefOid']) == 'commit'
    if not run('git', 'ls-tree', '--name-only', pr['headRefOid'], '--', FILE):
        pin = 'FILE_ABSENT_IN_ACTUAL_COMMIT'
    else:
        source = run('git', 'show', f"{pr['headRefOid']}:{FILE}")
        try:
            pin = node_hash(source)
        except StopIteration:
            pin = 'NODE_ABSENT'
    rows.append({**pr, 'target_node_ast_sha256': pin})
trees = []
branches = {pr['headRefName'] for pr in prs} | {'main'}
for block in run('git', 'worktree', 'list', '--porcelain').split('\n\n'):
    record = dict(line.split(' ', 1) for line in block.splitlines() if ' ' in line)
    branch = record.get('branch', '').removeprefix('refs/heads/')
    if branch not in branches:
        continue
    path = record['worktree']
    status = run('git', '-C', path, 'status', '--porcelain=v1', '--', FILE)
    trees.append({'worktree': path, 'branch': branch, 'head': record['HEAD'], 'target_file_dirty': status})
assert not any(tree['target_file_dirty'] for tree in trees), trees
data = {'grade': 'READONLY_OPEN_PR_AND_REGISTERED_TARGET_DIRTY_INVENTORY_NOT_OWNER_GRANT', 'target': FILE + '::IntentRepository.position_absence_pending', 'open_prs': rows, 'registered_open_branch_trees_and_main': trees, 'unreadable_or_missing_git_objects': [], 'active_writer_qualification': 'No dirty target file in inventoried registered current open-PR branches/main. Root canonical explicit node lease remains the authority; inherited source diffs do not grant a concurrent writer.', 'no_code_or_branch_mutations': True}
path = Q / 'ABSENCE_OWNER_CURRENT.json'
path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
print(len(rows), len(trees), hashlib.sha256(path.read_bytes()).hexdigest())

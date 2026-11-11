from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/elapsed-wait-proposal-v1'
X = Path('\\\\?\\' + str(N))
HEAD = '3a8771be7fa963469f81c6db77ff1698cd00fc8e'
BASE = 'a1192b1d8364f3e8b42bc551f5a9e80c85705950'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
raw = (X / 'ELAPSED_WAIT_FROZEN.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'd10e8c73501cf0ef8a2207a3ffe8ba6e71d04f781c2d146d388e9cec7c3c1113'
packet = json.loads(raw)
assert packet['head'] == HEAD
names = git('diff', '--name-only', BASE, HEAD).decode().splitlines()
assert set(names) == {'scripts/sync_state.py', 'tests/unit/scaffold/test_sync_state.py', 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'}
old = ast.parse(git('show', BASE + ':scripts/sync_state.py').decode('utf-8'))
new = ast.parse(git('show', HEAD + ':scripts/sync_state.py').decode('utf-8'))
old_defs = {n.name: n for n in old.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_defs = {n.name: n for n in new.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
changed = {k for k in old_defs if ast.dump(old_defs[k]) != ast.dump(new_defs[k])}
assert changed == {'acquire_lock', 'pid_alive', 'holder_alive'}
assert old_defs.keys() == new_defs.keys()
fixed = []
for node in new.body:
    if isinstance(node, ast.Import) and ast.unparse(node) == 'import math':
        continue
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == 'LOCK_PROBE_TIMEOUT_S':
        assert ast.literal_eval(node.value) == 5.0
        continue
    fixed.append(old_defs[node.name] if isinstance(node, ast.FunctionDef) and node.name in changed else node)
assert ast.dump(ast.Module(body=fixed, type_ignores=[])) == ast.dump(old)
test_path = 'tests/unit/scaffold/test_sync_state.py'
old_test = ast.parse(git('show', BASE + ':' + test_path).decode('utf-8'))
new_test = ast.parse(git('show', HEAD + ':' + test_path).decode('utf-8'))
assert [ast.dump(n) for n in new_test.body[:len(old_test.body)]] == [ast.dump(n) for n in old_test.body]
functions = [n for n in new_test.body[len(old_test.body):] if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
cases = 0
for fn in functions:
    count = 1
    for decorator in fn.decorator_list:
        assert isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == 'pytest.mark.parametrize'
        assert ast.literal_eval(decorator.args[0]) != 'request'
        assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
        count *= len(decorator.args[1].elts)
    cases += count
assert len(functions) == 8 and cases == 20
selectors = json.loads((X / 'static3-final/new20_selectors.json').read_bytes())
assert selectors == [test_path + '::' + fn.name for fn in functions]
record = {
    'status': 'CLOSED0_SOURCE_ONLY', 'reviewer': 'Root, nonauthor of source and new controls',
    'reviewed_utc': datetime.now(timezone.utc).isoformat(), 'head': HEAD, 'tree': packet['tree'],
    'frozen_packet_sha256': hashlib.sha256(raw).hexdigest(), 'whole_source_inverse': 'Only three named function bodies/signatures, math import and5s constant; all other AST exact',
    'changed_functions': sorted(changed), 'whole_old_test_AST_prefix_held': True, 'new_test_functions': 8, 'new_literal_cases': cases,
    'findings': [],
    'assessed': ['Timer/Event counts elapsed polling interval without host clock reads; explicit final-probe and local-I/O/scheduling overrun is honest, not hard deadline or FIFO', 'Windows probe forwards original runner timeout5s; runner maps TimeoutExpired/OSError to nonzero Done and pid_alive treats unknown as alive', 'Spent check before liveness and after its return prevents final expired absence answer from triggering stale takeover', 'Successful exclusive original create returns token; original token-checked release, stale safeguards, deploy/watch/copy/rollback code unchanged', 'Zero wait creates no Timer and retains immediate and bounded original stale attempts', 'Finally cancels owned Timer and joins after successful start on tested success/create-error/busy paths; no process manipulation', 'New fake-expiration controls test before/during/poll stages; real Timer object lifecycle measured with cancellation/join assertions, no claim of a wall-clock performance benchmark'],
    'not_claimed': ['Tests executed', 'FIFO/fair handoff guarantee', 'Live owner stale or stuck', 'Actual deployment permission or transfer', 'Final gate or phase acceptance'],
}
out = X / 'ROOT_ELAPSED_WAIT_SOURCE_REVIEW.json'
assert not out.exists()
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'review_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'status': record['status'], 'cases': cases}))

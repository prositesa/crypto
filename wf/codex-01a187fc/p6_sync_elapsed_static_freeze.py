from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-test-deploy-manifest'
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/elapsed-wait-proposal-v1'
X = Path('\\\\?\\' + str(N))
O = X / sys.argv[1]
assert not O.exists()
O.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
files = ['scripts/sync_state.py', 'tests/unit/scaffold/test_sync_state.py']
before = {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in files}
commands = [
    [str(R / '.venv/Scripts/ruff.exe'), 'check', *files],
    [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *files],
    [str(R / '.venv/Scripts/python.exe'), '-m', 'mypy', *files],
]
results = []
for number, argv in enumerate(commands):
    done = subprocess.run(argv, cwd=W, env=env, capture_output=True, check=False)
    (O / f'{number}.stdout.log').write_bytes(done.stdout)
    (O / f'{number}.stderr.log').write_bytes(done.stderr)
    results.append({'argv': argv, 'exit': done.returncode, 'stdout_sha256': hashlib.sha256(done.stdout).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr).hexdigest()})
    print(number, done.returncode, done.stdout.decode('utf-8', 'replace').strip(), done.stderr.decode('utf-8', 'replace').strip())
after = {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in files}
assert before == after
record = {'status': 'STATIC_GREEN' if all(item['exit'] == 0 for item in results) else 'STATIC_REFUSED', 'commands': results, 'source_before': before, 'source_after': after, 'runtime_tests': 'UNRUN'}
out = O / 'RESULT.json'
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
assert all(item['exit'] == 0 for item in results)

def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout
base = 'a1192b1d8364f3e8b42bc551f5a9e80c85705950'
old_source = ast.parse(git('show', base + ':' + files[0]).decode('utf-8'))
new_source = ast.parse((W / files[0]).read_text(encoding='utf-8'))
types = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
old = {node.name: ast.dump(node, include_attributes=False) for node in old_source.body if isinstance(node, types)}
new = {node.name: ast.dump(node, include_attributes=False) for node in new_source.body if isinstance(node, types)}
changed = sorted(name for name in old if old[name] != new[name])
assert changed == ['acquire_lock', 'holder_alive', 'pid_alive']
assert set(old) == set(new)
old_nodes = {node.name: node for node in old_source.body if isinstance(node, types)}
inverse = ast.parse((W / files[0]).read_text(encoding='utf-8'))
inverse.body = [old_nodes[node.name] if isinstance(node, types) and node.name in changed else node for node in inverse.body]
inverse.body = [node for node in inverse.body if not (isinstance(node, ast.Import) and len(node.names) == 1 and node.names[0].name == 'math') and not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == 'LOCK_PROBE_TIMEOUT_S')]
assert ast.dump(inverse, include_attributes=False) == ast.dump(old_source, include_attributes=False)
old_test_raw = git('show', base + ':' + files[1])
new_test_raw = (W / files[1]).read_bytes()
old_test = ast.parse(old_test_raw.decode('utf-8'))
new_test = ast.parse(new_test_raw.decode('utf-8'))
assert [ast.dump(node, include_attributes=False) for node in old_test.body] == [ast.dump(node, include_attributes=False) for node in new_test.body[:len(old_test.body)]]
added = new_test.body[len(old_test.body):]
selectors = []
case_count = 0
for node in added:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith('test_'):
        continue
    cases = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            literal = ast.literal_eval(dec.args[0])
            names = [p.strip() for p in literal.split(',')] if isinstance(literal, str) else list(literal)
            assert 'request' not in names
            assert isinstance(dec.args[1], (ast.List, ast.Tuple))
            cases *= len(dec.args[1].elts)
    case_count += cases
    selectors.append(files[1] + '::' + node.name)
assert len(selectors) == 8 and case_count == 20
index = git('ls-files', '-s', '-z').split(b'\0')
entries = [item for item in index if item]
protected = b'deploy/router/bootstrap.toml'
assert not any(item.partition(b'\t')[2] == protected for item in entries)
evidence = {'status': 'SOURCE_ONLY_NO_RUNTIME_CLAIM', 'base': base, 'three_modified_definitions': changed, 'other_top_level_definitions_AST_held': len(old) - len(changed), 'source_whole_module_declared_inverse_exact': True, 'original_test_whole_prefix_AST_held': len(old_test.body), 'new_test_functions': len(selectors), 'new_declared_cases': case_count, 'selectors': selectors, 'source_sha256': after, 'static_result_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'git_metadata_count': len(entries), 'protected_name': 'ABSENT; no physical target accessed', 'not_claimed': ['Runtime tests', 'Authoritative pre-gate/affected/native acceptance', 'Fairness/FIFO', 'Hard deadline', 'Actual lock or deployment']}
(O / 'SOURCE_INVERSE.json').write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
(O / 'new20_selectors.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
print('STATIC_SHA', hashlib.sha256(out.read_bytes()).hexdigest())
print('INVERSE_SHA', hashlib.sha256((O / 'SOURCE_INVERSE.json').read_bytes()).hexdigest())

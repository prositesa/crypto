from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1'
X = Path('\\\\?\\' + str(N))
HEAD = 'e872efb497431c7f4799a969863b6d7f1c9c26ec'
BASE = 'c4603ed35745d91ce6e0518071108dc5cbd63fe0'
TEST = 'tests/contract/transport/test_lifecycle.py'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
raw = (X / 'ANYIO_WINNER_FROZEN.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '7374d2597728409c9b9cfaba6d990c361b85479967e790f029bdde560f0b83cf'
packet = json.loads(raw)
assert packet['head'] == HEAD and packet['cases'] == 2
assert set(git('diff', '--name-only', BASE, HEAD).decode().splitlines()) == {TEST, 'AGENTS.md', 'docs/HANDOFF.md'}
before = ast.parse(git('show', BASE + ':' + TEST).decode('utf-8'))
after = ast.parse(git('show', HEAD + ':' + TEST).decode('utf-8'))
old = {node.name: ast.dump(node, include_attributes=False) for node in before.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new = {node.name: ast.dump(node, include_attributes=False) for node in after.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert all(new[name] == value for name, value in old.items())
assert set(new) - set(old) == {'_anyio_winning_connection_case', 'test_anyio_winning_connection_is_closed_if_outer_scope_cancels_before_handoff'}
assert git('rev-parse', BASE + ':src/trader/adapters/base/transport/httpx2_transport.py') == git('rev-parse', HEAD + ':src/trader/adapters/base/transport/httpx2_transport.py')
entries = [item for item in git('ls-tree', '-r', '-z', HEAD).split(b'\0') if item]
assert len(entries) == 2564
record = {'head': HEAD, 'tree': packet['tree'], 'status': 'ROOT_AUTHORED_DIAGNOSTIC_SOURCE_PREFLIGHT_ONLY', 'independent_review': 'Not claimed: Root authored initial helper and UID repaired it; integrated batch debt retained', 'old_named_nodes_AST_held': len(old), 'product_and_dependency_pins': 'Whole Git blobs held; no library/venv/vendor/runtime mutation', 'scope': 'First actual new2 baseline of original TCP winner outer cancellation plus noncancelled positive', 'oracles_reviewed': ['Original backend TCP called exactly once before outer cancellation; no fake winning socket', 'Exact closed-resource probe and real peer EOF both observed before assertion/corrective cleanup', 'Corrective owned handle closure cannot donate pre-cleanup closure; real TIMEOUT not retroactive EOF', 'Original exception preserved as group member if owned cleanup also fails', 'Shared original functional bounds, old4 controls and deadline-only limits held'], 'upstream_reference': 'https://github.com/agronholm/anyio/pull/1367', 'not_claimed': ['AnyIO causal baseline result', 'Historical PAPER cause', 'Product fix/dependency release authority', 'Whole phase/gate/merge/deploy acceptance']}
out = X / 'ROOT_OWNED_DIAGNOSTIC_PREFLIGHT.json'
assert not out.exists()
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
selectors = X / 'new2_baseline_selectors.json'
assert not selectors.exists()
selectors.write_text(json.dumps([packet['selector']], indent=2) + '\n', encoding='utf-8')
print('PREFLIGHT_SHA', hashlib.sha256(out.read_bytes()).hexdigest())
print('COUNT', len(entries))
print('N_REL', N.relative_to(R).as_posix())

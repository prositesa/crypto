from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
BASE = '0b1a013b15abcbab86fab934298e8e80628740ea'
HEAD = 'd1b51a108fbb8ebe8db69961a63ce69531cfe8a0'
TEST = 'tests/unit/deploy/test_brain_worker_parent_death.py'
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/worker-parent-death-current-input-v1/source-current-v1/outer-runner-remedy-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
raw = (P / 'FROZEN_SOURCE_PACKET.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'f6cd3dc1d9cc6402baaccdcc3ace09b73c3e9097a40bb7dfae31608438b49f81'
packet = json.loads(raw)
assert packet['head'] == HEAD
assert set(git('diff', '--name-only', BASE, HEAD).decode().splitlines()) == {'AGENTS.md', 'docs/HANDOFF.md', TEST}
old = ast.parse(git('show', BASE + ':' + TEST).decode('utf-8'))
new = ast.parse(git('show', HEAD + ':' + TEST).decode('utf-8'))
function = 'test_native_worker_parent_death_guard_in_isolated_coordinator'
a = next(item for item in old.body if isinstance(item, ast.FunctionDef) and item.name == function)
b = next(item for item in new.body if isinstance(item, ast.FunctionDef) and item.name == function)
old_call, new_call = a.body[0].value, b.body[0].value
assert isinstance(old_call, ast.Call) and isinstance(new_call, ast.Call)
assert ast.unparse(old_call.func) == 'subprocess.run' and ast.unparse(new_call.func) == 'run_bounded'
assert ast.dump(ast.List(elts=old_call.args, ctx=ast.Load())) == ast.dump(ast.List(elts=new_call.args, ctx=ast.Load()))
assert {item.arg: ast.unparse(item.value) for item in new_call.keywords} == {'cwd': 'Path.cwd()', 'env': 'dict(os.environ)', 'timeout_s': '15'}
a.body[0].value = new_call
imports = [item for item in old.body if isinstance(item, ast.Import) and ast.unparse(item) == 'import subprocess']
assert len(imports) == 1
old.body.remove(imports[0])
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
for name in ('deploy/router/brain_spawn_helper.py', 'scripts/linux_gate.py', 'tests/unit/scaffold/test_hypothesis.py'):
    assert git('rev-parse', BASE + ':' + name) == git('rev-parse', HEAD + ':' + name)
review = {'head': HEAD, 'base': BASE, 'reviewer': 'Root nonauthor SAME finding', 'status': 'CLOSED0_SOURCE_ONLY', 'finding': 'Canonical pre-gate lesson6 old captured-pipe subprocess.run', 'original_RED_result_sha256': '17b11e094ffcd13218ca5549bb22740a9f4ee09d0f2aa4f34d564ff84722af88', 'whole_test_module_AST_inverse': 'Only exact original outer call -> existing own-session run_bounded plus unused subprocess import; all other code exact', 'assertions_and_argv': 'All original argv/assertions/return/markers/3-8-15 bounds and new6 controls held', 'cwd_env': 'Explicit Path.cwd and dict(os.environ) retain original inherited semantics without dumping them', 'shared_producer_inputs': 'Production helper and actual bounded runner whole Git blobs unchanged', 'runtime': 'All10 current UNRUN; new default PG required before current actual full affected x86 and router10', 'limits': ['Old source/RED retained', 'No new runner/signal/deadline waiver/production role grant', 'Broader proc-loss/providers/outer-timeout/full phase/final gates/review/merge/deploy still OPEN']}
target = P / 'ROOT_OUTER_RUNNER_FIXED_SOURCE_REVIEW.json'
assert not target.exists()
target.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
print('REVIEW_SHA', hashlib.sha256(target.read_bytes()).hexdigest())
(P / 'whole_declared10.json').write_text(json.dumps([TEST], indent=2) + '\n', encoding='utf-8')

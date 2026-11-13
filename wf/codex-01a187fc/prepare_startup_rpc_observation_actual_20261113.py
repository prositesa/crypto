"""Freeze exact committed observation input and the original failed whole function2."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-rpc-observation-qualification-v1'
H = '7ec158321c7a5d96eea2d5c55246182999484eff'
T = 'a1714e64c2e5a03d0527f17cebfb192ec36901f6'
NAME = 'tests/safebox/attestd/test_current_status_native_execution.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
sourcepath = B / 'root-homes-pin-repair-v1/rpc-observation-source-commit-v1/RESULT.json'
assert sha(sourcepath.read_bytes()) == '60985f374eda95929af201539eeb3c06c2f5000ae49fde9544981b96eb7270b1'
source = json.loads(sourcepath.read_bytes())
assert source['head'] == H and source['tree'] == T and source['remote_verified']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
assert git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', 'HEAD^{tree}').decode().strip() == T
assert not git('status', '--porcelain').strip()
assert len(source['source_pins']) == 33
assert all(sha((W / name).read_bytes()) == value for name, value in source['source_pins'].items())
raw = git('show', H + ':' + NAME)
assert sha(raw) == source['source_pins'][NAME] == '1ec76fa014308d637ef881fa93338b68d10a943514ba1dc4916d2ba717cd8e33'
assert sha(git('show', H + ':docs/spec/readme-answers.md')) == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
tree = ast.parse(raw.decode('utf-8'))
function_name = 'test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup'
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function_name]
assert len(functions) == 1 and len(functions[0].decorator_list) == 1
decorator = functions[0].decorator_list[0]
assert isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize'
assert not decorator.keywords and len(decorator.args) == 2
assert ast.literal_eval(decorator.args[0]) == 'native_failure'
assert ast.literal_eval(decorator.args[1]) == ['open-eof', 'failed-cleanup']
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        names = ast.literal_eval(node.args[0])
        assert 'request' not in ([value.strip() for value in names.split(',')] if isinstance(names, str) else names)
assert not E.exists()
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps([NAME + '::' + function_name], indent=2) + '\n', encoding='utf-8')
preflight = {'head': H, 'tree': T, 'source_pins': source['source_pins'], 'source_receipt_sha256': sha(sourcepath.read_bytes()),
             'literal_AST_validated': True, 'native_failure_literal_values': ['open-eof', 'failed-cleanup'],
             'literal_functions': 1, 'literal_cases': 2, 'reserved_request_absent': True,
             'scope': 'PREPARATION_ONLY_ORIGINAL_FAILED2_OBSERVATION_NO_CURE_OR_RUNTIME_ACCEPTANCE'}
(E / 'PREFLIGHT.json').write_text(json.dumps(preflight, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()), 'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()), 'head': H, 'tree': T}))

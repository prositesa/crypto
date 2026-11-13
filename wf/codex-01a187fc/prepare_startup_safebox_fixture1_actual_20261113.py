"""Prepare only the released new-pipe1 and conditional old-cleanup2 measurements."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-safebox-fixture1-qualification-v1'
H = '18f2dac9a02eee6bcc06a2bed3a87cc60b1a0d4a'
T = '8b32c13dd6f25333f90b6a126d00be866b260e30'
N = 'tests/safebox/attestd/test_current_status_native_execution.py'
NSHA = 'df3aaae28884f397fd7dd30848e0ddf1792303b35036d7731f7ad6d366a597cd'
SOURCE = B / 'root-homes-pin-repair-v1/safebox-fixture1-source-commit-v1/RESULT.json'
SSHA = 'cb67aed6eb8e17c1601eb119ba4467356b58af7f0a29a71f9d8166cae2aef919'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

assert not E.exists()
assert sha(SOURCE.read_bytes()) == SSHA
source = json.loads(SOURCE.read_bytes())
assert source['head'] == H and source['tree'] == T and source['remote_verified']
assert git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', 'HEAD^{tree}').decode().strip() == T
assert not git('status', '--porcelain').strip()
names = [row.split(b'\t', 1)[1].decode('utf-8') for row in git('ls-tree', '-r', '-z', H).split(b'\0') if row]
assert len(names) == 2513 and 'deploy/router/bootstrap.toml' not in names
assert len(source['source_pins']) == 33
for name, expected in source['source_pins'].items():
    assert name != 'deploy/router/bootstrap.toml' and sha((W / name).read_bytes()) == expected, name
raw = git('show', H + ':' + N)
assert sha(raw) == NSHA and raw == (W / N).read_bytes()
tree = ast.parse(raw.decode('utf-8'))
new = 'test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader'
old = 'test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup'
functions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert new in functions and old in functions
assert not functions[new].decorator_list
decorators = functions[old].decorator_list
assert len(decorators) == 1 and isinstance(decorators[0], ast.Call)
call = decorators[0]
assert isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize'
assert not call.keywords and len(call.args) == 2
assert ast.literal_eval(call.args[0]) == 'native_failure'
assert ast.literal_eval(call.args[1]) == ['open-eof', 'failed-cleanup']
for call in ast.walk(tree):
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize':
        assert call.args
        names_arg = ast.literal_eval(call.args[0])
        literal_names = [v.strip() for v in names_arg.split(',')] if isinstance(names_arg, str) else list(names_arg)
        assert 'request' not in literal_names
tools = {
    'run_p6_actual_source_counts_2511_2513_20261113.py': '04a8bb25014b4488f758c2d4a576842db2b449f26f5ba561ff3d08a19d72ae3e',
    'run_image_failed2_bounded_20261113.py': '4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2',
    'archive_current_bounded_x86.py': 'da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c',
}
for name, expected in tools.items():
    assert sha((R / '_wf/codex-01a187fc' / name).read_bytes()) == expected, name
E.mkdir()
for leaf, function in [('newpipe1', new), ('unconfirmed2', old)]:
    folder = E / leaf
    folder.mkdir()
    (folder / 'SELECTORS.json').write_text(json.dumps([N + '::' + function], indent=2) + '\n', encoding='utf-8')
result = {'head': H, 'tree': T, 'source_receipt_sha256': SSHA, 'source_pins': source['source_pins'],
          'file': N, 'file_sha256': NSHA, 'frozen_source_AST_validated': True,
          'new_plain_selector_cases': 1, 'conditional_old_whole_function_cases': 2,
          'native_failure_literal_values': ['open-eof', 'failed-cleanup'], 'reserved_request_absent': True,
          'tools': tools, 'scope': 'PREPARATION_ONLY_NO_RUNTIME_OR_PHASE_ACCEPTANCE'}
(E / 'PREPARATION.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': H, 'tree': T, 'preparation_sha256': sha((E / 'PREPARATION.json').read_bytes()), 'cases': [1, 2]}))

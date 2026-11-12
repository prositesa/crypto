import ast
import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p56-gate-failure-progress'
E = R / '.cache/p6-full-closure/gate-failure-progress-v1'
BASE = 'ea90c971733ac2ef1bbdb072aabb7d82b180c3c4'
PROTECTED = 'deploy/router/bootstrap.toml'
FILES = ('scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate.py')
DOCS = {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')


def git(*args):
    return subprocess.run(
        ['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=ENV,
        capture_output=True, check=True,
    ).stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def key(node):
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return node.name
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return ''


def dump(node):
    return ast.dump(node, include_attributes=False)


old = {}
new = {}
inputs = {}
for name in FILES:
    assert name != PROTECTED
    before = git('show', BASE + ':' + name)
    after = (W / name).read_bytes()
    old[name] = ast.parse(before.decode('utf-8'), filename=name)
    new[name] = ast.parse(after.decode('utf-8'), filename=name)
    compile(after.decode('utf-8'), name, 'exec', dont_inherit=True)
    inputs[name] = {'base_sha256': digest(before), 'current_sha256': digest(after)}

name = FILES[0]
inverse = copy.deepcopy(new[name])
added = {'_CaptureManager', '_PluginManager', '_failure_progress', 'FAILURE_PROGRESS_MARKER'}
inverse.body = [n for n in inverse.body if key(n) not in added and not (
    isinstance(n, ast.ImportFrom) and n.module == 'contextlib'
)]
originals = {key(n): n for n in old[name].body if key(n)}
for node in inverse.body:
    if key(node) in {'_PluginState', 'pytest_configure'}:
        node.body = node.body[:len(originals[key(node)].body)]
    elif key(node) == '_Config':
        node.body = [n for n in node.body if key(n) != 'pluginmanager']
    elif key(node) in {'pytest_collectreport', 'pytest_runtest_logreport'}:
        branch = node.body[-1]
        assert isinstance(branch, ast.If)
        assert len(branch.body) == 3
        branch.body = branch.body[1:-1]
assert dump(inverse) == dump(old[name]), 'script whole-module inverse changed'
assert dump(next(n for n in new[name].body if key(n) == 'PytestRecorder')) == dump(
    originals['PytestRecorder']
)

name = FILES[1]
inverse = copy.deepcopy(new[name])
added_tests = {
    '_failure_progress_rows', 'ABORT_AFTER_FAILURE', '_progress_session',
    'test_failure_progress_survives_abort_before_sessionfinish',
    'test_failure_progress_is_silent_for_pass_or_disabled_plugin',
}
inverse.body = [n for n in inverse.body if key(n) not in added_tests and not (
    isinstance(n, ast.ImportFrom) and n.module == 'tests.unit.scaffold.test_hypothesis'
)]
for node in inverse.body:
    if key(node) == 'test_the_plugin_reports_a_real_nested_session':
        assert isinstance(node.body[-1], ast.Assert)
        assert dump(node.body[-1].test) == dump(ast.parse(
            '_failure_progress_rows(done.stdout) == document["failures"]', mode='eval'
        ).body)
        node.body.pop()
assert dump(inverse) == dump(old[name]), 'test whole-module inverse changed'
for node in ast.walk(new[name]):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant):
            assert 'request' not in str(node.args[0].value).replace(' ', '').split(',')
fixture = next(n for n in new[name].body if key(n) == 'ABORT_AFTER_FAILURE')
fixture_text = ast.literal_eval(fixture.value)
compile(fixture_text, 'ABORT_AFTER_FAILURE', 'exec', dont_inherit=True)

names = set(git('diff', '--name-only', BASE, '--', '.', ':(exclude)' + PROTECTED).decode('utf-8').splitlines())
assert names == set(FILES) | DOCS, names
tree = git('ls-tree', '-r', '-z', 'HEAD')
rows = [row.split(b'\t', 1) for row in tree.split(b'\0') if row]
protected_rows = [head.decode('utf-8') for head, name in rows if name.decode('utf-8') == PROTECTED]
assert not protected_rows
held_paths = ('tests/unit/scaffold/test_hypothesis.py', 'pyproject.toml')
held = {}
for name in held_paths:
    assert name != PROTECTED
    actual = (W / name).read_bytes()
    assert actual == git('show', BASE + ':' + name)
    held[name] = digest(actual)
static = {}
for tool in ('ruff', 'format', 'mypy'):
    receipt = E / ('PREP_R2_' + tool + '.json')
    data = json.loads(receipt.read_text(encoding='utf-8'))
    assert data['exit'] == 0
    assert data['inputs'] == {p: v['current_sha256'] for p, v in inputs.items()}
    static[receipt.name] = digest(receipt.read_bytes())

selectors = {
    'tests/unit/scaffold/test_linux_gate.py::test_failure_progress_survives_abort_before_sessionfinish': 4,
    'tests/unit/scaffold/test_linux_gate.py::test_failure_progress_is_silent_for_pass_or_disabled_plugin': 2,
    'tests/unit/scaffold/test_linux_gate.py::test_the_plugin_reports_a_real_nested_session': 1,
}
literal_functions = {key(n) for n in new[FILES[1]].body if isinstance(n, ast.FunctionDef)}
for selector in selectors:
    assert selector.rsplit('::', 1)[1] in literal_functions
proof = {
    'base': BASE, 'current_head': git('rev-parse', 'HEAD').decode('ascii').strip(),
    'inputs': inputs, 'changed_names': sorted(names),
    'whole_script_inverse': 'PASS: only declared plugin output/context additions',
    'whole_test_inverse': 'PASS: only declared new controls/import and one final-row equality',
    'recorder_class_and_document': 'EXACT original AST',
    'held': held, 'tracked_count': len(rows), 'protected_name': {'metadata_rows': protected_rows, 'physical_access': False},
    'static': static, 'literal_selectors': selectors, 'new_cases': 6, 'strengthened_cases': 1,
    'all_runtime': 'UNRUN', 'final_report_verdict_timeout_flags_cleanup_receipt_locks': 'UNCHANGED',
    'capture_contract': 'Original configure-time stdout retained; only emission inside original capturemanager.global_and_fixture_disabled; fallback nullcontext only when capture plugin is absent.',
    'causal_control': 'Original pytest report hooks under active fd/sys capture; after hook, require capture restored; exact original report-derived bounded oracle; os._exit(79) before sessionfinish and normal flush; assert progress identity and no final report/result.',
}
(E / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'proof_sha256': digest((E / 'SOURCE_PROOF.json').read_bytes()), 'inputs': inputs, 'new_cases': 6, 'strengthened_cases': 1, 'runtime': 'UNRUN'}))

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
ABSENCE = 'tests/unit/service/test_native_recon_absence_receiver.py'
SYSTEM = 'tests/unit/service/test_native_system_query_receiver.py'


def shape(text: str) -> str:
    return ast.dump(ast.parse(text), include_attributes=False)


def once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:100], text.count(old))
    return text.replace(old, new, 1)


def original(path: str) -> str:
    return subprocess.check_output(
        ['git', 'show', 'd5f304aca:' + path], cwd=ROOT
    ).decode('utf-8')


before_absence = (Q / 'ABSENCE_RECEIVER_BEFORE_PREOPENED.py').read_text(encoding='utf-8')
assert shape(before_absence) == shape(original(ABSENCE))
current_absence = (ROOT / ABSENCE).read_text(encoding='utf-8')
inverse = once(current_absence, 'from contextlib import contextmanager, nullcontext',
               'from contextlib import contextmanager')
inverse = once(inverse, '    from tests.unit.risk.test_engine_evaluate import World\n', '')
data = '''@dataclass(frozen=True)
class _ReceiverStoreData:
    """Test DATA only; the contained actual Store still proves every owner itself."""

    runtime: ExecutionStoreRuntime
    world: World


'''
inverse = once(inverse, data, '')
inverse = once(inverse, '''    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    preopened: tuple[ExecutionStoreRuntime, World] | None = None,
''', '    tmp_path: Path, monkeypatch: pytest.MonkeyPatch\n')
inverse = once(inverse, '''    if preopened is None:
        directory.mkdir(mode=0o700)
    opened = (
        handoff_rig(directory) if preopened is None else nullcontext(_ReceiverStoreData(*preopened))
    )
    with opened as current:
''', '''    directory.mkdir(mode=0o700)
    with handoff_rig(directory) as current:
''')
assert shape(inverse) == shape(before_absence), 'whole original receiver inverse'

before_system = original(SYSTEM)
current_system = (ROOT / SYSTEM).read_text(encoding='utf-8')
before_ast = ast.parse(before_system)
current_ast = ast.parse(current_system)
old_tests = [n for n in before_ast.body if isinstance(n, ast.FunctionDef)]
assert len(old_tests) == 2
now_functions = {n.name: n for n in current_ast.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
for old in old_tests:
    assert ast.dump(old, include_attributes=False) == ast.dump(
        now_functions[old.name], include_attributes=False
    ), old.name
additive_names = {
    '_NativeSourceHistory', '_seed_native_primary_history',
    '_reopen_native_source_history', '_historical_system_receiver',
    'test_actual_source_system_query_keeps_same_full_and_original_ownership',
}
assert set(now_functions) == {n.name for n in old_tests} | additive_names

# The old function bodies above are independently exact; only declared imports,
# current module scope text and the five additive nodes differ from the base.
expected_imports = {
    'sys', 'contextlib', 'dataclasses', 'hashlib', 'trader_domain.clock',
}
for node in current_ast.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        old_equal = any(ast.dump(node) == ast.dump(old) for old in before_ast.body)
        if not old_equal:
            module = node.names[0].name if isinstance(node, ast.Import) else node.module
            assert module in expected_imports, module
old_other = [n for n in before_ast.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.Expr, ast.If))]
new_other = [n for n in current_ast.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.Expr, ast.If, ast.ClassDef))]
assert old_other == new_other == []

for path in ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py',
             'src/trader/store/repos/execution.py']:
    held = subprocess.check_output(['git', 'show', '0ab5e0682d:' + path], cwd=ROOT)
    assert (ROOT / path).read_bytes() == held, path

selectors = [SYSTEM + '::test_actual_source_system_query_keeps_same_full_and_original_ownership']
for node in ast.walk(current_ast):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert 'request' not in {name.strip() for name in node.args[0].value.split(',')}
for name in [value.split('::')[-1] for value in selectors]:
    assert name in now_functions

proof = {
    'status': 'SOURCE_TEST_FIXTURE_ONLY_NATIVE_UNRUN',
    'base': 'd5f304aca', 'product': '0ab5e0682d',
    'whole_absence_module_inverse': True,
    'original_absence_test_bodies': len([n for n in ast.parse(before_absence).body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]),
    'original_system_functions_exact': len(old_tests),
    'new_system_nodes': sorted(additive_names),
    'product_source_bytes_held': True,
    'native_selectors': selectors,
    'scope': 'Actual historical native primary TX1/TX2, same database/Clock reopen, actual current Source SYSTEM query/FULL; no Root/default/LIVE/closedB acceptance.',
    'upstream': 'Genuine Engine V2 producer positive94 has empty stages, cause UNKNOWN; current Source SYS native receiver is UNRUN.',
    'hashes': {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in [ABSENCE, SYSTEM]},
}
target = Q / 'HISTORY_FIXTURE_SOURCE_PROOF.json'
target.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof, indent=2))
print('PROOF_SHA256', hashlib.sha256(target.read_bytes()).hexdigest())

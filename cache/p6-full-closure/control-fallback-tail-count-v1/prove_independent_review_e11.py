from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-control-native-tail'
q = r / '.cache/p6-full-closure/control-fallback-tail-count-v1'
base = 'e78c4fa7161f4ed17526f2ca57b8d4e2b2c42b9f'
source = '2363d3cdc34a4724311baa555ceaf9832b866207'
codec = 'src/trader/sys/service/control_fallback_codec.py'
test = 'tests/unit/service/test_control_fallback_codec.py'


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-C', str(w), *args])


def original(path: str) -> bytes:
    return git('show', f'{base}:{path}')


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


assert git('rev-parse', 'HEAD').decode().strip() == source
assert not git('status', '--porcelain').strip()
before = ast.parse(original(codec).decode('utf-8'))
current = ast.parse((w / codec).read_text(encoding='utf-8'))
inverse = copy.deepcopy(current)
decode = next(n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == 'decode')
guard = next(n for n in decode.body if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp) and 'data.count' in ast.unparse(n.test))
assert len(guard.test.values) == 2
assert ast.unparse(guard.test.values[0]) == 'not 0 <= end <= len(data) == capacity'
assert ast.unparse(guard.test.values[1]) == 'data.count(0, end) != len(data) - end'
guard.test.values[1] = ast.parse('any(data[end:])', mode='eval').body
assert dump(inverse) == dump(before)
old_test = ast.parse(original(test).decode('utf-8'))
new_test = ast.parse((w / test).read_text(encoding='utf-8'))
new_names = {'test_every_byte_of_default_capacity_padding_is_checked', 'test_an_exactly_full_chain_needs_no_padding_bytes'}
new_functions = [n for n in new_test.body if isinstance(n, ast.FunctionDef) and n.name in new_names]
assert {n.name for n in new_functions} == new_names
test_inverse = copy.deepcopy(new_test)
test_inverse.body = [n for n in test_inverse.body if not isinstance(n, ast.FunctionDef) or n.name not in new_names]
assert dump(test_inverse) == dump(old_test)
damages = next(n for n in new_functions if n.name == 'test_every_byte_of_default_capacity_padding_is_checked')
parameters = {ast.literal_eval(n.args[0]): ast.literal_eval(n.args[1]) for n in damages.decorator_list if isinstance(n, ast.Call)}
assert parameters == {'position': ['first', 'middle', 'last'], 'nonzero': [1, 128, 255]}
# Verify the fixed arithmetic as AST, without running product or tests.
capacity = next(n for n in damages.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'capacity' for t in n.targets))
assert dump(capacity.value) == dump(ast.parse('16 * 1024 * 1024', mode='eval').body)
mutations = [n for n in ast.walk(damages) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == 'changed' for t in n.targets)]
assert len(mutations) == 1 and ast.unparse(mutations[0]) == 'changed[offsets[position]] = nonzero'
for node in ast.walk(new_test):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        value = ast.literal_eval(node.args[0])
        names = value.split(',') if isinstance(value, str) else value
        assert isinstance(names, (tuple, list)) and all(isinstance(n, str) for n in names)
        assert 'request' not in [n.strip() for n in names]
changed = git('diff', '--name-only', base, source).decode('utf-8').splitlines()
assert changed == ['AGENTS.md', 'docs/HANDOFF.md', codec, test]
inputs = {}
for path in (
    'src/trader/execution/ejournal.py',
    'src/trader/sys/service/control_fallback.py',
    'src/trader/sys/service/control_fallback_files.py',
    'src/trader/sys/service/safety_boot.py',
    'src/trader_domain/canonical_json.py',
    'src/trader_domain/exec_journal.py',
    'tests/unit/service/test_control_runtime.py',
    'tests/unit/service/test_control_fallback_files.py',
    'tests/architecture/rules/scope_brain.py',
    'scripts/container_checks.py',
    'src/trader_domain/brain_specs.py',
):
    data = (w / path).read_bytes()
    assert data == original(path)
    inputs[path] = hashlib.sha256(data).hexdigest()
all_h5 = ''.join(p.read_text(encoding='utf-8') for p in (w / 'tests/hardening').rglob('*') if p.is_file() and p.suffix in {'.py', '.json'})
assert 'control_fallback_codec' not in all_h5 and 'any(data[end:])' not in all_h5
code = (w / codec).read_bytes()
assert hashlib.sha256(code).hexdigest() == '46ad0e49a9ba30e13290ef26eb8ff7799fa74ac089bdcb0d4169a9b0bb697cda'
packet = {
    'status': 'INDEPENDENT_WHOLE_MODULE_SOURCE_INVERSES_QUALIFIED',
    'source': source,
    'base': base,
    'whole_codec_module_inverse_only_exact_guard_operand': True,
    'whole_old_test_module_inverse_only_new2_functions': True,
    'new_static_cases': 10,
    'new_nonzero_parameters': parameters,
    'changed_paths': changed,
    'source_sha256': {p: hashlib.sha256((w / p).read_bytes()).hexdigest() for p in (codec, test)},
    'unchanged_caller_custody_clock_schema_census_inputs': inputs,
    'new_tests_ast_sha256': {n.name: hashlib.sha256(dump(n).encode('utf-8')).hexdigest() for n in new_functions},
    'no_product_test_import_or_native_or_host_benchmark': True,
    'source_limit': 'Predicate equivalence proven for actual owned os.pread bytes; arbitrary non-bytes/subclass override donation is outside native caller path/typed DATA ABI, and no authority is minted by decode.',
}
p = q / 'INDEPENDENT_AST_INPUT_PROOF_E11.json'
p.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
assert git('rev-parse', 'HEAD').decode().strip() == source and not git('status', '--porcelain').strip()
print(json.dumps({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}, indent=2))

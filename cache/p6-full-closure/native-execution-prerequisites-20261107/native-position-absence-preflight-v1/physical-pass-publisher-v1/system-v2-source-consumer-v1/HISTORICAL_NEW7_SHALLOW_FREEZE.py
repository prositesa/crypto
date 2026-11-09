import ast
import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
REL = 'tests/unit/store/test_native_system_trade_fill_close_history.py'
BASE = '0b3d9e74371abb1ace0b57001efc09d0c847dd17'
def git(*args):
    return subprocess.check_output(['git', '-C', str(W), *args]).decode('utf-8').strip()
def sha(b):
    return hashlib.sha256(b).hexdigest()
def out(name, data):
    (Q / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

assert git('rev-parse', 'HEAD') == BASE
before = subprocess.check_output(['git', '-C', str(W), 'show', BASE + ':' + REL])
current = (W / REL).read_bytes()
old = '        body = request.model_dump()\n'
new = '        body = {name: getattr(request, name) for name in type(request).model_fields}\n'
assert current.decode('utf-8').replace(new, old) == before.decode('utf-8')
assert current.count(b'\r\n') == 0
original = ast.parse(before.decode('utf-8'))
changed = ast.parse(current.decode('utf-8'))
assert ast.dump(ast.parse(current.decode('utf-8').replace(new, old)), include_attributes=False) == ast.dump(original, include_attributes=False)
assert [ast.dump(n, include_attributes=False) for n in ast.walk(original) if isinstance(n, ast.Assert)] == [ast.dump(n, include_attributes=False) for n in ast.walk(changed) if isinstance(n, ast.Assert)]
node = next(n for n in ast.walk(changed) if isinstance(n, ast.FunctionDef) and n.name == 'reducing_request')
assert sum(isinstance(n, ast.DictComp) for n in ast.walk(node)) == 1
assign = next(n for n in node.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'body' for t in n.targets))
assert isinstance(assign.value, ast.DictComp)
assert ast.unparse(assign.value.generators[0].iter) == 'type(request).model_fields'
assert ast.unparse(assign.value.value) == 'getattr(request, name)'
strict = next(n for n in ast.walk(node) if isinstance(n, ast.Call) and ast.unparse(n.func) == 'OrderRequest.model_validate')
assert len(strict.keywords) == 1 and strict.keywords[0].arg == 'strict' and strict.keywords[0].value.value is True
actualmodel = ast.parse((W / 'src/trader_domain/venue_models.py').read_text(encoding='utf-8'))
classes = {n.name: n for n in actualmodel.body if isinstance(n, ast.ClassDef)}
for name in ('OrderRequest', '_NewRequest', '_EnvelopeRequest', '_DispatchRequest', '_ScopedInstrument'):
    assert name in classes
fields = {}
for name in ('_ScopedInstrument', '_DispatchRequest', '_EnvelopeRequest', '_NewRequest', 'OrderRequest'):
    fields[name] = {n.target.id: ast.unparse(n.annotation) for n in classes[name].body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
assert fields['_ScopedInstrument']['key'] == 'InstrumentKey'
assert fields['_DispatchRequest']['dispatch_key'] == 'DispatchKey'
assert fields['_EnvelopeRequest']['envelope'] == 'GateEnvelope | None'

agents = W / 'AGENTS.md'
s = agents.read_text(encoding='utf-8')
needle = '  A reconstruction failure before the intended consumer is setup failure, not product evidence.\n'
assert s.count(needle) == 1
s = s.replace(needle, needle + '  Preserve the original source line endings when writing the correction; formatting failure\n  from newline conversion is preparation failure and must retain its original bytes.\n')
agents.write_text(s, encoding='utf-8', newline='\n')
hf = W / 'docs/HANDOFF.md'
s = hf.read_text(encoding='utf-8')
needle = 'NEXT wholemoduleinverse, exact helper static/type preflight/currentPG, Root failed1+uncollected6 ONLY under new label;'
replacement = 'Wholemoduleinverse/allasserts exact; actual helper AST nativefield/strict-validator preflight + full-config Ruff/mypy/format PASS. Firstformat CRLF-only preparationRED retained and exact LF restored, no AST change. NEXT clean/current defaultPG, Root failed1+uncollected6 ONLY under new label;'
assert s.count(needle) == 3
hf.write_text(s.replace(needle, replacement), encoding='utf-8', newline='\n')
out('HISTORICAL_NEW7_SHALLOW_FINAL_INVERSE.json', {
    'grade': 'FROZEN_TESTONLY_DELTA_SOURCE_NOT_NATIVE',
    'base': BASE,
    'before_test_sha256': sha(before),
    'after_test_sha256': sha(current),
    'whole_module_bytes_and_ast_inverse_exact_after_one_expression': True,
    'all_assertions_and_other_test_bodies_parameters_budgets_cleanup_exact': True,
    'actual_native_model_field_declarations': fields,
    'shallow_all_declared_objects_only_stp_change_original_strict_validation': True,
    'no_product_or_shared_fixture_change': git('diff', '--name-only', '--', 'src', 'tests/unit/store/test_system_order_snapshots.py', 'tests/unit/service/test_native_system_query_receiver.py') == '',
    'source_check_observations': {
        'locked_venv_full_config_ruff_check': 'exit0 All checks passed',
        'locked_venv_mypy': 'exit0 Success: no issues found in 1 source file',
        'format_initial': 'exit1 CRLF preparation error; original bytes/log retained',
        'format_after_exact_newline_restoration': 'exit0 1 file already formatted',
        'line_ending_change_does_not_change_mypy_or_ruff_check_AST': True,
    },
    'scope': 'Same failed1 + uncollected6 only, Root native dispatcher; no original ONE/14 replay',
    'native_original_0B3_setup_red_retained': True,
})
subprocess.run(['git', '-C', str(W), 'diff', '--check'], check=True)
print(json.dumps({'test_sha256': sha(current), 'inverse_sha256': sha((Q/'HISTORICAL_NEW7_SHALLOW_FINAL_INVERSE.json').read_bytes()), 'changed': git('diff', '--stat')}, indent=2))

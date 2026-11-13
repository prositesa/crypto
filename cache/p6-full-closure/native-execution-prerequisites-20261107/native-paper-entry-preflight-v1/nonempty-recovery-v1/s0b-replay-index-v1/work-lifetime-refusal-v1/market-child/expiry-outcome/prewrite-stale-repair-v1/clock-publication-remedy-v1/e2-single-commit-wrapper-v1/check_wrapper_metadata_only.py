"""Stdlib metadata proof only; never import or execute the candidate wrapper/product."""
from pathlib import Path
import ast
import hashlib
import json

E = Path(__file__).parent
R = Path('C:/Users/NSDAA/CRYPTO')
original_path = R / '_wf/codex-01a187fc/run_primary_bounded_2589_20261113.py'
old = (E / 'original_run_primary_bounded_2589_20261113.py').read_bytes()
new_path = E / 'run_primary_bounded_e2_commit_2589_20261113.py'
new = new_path.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(old) == '1b79d3842fbecb99485deb47ac005df8f03c1cbac969e1de6fcadfe902a50388'
assert sha(new) == '7dbbc4bc0c66b7bc470bc2d74d3231cb5a5a3410d77af72ee0892ab7a9f17e1e'
assert original_path.read_bytes() == old
additions = json.loads((E / 'ADDITIONS.json').read_text(encoding='utf-8'))
text = new.decode('utf-8')
for addition in additions.values():
    assert text.count(addition) == 1
    text = text.replace(addition, '', 1)
assert text.encode('utf-8') == old
old_ast = ast.parse(old.decode('utf-8'))
new_ast = ast.parse(new.decode('utf-8'))
projected_ast = ast.parse(text)
assert ast.dump(old_ast, include_attributes=False) == ast.dump(projected_ast, include_attributes=False)
# Compile only. Do not evaluate either code object.
compile(new_ast, '<bounded-E2-commit-wrapper-metadata-only-NOT-EXECUTED>', 'exec')
selector = 'tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]'
first = ast.parse(additions['addition1'].lstrip()).body[0]
assert isinstance(first, ast.If) and isinstance(first.test, ast.Compare)
assert isinstance(first.test.left, ast.Name) and first.test.left.id == 'selector'
assert [ast.dump(o) for o in first.test.ops] == ['Eq()']
assert ast.literal_eval(first.test.comparators[0]) == selector
assert len(first.body) == 2 and isinstance(first.body[0], ast.Assert) and isinstance(first.body[1], ast.Assign)
assert ast.unparse(first.body[0].test) == 'len(parts) == 2'
assign = first.body[1]
assert ast.unparse(assign.targets[0]) == '(parts[-1], selected_parameter)'
assert ast.unparse(assign.value) == "(parts[-1].removesuffix('[commit]'), 'commit')"
second = ast.parse(additions['addition2'].lstrip()).body[0]
assert isinstance(second, ast.If) and ast.unparse(second.test) == "selected_parameter == 'commit'"
assert isinstance(second.body[-1], ast.Continue)
assert 'len(node.decorator_list) == 1' in ast.unparse(second)
assert "parameter_call.value.attr == 'mark'" in ast.unparse(second)
assert "parameter_call.value.value.id == 'pytest'" in ast.unparse(second)
assert "args[0].value == 'mode'" in ast.unparse(second)
assert "ast.literal_eval(args[1]) == ['commit', 'body_rollback', 'budget_cut']" in ast.unparse(second)
record = second.body[-2]
assert isinstance(record, ast.Assign)
record_values = record.value
assert isinstance(record_values, ast.Dict)
assert ast.literal_eval(record_values.keys[0]) == 'parameter' and ast.literal_eval(record_values.values[0]) == 'mode'
assert ast.literal_eval(record_values.keys[1]) == 'literal_values'
assert ast.literal_eval(record_values.values[1]) == ['commit', 'body_rollback', 'budget_cut']
assert ast.literal_eval(record_values.keys[2]) == 'selected_id'
assert isinstance(record_values.values[2], ast.Name) and record_values.values[2].id == 'selected_parameter'
# Retained source blocks are byte-identical, including the schedule-only regex/body,
# the common original FunctionDef / one parametrize / no kwargs guards and every
# source-capture, protected-NAME-before-read, receipt/process/default-PG/label line.
loop = next(n for n in new_ast.body if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'selector')
looptext = ast.unparse(loop)
assert looptext.index("name != PROTECTED") < looptext.index("(F / name).read_text")
assert "not decorators[0].keywords" in looptext
assert "args[0].value == 'row'" in looptext
assert "['instrument', 'schedule']" in looptext
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
logical, selected_function = selector.split('::')
function_name = selected_function.removesuffix('[commit]')
raw_target = (W / logical).read_bytes()
target = ast.parse(raw_target.decode('utf-8'))
functions = [n for n in target.body if isinstance(n, ast.FunctionDef) and n.name == function_name]
assert len(functions) == 1
node = functions[0]
assert len(node.decorator_list) == 1
call = node.decorator_list[0]
assert isinstance(call, ast.Call) and not call.keywords and len(call.args) == 2
assert ast.unparse(call.func) == 'pytest.mark.parametrize'
assert ast.literal_eval(call.args[0]) == 'mode'
assert ast.literal_eval(call.args[1]) == ['commit', 'body_rollback', 'budget_cut']
assert (W / logical).read_bytes() == raw_target
assert new_path.read_bytes() == new and original_path.read_bytes() == old
result = {
    'status': 'PASS_STDLIB_AST_COMPILE_AND_EXACT_BYTE_INVERSE_ONLY',
    'original_sha256': sha(old), 'candidate_sha256': sha(new),
    'only_additive_lines': sum(len(v.splitlines()) for v in additions.values()),
    'whole_original_byte_inverse_exact': True,
    'whole_original_AST_inverse_exact': True,
    'retained_schedule_validation_bytes_exact': True,
    'new_selector_exact': selector,
    'selected_id': 'commit',
    'independent_decorator_check': {'function_type': 'FunctionDef', 'sole_decorator': 'pytest.mark.parametrize', 'parameter': 'mode', 'values': ['commit', 'body_rollback', 'budget_cut'], 'kwargs': []},
    'actual_target_metadata_observed': {'logical_path': logical, 'source_sha256': sha(raw_target), 'function_AST_sha256': sha(ast.dump(node, include_attributes=False).encode('utf-8')), 'line': node.lineno},
    'all_other_original_bytes': 'EXACT including reserved-request/fullRAW/index/count/protectedNAME-beforepath/sourceidentity/defaultPG/canonical845/DIAGNOSTIC/process flags',
    'compile': 'PASS_NOT_EXECUTED',
    'wrapper_product_import_or_execution': 'UNRUN',
    'runtime': 'UNRUN'
}
(E / 'STDLIB_AST_COMPILE_INVERSE_PROOF.json').write_bytes((json.dumps(result, indent=2) + '\n').encode('utf-8'))
print(json.dumps({k:v for k,v in result.items() if k != 'all_other_original_bytes'}, indent=2))

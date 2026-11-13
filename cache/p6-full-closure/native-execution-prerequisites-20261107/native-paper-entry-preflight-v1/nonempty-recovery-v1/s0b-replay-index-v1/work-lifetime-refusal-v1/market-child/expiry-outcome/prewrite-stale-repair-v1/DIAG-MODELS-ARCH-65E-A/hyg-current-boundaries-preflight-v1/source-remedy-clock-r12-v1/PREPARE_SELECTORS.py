from pathlib import Path
import ast
import datetime
import hashlib
import json
E = Path(__file__).parent
logical = 'tests/unit/service/test_native_paper_market_clock.py'
path = E / 'delivery-r1' / logical
expected = 'c2706b4e7b4713e282a2cd50e50e1b4c1a0fd793e0143e2aed81434811db5cea'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name, value):
    with (E / name).open('x', encoding='utf-8', newline='\n') as handle:
        handle.write(json.dumps(value, indent=2) + '\n')
save('SELECTOR_PREPARATION_FAILURE1.json', {
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'step': 'Initial selector packet preparation through stdin',
    'exit': 1,
    'error': 'SyntaxError at stdin19 before execution; no packet or source writes occurred.',
    'repair': 'Persist a named simple AST-only packet preparation script and fail fast.'
})
assert sha(path) == expected
assert sha(E / 'candidate' / logical) == expected
names = [
    'test_original_clock_port_registry_and_constructor_are_closed',
    'test_donated_global_clock_registry_or_constructor_cannot_issue_copied_ports',
    'test_original_clock_declaration_cannot_be_reissued',
    'test_clock_declaration_requires_the_completed_defining_module',
    'test_copied_or_replaced_clock_metadata_cannot_run_a_donated_operation',
]
tree = ast.parse(path.read_text(encoding='utf-8'), filename=logical)
all_literals = []
for node in ast.walk(tree):
    if not isinstance(node, ast.Call):
        continue
    if not isinstance(node.func, ast.Attribute) or node.func.attr != 'parametrize':
        continue
    if not node.args:
        continue
    try:
        value = ast.literal_eval(node.args[0])
    except (ValueError, TypeError):
        continue
    if isinstance(value, str):
        param_names = [item.strip() for item in value.split(',')]
    elif isinstance(value, (tuple, list)):
        param_names = list(value)
    else:
        continue
    assert 'request' not in param_names, (node.lineno, param_names)
    all_literals.append({'line': node.lineno, 'names': param_names, 'no_request': True})
rows = []
for name in names:
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1
    node = found[0]
    count = 1
    parameters = []
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        if not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != 'parametrize':
            continue
        mark = decorator.func.value
        assert isinstance(mark, ast.Attribute) and mark.attr == 'mark'
        assert isinstance(mark.value, ast.Name) and mark.value.id == 'pytest'
        assert len(decorator.args) == 2 and not decorator.keywords
        param_name = ast.literal_eval(decorator.args[0])
        values = ast.literal_eval(decorator.args[1])
        assert type(param_name) is str
        assert type(values) is list and values
        assert all(type(item) is str for item in values)
        assert 'request' not in [item.strip() for item in param_name.split(',')]
        count *= len(values)
        parameters.append({'name': param_name, 'literal_values': values})
    rows.append({
        'selector': logical + '::' + name,
        'source_lines': [node.lineno, node.end_lineno],
        'literal_AST_exists': True,
        'parametrize': parameters,
        'literal_case_count': count,
    })
assert len(rows) == 5
assert sum(row['literal_case_count'] for row in rows[:2]) == 3
assert sum(row['literal_case_count'] for row in rows[2:]) == 8
assert sum(row['literal_case_count'] for row in rows) == 11
save('SELECTORS.json', [row['selector'] for row in rows])
packet = {
    'schema': 1,
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'scope': 'Additive AST-only actual selector packet; existing freeze/source/delivery unchanged',
    'source_path': str(path),
    'source_bytepin': {'sha256': expected, 'bytes': path.stat().st_size},
    'source_freeze_sha256': sha(E / 'SOURCE_FREEZE_R1.json'),
    'selectors_sha256': sha(E / 'SELECTORS.json'),
    'function_count': 5,
    'new_cases': 3,
    'old_cases': 8,
    'total_literal_cases': 11,
    'six_case_assumption': 'Not correct for all5 full-function selectors: old functions expand1+2+5; new functions expand1+2. No variants silently dropped.',
    'rows': rows,
    'all_file_literal_parametrize_names_checked': all_literals,
    'no_reserved_literal_request': True,
    'pytest_collection': 'UNRUN; simple literal counts and full function selectors only, no dynamic ID claim',
    'source_identity_after': sha(path),
    'imports_runtime_Git_or_source_edits': False,
}
assert packet['source_identity_after'] == expected
save('SELECTOR_AST_PREFLIGHT.json', packet)
print(json.dumps({
    'selectors_sha256': sha(E / 'SELECTORS.json'),
    'preflight_sha256': sha(E / 'SELECTOR_AST_PREFLIGHT.json'),
    'source_sha256': expected,
    'source_bytes': path.stat().st_size,
    'functions': 5,
    'new_cases': 3,
    'old_cases': 8,
    'total_cases': 11,
    'source_freeze_unchanged': True,
}))

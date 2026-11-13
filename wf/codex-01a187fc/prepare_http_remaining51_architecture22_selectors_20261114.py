from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'remaining51-architecture22-preparation-v1'
H = B / 'author-v1/safe-operands-repair-v1/checkpoint-001-final-source5'
A = B / 'framework-architecture2-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((H / 'CHECKPOINT.json').read_bytes()) == '7320df074d07526a252f8d9ffd76e549796841120761a130fb1b651fdaae2769'
assert sha((A / 'CHECKPOINT.json').read_bytes()) == '55cbb27e7ee98983af67c1c3e39c6d36ce38615f1b4d51e449564815dfafc277'
hcp = json.loads((H / 'CHECKPOINT.json').read_text(encoding='utf-8'))
acp = json.loads((A / 'CHECKPOINT.json').read_text(encoding='utf-8'))
original_http = json.loads((H / 'SELECTORS.json').read_text(encoding='utf-8'))
architecture_rows = json.loads((A / 'SELECTORS.json').read_text(encoding='utf-8'))
assert type(original_http) is dict
assert type(original_http.get('per_file')) is dict
assert original_http['functions'] == 26 and original_http['literal_cases'] == 52
assert type(architecture_rows) is list and len(architecture_rows) == 4
http_rows = []
for path, rows in original_http['per_file'].items():
    assert type(path) is str and type(rows) is list
    for row in rows:
        assert type(row) is dict
        assert type(row.get('selector')) is str
        assert type(row.get('literal_cases')) is int
        assert type(row.get('parameters')) is list
        assert row['selector'].split('::')[0] == path
        http_rows.append(row)
assert len(http_rows) == 26
assert sum(row['literal_cases'] for row in http_rows) == 52
for row in architecture_rows:
    assert type(row) is dict
    for key in ('selector', 'source_sha256', 'function_AST_sha256'):
        assert type(row.get(key)) is str
    assert type(row.get('literal_cases')) is int
sources = {path: record['sha256'] for path, record in hcp['sources'].items()}
for path, record in acp['sources'].items():
    assert path not in sources
    sources[path] = record['sha256']
assert len(sources) == 7
assert {path: sha((W / path).read_bytes()) for path in sources} == sources
assert sha((H / 'SELECTORS.json').read_bytes()) == hcp['selectors_sha256']
assert sha((A / 'SELECTORS.json').read_bytes()) == acp['selectors_sha256']
validated = []
for row in http_rows + architecture_rows:
    path, name = row['selector'].split('::')
    assert '[' not in name and ']' not in name and path in sources
    tree = ast.parse((W / path).read_text(encoding='utf-8'))
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(matches) == 1
    function = matches[0]
    cases = 1
    parameters = []
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            names = ast.literal_eval(decorator.args[0])
            names = [value.strip() for value in names.split(',')] if type(names) is str else list(names)
            assert names and all(type(value) is str and value.isidentifier() and value != 'request' for value in names)
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count = len(decorator.args[1].elts)
            cases *= count
            parameters.append({'names': names, 'literal_rows': count, 'literal_values_AST': [ast.dump(node, include_attributes=False) for node in decorator.args[1].elts]})
    assert cases == row['literal_cases'], row['selector']
    function_pin = sha(ast.dump(function, include_attributes=False).encode('utf-8'))
    if 'parameters' in row:
        assert parameters == row['parameters']
    if 'function_AST_sha256' in row:
        assert function_pin == row['function_AST_sha256']
    if 'source_sha256' in row:
        assert row['source_sha256'] == sources[path]
    validated.append({'selector': row['selector'], 'literal_cases': cases, 'source_sha256': sources[path], 'function_AST_sha256': function_pin, 'parameter_names': [item['names'] for item in parameters]})
healthy = 'tests/unit/dash/test_http_reads.py::test_original_paired_http_read_reaches_native_core_without_mutation'
assert sum(row['selector'] == healthy for row in http_rows) == 1
assert next(row for row in http_rows if row['selector'] == healthy)['literal_cases'] == 1
remaining = [row['selector'] for row in http_rows if row['selector'] != healthy]
architecture = [row['selector'] for row in architecture_rows]
combined = remaining + architecture
assert len(remaining) == len(set(remaining)) == 25
assert len(architecture) == len(set(architecture)) == 4
assert len(combined) == len(set(combined)) == 29 and healthy not in combined
assert sum(row['literal_cases'] for row in http_rows if row['selector'] in remaining) == 51
assert sum(row['literal_cases'] for row in architecture_rows) == 22
assert sum(row['literal_cases'] for row in validated if row['selector'] in combined) == 73
assert not E.exists(), 'Preserve earlier preparation instead of overwriting'
E.mkdir(parents=True)
files = {
    'HTTP_REMAINING51_SELECTORS.json': (remaining, 51),
    'ARCHITECTURE22_SELECTORS.json': (architecture, 22),
    'COMBINED73_SELECTORS.json': (combined, 73),
}
for name, (rows, count) in files.items():
    assert type(rows) is list and all(type(value) is str for value in rows)
    (E / name).write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8', newline='\n')
validation = {'status': 'AST_SCHEMA_VALIDATED_ONLY_NOT_EXECUTED_NOT_PASSED_IDS', 'HTTP_input_schema': 'dict / per_file dict / lists of row dictionaries; checked before extracting selector strings', 'architecture_input_schema': 'list of row dictionaries; checked before extraction', 'source7': sources, 'validated_rows': validated, 'reserved_request_absent': True, 'healthy1_excluded': healthy, 'HTTP52': {'functions': 26, 'literal_cases': 52}, 'HTTP_remaining51': {'functions': 25, 'literal_cases': 51}, 'architecture22': {'functions': 4, 'literal_cases': 22}, 'combined73': {'functions': 29, 'literal_cases': 73}, 'source_before_after_held': True, 'input_selector_jsons': {'HTTP': {'path': str(H / 'SELECTORS.json'), 'sha256': sha((H / 'SELECTORS.json').read_bytes())}, 'architecture': {'path': str(A / 'SELECTORS.json'), 'sha256': sha((A / 'SELECTORS.json').read_bytes())}}}
(E / 'VALIDATION.json').write_text(json.dumps(validation, indent=2) + '\n', encoding='utf-8', newline='\n')
failure = {'status': 'HISTORICAL_PREPARATION_FAILURE_NO_EFFECTS', 'exit': 1, 'exception_type': 'SyntaxError', 'message': "expected 'else' after 'if' expression", 'cause': 'Initial inline command had an improperly spaced nested conditional expression in output metadata. Python rejected it at compilation before any statements or filesystem writes. Corrected to explicit tuple(count) metadata in this ignored reproducible workflow.', 'source_changes_runtime_tests': False}
(E / 'PREPARATION_FAILURE_001.json').write_text(json.dumps(failure, indent=2) + '\n', encoding='utf-8', newline='\n')
record = {'status': 'PREPARED_ONLY_NOT_EXECUTED_CONDITIONAL_ON_PARENT_HEALTHY1_PASS', 'source5_checkpoint': '7320df074d07526a252f8d9ffd76e549796841120761a130fb1b651fdaae2769', 'source5_C0': '2ad647bca0a8991d055473e9e0b393ce486f990784f35b7449bd279b0e27def8', 'architecture2_checkpoint': '55cbb27e7ee98983af67c1c3e39c6d36ce38615f1b4d51e449564815dfafc277', 'source7': sources, 'plain_selector_jsons': {name: {'sha256': sha((E / name).read_bytes()), 'function_selectors': len(rows), 'literal_cases': count} for name, (rows, count) in files.items()}, 'validation_sha256': sha((E / 'VALIDATION.json').read_bytes()), 'historical_preparation_failure_sha256': sha((E / 'PREPARATION_FAILURE_001.json').read_bytes()), 'healthy1_excluded': healthy, 'run_preconditions': ['Parent originalPG on exact committed inputs qualified', 'Actual healthy1 PASS recorded by Parent', 'Parent explicit then-current source7/H/T/identity/selector/run release'], 'author_effects': 'stdlib schema/AST/hash and ignored JSON/workflow only; no product source/GitHF/index/MF/sync/product imports/pytest/Docker/native/static replay', 'result': 'No tests executed; these are future selectors, not passed IDs. Existing whole54RED preserved.', 'HOLD': 'No run authority from this packet; Parent decides after healthy1PASS'}
assert {path: sha((W / path).read_bytes()) for path in sources} == sources
(E / 'PREPARATION.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(E), 'preparation_sha256': sha((E / 'PREPARATION.json').read_bytes()), 'validation_sha256': record['validation_sha256'], 'selector_jsons': record['plain_selector_jsons'], 'source7_held': True, 'executed': False}, indent=2))

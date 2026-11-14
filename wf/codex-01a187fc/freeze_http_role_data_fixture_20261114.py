from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'role-data-fixture-repair-v1'
rel = 'tests/unit/dash/test_http_reads.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)

def save(name, value):
    path = E / name
    assert not path.exists(), name
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')
    return {'path': str(path), 'sha256': sha(path.read_bytes())}

prep = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
before = (E / 'BEFORE.py').read_bytes()
after = (W / rel).read_bytes()
assert sha(before) == prep['before'][rel]
fixed = prep['fixed_dependencies']
assert {path: sha((W / path).read_bytes()) for path in fixed} == fixed
bt = before.decode('utf-8')
at = after.decode('utf-8')
ba = ast.parse(bt)
aa = ast.parse(at)

def definitions(tree):
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

def source(text, node):
    start = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
    return ''.join(text.splitlines(keepends=True)[start - 1:node.end_lineno])

bd = definitions(ba)
ad = definitions(aa)
assert set(ad) - set(bd) == {'_http_role_sources', '_http_prior_sources'}
assert set(bd) - set(ad) == set()
old = {}
for name, node in bd.items():
    if name == 'http_data':
        continue
    assert dump(node) == dump(ad[name]), name
    assert source(bt, node) == source(at, ad[name]), name
    old[name] = {'definition_AST': sha(dump(node).encode('utf-8')), 'whole_definition_source': sha(source(bt, node).encode('utf-8'))}

# The inverse uses exact whole source spans, not AST reformatting.
inverse = at.replace(source(at, ad['http_data']), source(bt, bd['http_data']), 1)
start = inverse.index('app._sources()\n_HTTP_ORIGINAL_SOURCES = app._SOURCES')
end = inverse.index('\n\n@dataclass\nclass Result:', start)
insertion = inverse[start:end]
inverse = inverse[:start] + inverse[end:]
assert inverse.count('import os\n') == 1
assert inverse.count('from trader_dash import core as core_module\n') == 1
inverse = inverse.replace('import os\n', '', 1)
inverse = inverse.replace('from trader_dash import core as core_module\n', '', 1)
inverse = inverse.replace('from dataclasses import dataclass, field, replace\n', 'from dataclasses import dataclass, field\n', 1)
assert inverse.encode('utf-8') == before
inverse_record = save('BYTE_INVERSE.json', {
    'status': 'PASS', 'scope': 'Only os/Core imports, dataclasses.replace import, original validated source/geteuid retention, two local helpers and http_data body.',
    'before_sha256': sha(before), 'after_sha256': sha(after), 'whole_byte_inverse_sha256': sha(inverse.encode('utf-8')),
    'added_original_retention_and_helpers_sha256': sha(insertion.encode('utf-8')),
    'all_other_whole_source_bytes_exact': True,
})

# Validate the previous selectors schema before deriving current literal cases.
prior_selectors_path = B / 'author-v1/safe-operands-repair-v1/checkpoint-001-final-source5/SELECTORS.json'
prior_selectors = json.loads(prior_selectors_path.read_text(encoding='utf-8'))
assert type(prior_selectors) is dict
assert type(prior_selectors['per_file']) is dict
selectors = []
for path, entries in prior_selectors['per_file'].items():
    assert type(path) is str and type(entries) is list
    text = (W / path).read_text(encoding='utf-8')
    nodes = definitions(ast.parse(text))
    for entry in entries:
        assert type(entry) is dict and type(entry['selector']) is str
        prefix, name = entry['selector'].split('::')
        assert prefix == path and name in nodes
        node = nodes[name]
        assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        params = []
        cases = 1
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or ast.unparse(decorator.func) != 'pytest.mark.parametrize':
                continue
            names = ast.literal_eval(decorator.args[0])
            names = [name.strip() for name in names.split(',')] if isinstance(names, str) else list(names)
            assert 'request' not in names
            values = decorator.args[1]
            assert isinstance(values, (ast.List, ast.Tuple))
            cases *= len(values.elts)
            params.append({'names': names, 'literal_rows': len(values.elts), 'literal_values_AST': [dump(value) for value in values.elts]})
        assert params == entry['parameters'], entry['selector']
        assert cases == entry['literal_cases'], entry['selector']
        selectors.append({'selector': entry['selector'], 'literal_cases': cases, 'parameters': params, 'line': node.lineno})
assert len(selectors) == 26
assert sum(entry['literal_cases'] for entry in selectors) == 52
selectors_record = save('SELECTORS.json', {
    'status': 'AST_ONLY_NOT_EXECUTED', 'functions': len(selectors), 'literal_cases': 52,
    'reserved_request_absent': True, 'original_payloads_assertions_parameter_AST_exact': True,
    'previous_selector_schema': 'object/per_file object/list of selector row objects',
    'previous_selector_sha256': sha(prior_selectors_path.read_bytes()), 'rows': selectors,
})

# Structural proof: do not import/execute this test module, App, or the helpers.
role = source(at, ad['_http_role_sources'])
prior = source(at, ad['_http_prior_sources'])
fixture = source(at, ad['http_data'])
assert at.index('app._sources()\n_HTTP_ORIGINAL_SOURCES = app._SOURCES') < at.index('def _http_role_sources')
for fragment in [
    'assert os.geteuid is _HTTP_NATIVE_GETEUID', 'role_data = core_module._PORTAL_UID',
    'assert type(role_data) is int', 'assert role_data == _HTTP_NATIVE_GETEUID()',
    'assert core_module._CORE_UID is role_data', 'assert len(reads) == 1',
    'assert len(role_bindings) == 1', 'assert role_bindings[0] == 1002',
    '(binding[0], role_data) if binding[0] == "_PORTAL_UID" else binding',
    'return tuple(adapted if row is original else row for row in _HTTP_ORIGINAL_SOURCES)',
]:
    assert fragment in role, fragment
role_calls = [ast.unparse(node.func) for node in ast.walk(ad['_http_role_sources']) if isinstance(node, ast.Call)]
assert role_calls.count('replace') == 1
assert all(name not in role_calls for name in ['app._Operation.of', 'reload', '__import__', 'exec', 'eval'])
assert not any(isinstance(node, ast.Attribute) and node.attr == '__globals__' for node in ast.walk(ad['_http_role_sources']))
for fragment in [
    'app._sources()', 'if prior is _HTTP_ORIGINAL_SOURCES:', 'expected = _http_role_sources()',
    'assert actual is original', 'assert type(actual) is app._Operation',
    'assert actual.owner is original.owner', 'assert actual.name is original.name',
    'assert actual.raw is original.raw', 'assert actual.function is original.function',
    'assert actual.code is original.code', 'key == expected_key and value is expected_value',
]:
    assert fragment in prior, fragment
fnode = ad['http_data']
assert isinstance(fnode.body[0], ast.Assign) and ast.unparse(fnode.body[0].value) == '_http_prior_sources()'
outer = fnode.body[2]
assert isinstance(outer, ast.Try)
core_context = outer.body[0]
assert isinstance(core_context, ast.AsyncWith)
assert ast.unparse(core_context.items[0].context_expr) == 'native_core.portal_case(tmp_path, patch)'
core_body = core_context.body[0]
assert isinstance(core_body, ast.Try)
source_context = core_body.body[0]
assert isinstance(source_context, ast.With)
assert ast.unparse(source_context.items[0].context_expr) == 'patch.context()'
assert ast.unparse(source_context.body[0]) == "source_data.setattr(app, '_SOURCES', _http_role_sources())"
assert len(core_body.finalbody) == 1
assert ast.unparse(core_body.finalbody[0]) == 'assert app._SOURCES is prior'
security_context = source_context.body[1]
assert isinstance(security_context, ast.With)
subject = security_context.body[0]
assert isinstance(subject, ast.Try)
assert any(isinstance(node, ast.Yield) for node in ast.walk(subject))
assert ast.unparse(subject.handlers[0].body[0]) == 'primary = error'
assert isinstance(subject.handlers[0].body[-1], ast.Raise)
assert isinstance(outer.finalbody[0], ast.Try)
assert ast.unparse(outer.finalbody[0].body[0]) == 'app._sources()'
handlers = [node for node in ast.walk(fnode) if isinstance(node, ast.ExceptHandler)]
assert len(handlers) == 4
assert all(ast.unparse(node.type) == 'BaseException' for node in handlers)
assert all(isinstance(node.body[-1], ast.Raise) for node in handlers)
assert 'primary.add_note("HTTP_ROLE_DATA_CONTEXT_CLEANUP_FAILED")' in fixture
assert 'primary.add_note("HTTP_ROLE_DATA_SOURCE_RESTORATION_FAILED")' in fixture
assert fixture.count('raise primary from None') == 2
assert not any(isinstance(node, ast.Pass) for node in ast.walk(fnode))
helper_record = save('HELPER_AST_PROOF.json', {
    'status': 'PASS_STRUCTURAL_AST_ONLY_NOT_EXECUTED',
    'canonical_original_source_validated_before_retention': True,
    'only_original_read_role_binding_replaced': True,
    'original_owner_name_raw_function_code_and_all_other_binding_objects_retained': True,
    'source_not_recaptured_from_live_globals': True,
    'DATA_only_exact_int_actual_original_geteuid_and_Core_role_object_identity': True,
    'original_role_1002_expected_from_closed_single_entry': True,
    'nested_prior_original_or_canonical_derived_validated_before_role_change': True,
    'nested_each_derives_from_original_not_prior_and_restores_exact_prior_object': True,
    'local_monkeypatch_context_exits_before_Core_role_context': True,
    'restored_parent_sources_checked_only_after_Core_context_exit': True,
    'first_subject_failure_captured_before_security_cleanup_then_reraised_on_secondary_cleanup_failure': True,
    'all_four_broad_handlers_reraise_no_swallow_or_new_waiver': True,
    'meaning': 'Source ordering and object-flow proof only; no runtime nested/cleanup/native acceptance claim.',
    'role_helper_AST_sha256': sha(dump(ad['_http_role_sources']).encode('utf-8')),
    'prior_helper_AST_sha256': sha(dump(ad['_http_prior_sources']).encode('utf-8')),
    'fixture_AST_sha256': sha(dump(fnode).encode('utf-8')),
})
proof_record = save('PROOF.json', {
    'status': 'PASS', 'before_sha256': sha(before), 'after_sha256': sha(after),
    'original_definitions_preserved_except_authorized_fixture': old,
    'preserved_original_definition_count': len(old), 'new_helpers': ['_http_role_sources', '_http_prior_sources'],
    'all_original_26_test_functions_52_cases_body_assertion_payload_param_AST_and_source_unchanged': True,
    'test_app_source_unchanged': fixed['tests/unit/dash/test_app.py'],
    'byte_inverse': inverse_record, 'helper_AST': helper_record, 'selectors': selectors_record,
    'all_fixed_dependencies_held': fixed,
})
static_path = E / 'static-002/RESULT.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
assert static['sources'] == {rel: sha(after)}
assert all(row['exit'] == 0 for row in static['checks'].values())
assert (W / rel).read_bytes() == after
assert {path: sha((W / path).read_bytes()) for path in fixed} == fixed
checkpoint = save('CHECKPOINT.json', {
    'status': 'FROZEN_SOURCE1_STATIC_PROOFS_PASS_HOLD_RUNTIME_UNRUN',
    'claim_commit': prep['claim_commit'], 'claim_sha256': prep['claim_sha256'],
    'only_changed_path': rel, 'before': sha(before), 'after': sha(after),
    'static': {'path': str(static_path), 'sha256': sha(static_path.read_bytes()), 'Ruff_format_strictMypy_exact1': 'PASS'},
    'original_static001_failure_preserved': {'path': str(E / 'static-001/RESULT.json'), 'sha256': sha((E / 'static-001/RESULT.json').read_bytes())},
    'proof': proof_record, 'byte_inverse': inverse_record, 'helper_AST': helper_record, 'selectors': selectors_record,
    'fixed_dependencies_count': len(fixed),
    'credit': prep['credit'],
    'actual_healthy1_RED_retained': '865ace168521a43cdaf2a714caf757a6cbe1c6fd5bc8e424f5d933817f31e66a',
    'runtime': 'NOT EXECUTED. Root review/preservation and current original PG precede only failed healthy1. Remaining51 plus architecture22 still HOLD.',
    'no_Git_HF_MF_product_source_native_runtime_edits_or_execution': True,
})
print(json.dumps({'checkpoint': checkpoint, 'after': sha(after), 'static': sha(static_path.read_bytes()), 'proof': proof_record, 'inverse': inverse_record, 'selectors': selectors_record, 'helper_AST': helper_record, 'fixed_dependencies': len(fixed)}, indent=2))

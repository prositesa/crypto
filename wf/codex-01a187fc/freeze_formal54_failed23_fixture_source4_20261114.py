from pathlib import Path
import ast
import datetime
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-startup-formal54-v1/failed23-fixture-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
prep = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
refinement = json.loads((E / 'REFINEMENT_001.json').read_text(encoding='utf-8'))
static_path = E / 'static-002/RESULT.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
old = {rel: (E / 'before' / rel).read_bytes() for rel in prep['before']}
new = {rel: (W / rel).read_bytes() for rel in prep['before']}
assert {rel: sha(raw) for rel, raw in old.items()} == prep['before']
assert {rel: sha(raw) for rel, raw in new.items()} == refinement['after'] == static['sources']
assert all(check['exit'] == 0 for check in static['checks'].values())
assert {rel: sha((W / rel).read_bytes()) for rel in prep['dependencies']} == prep['dependencies'] == static['dependencies_before_after_held']
assert len(prep['original_source33_exact']) == 33
assert all(prep['dependencies'][rel] == pin for rel, pin in prep['original_source33_exact'].items())
prod = 'tests/unit/service/test_brain_account_production.py'
recovery = 'tests/unit/service/test_brain_context_startup_recovery.py'
refresh = 'tests/unit/service/test_brain_installation_refresh.py'
pack = 'tests/unit/brain/test_pack_store.py'
fixture_import = ('from tests.unit.service.test_brain_account_status import (\n'
                  '    status_files as status_files,  # noqa: PLC0414 -- Explicit opt-in pytest fixture re-export.\n'
                  ')\n')
definitions = {}
census = []
per_file = {}
inverses = {}
for rel in old:
    old_text, new_text = old[rel].decode('utf-8'), new[rel].decode('utf-8')
    old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
    old_defs = {n.name: n for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    new_defs = {n.name: n for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert old_defs.keys() == new_defs.keys()
    changed_mark_names = {edit['function'] for edit in prep['edits'][rel] if edit['kind'] == 'exact_function_existing_fixture_opt_in'}
    for name, original in old_defs.items():
        current = new_defs[name]
        assert ast.get_source_segment(old_text, original) == ast.get_source_segment(new_text, current), (rel, name)
        assert dump(ast.Module(body=original.body, type_ignores=[])) == dump(ast.Module(body=current.body, type_ignores=[])), (rel, name)
        old_marks = [dump(value) for value in original.decorator_list]
        new_marks = [dump(value) for value in current.decorator_list]
        if name in changed_mark_names:
            fixture = 'account_context_files' if rel == refresh else 'status_files'
            added = ast.parse('@pytest.mark.usefixtures("' + fixture + '")\ndef ignored():\n pass\n').body[0].decorator_list[0]
            assert new_marks == old_marks + [dump(added)], (rel, name)
        else:
            assert new_marks == old_marks, (rel, name)
        definitions[rel + '::' + name] = {'line': current.lineno, 'business_source_sha256': sha(ast.get_source_segment(new_text, current).encode('utf-8')), 'business_AST_sha256': sha(dump(ast.Module(body=current.body, type_ignores=[])).encode('utf-8')), 'original_body_exact': True, 'only_added_fixture_mark': name in changed_mark_names}
    assert [dump(n) for n in old_tree.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))] == [dump(n) for n in new_tree.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    old_params = [dump(n) for n in ast.walk(old_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize']
    new_params = [dump(n) for n in ast.walk(new_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize']
    assert old_params == new_params
    for call in ast.walk(new_tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize':
            names = ast.literal_eval(call.args[0])
            names = [value.strip() for value in names.split(',')] if isinstance(names, str) else list(names)
            assert names and all(isinstance(value, str) and value.isidentifier() and value != 'request' for value in names)
    for current in new_defs.values():
        if not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)) or not current.name.startswith('test_'):
            continue
        cases = 1
        params = []
        for decorator in current.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                cases *= len(decorator.args[1].elts)
                params.append(dump(decorator))
        census.append({'selector': rel + '::' + current.name, 'literal_cases': cases, 'parametrize_AST_sha256': sha(json.dumps(params, sort_keys=True).encode('utf-8')), 'business_body_sha256': definitions[rel + '::' + current.name]['business_source_sha256']})
    entries = [entry for entry in census if entry['selector'].startswith(rel + '::')]
    per_file[rel] = {'testfunctions': len(entries), 'literal_cases': sum(entry['literal_cases'] for entry in entries)}
    inverse = new_text
    for edit in reversed(prep['edits'][rel]):
        if edit['kind'] == 'canonical_existing_fixture_import' and rel == recovery:
            assert inverse.count(fixture_import) == 1
            inverse = inverse.replace(fixture_import, '', 1)
            continue
        assert inverse.count(edit['new']) == 1, (rel, edit['kind'])
        inverse = inverse.replace(edit['new'], edit['old'], 1)
    assert inverse.encode('utf-8') == old[rel], rel
    inverses[rel] = sha(inverse.encode('utf-8'))
    target = E / 'after' / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(new[rel])
    target = E / 'inverse' / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(inverse.encode('utf-8'))
    old_asserts = [dump(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert)]
    new_asserts = [dump(node) for node in ast.walk(new_tree) if isinstance(node, ast.Assert)]
    assert old_asserts == new_asserts
assert len(census) == 39 and sum(row['literal_cases'] for row in census) == 69
assert sum(row['only_added_fixture_mark'] for row in definitions.values()) == 10
root_path = B / 'root-startup-formal54-v1/PRE-P6-STARTUP-CURRENT54-A/ROOT_ACTUAL_RESULT.json'
root = json.loads(root_path.read_text(encoding='utf-8'))
assert sha(root_path.read_bytes()) == 'ce905a36de74754fe89ce1159fdadce881ef7f6daa8680927ab6bd28f221c1a4'
assert root['outcomes'] == {'failed': 23, 'passed': 11764}
failed_ids = [entry['id'] for entry in root['failures']]
assert len(failed_ids) == len(set(failed_ids)) == 23
typed = []
for node_id in failed_ids:
    rel, tail = node_id.split('::')
    function, delimiter, rest = tail.partition('[')
    tree = ast.parse(new[rel].decode('utf-8'))
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function]
    assert len(matches) == 1
    decorators = [node for node in matches[0].decorator_list if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize']
    data = {'file': rel, 'function': function, 'actual_original_failed_id': node_id, 'source_sha256': sha(new[rel]), 'selected_parameter_names': [], 'selected_parameter_values': [], 'case_id': None}
    if delimiter:
        assert rest.endswith(']') and len(decorators) == 1
        case_id = rest[:-1]
        decorator = decorators[0]
        assert not any(keyword.arg == 'ids' for keyword in decorator.keywords)
        name = ast.literal_eval(decorator.args[0])
        assert isinstance(name, str) and name.isidentifier() and name != 'request'
        values = ast.literal_eval(decorator.args[1])
        selected = [value for value in values if str(value) == case_id]
        assert len(selected) == 1 and type(selected[0]) in (str, bool)
        data.update({'selected_parameter_names': [name], 'selected_parameter_values': selected, 'case_id': case_id})
    else:
        assert not decorators
    typed.append(data)
excluded = [
    pack + '::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[True]',
    prod + '::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[reader]',
    prod + '::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[publisher]',
]
assert not set(failed_ids) & set(excluded)
assert sum(row['file'] == pack for row in typed) == 1
assert [row['selected_parameter_values'] for row in typed if row['file'] == pack] == [[False]]
cuts = [row['selected_parameter_values'][0] for row in typed if row['function'] == 'test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners']
assert cuts == ['settings', 'admin', 'server', 'bind-login', 'bind-call']
affected_function_ids = {row['file'] + '::' + row['function'] for row in typed}
assert len(affected_function_ids) == 11
assert sum(row['literal_cases'] for row in census if row['selector'] in affected_function_ids) == 26

def imports(rel):
    result = {}
    for node in ast.parse(new[rel].decode('utf-8')).body:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                result[alias.asname or alias.name] = {'module': node.module, 'name': alias.name}
    return result

fixture_graph = {'source_pins': {rel: pin for rel, pin in prep['dependencies'].items() if rel.startswith('tests/unit/service/')}, 'modules': {}, 'shared_fixture_implementations_unchanged': True, 'new_fixture_definitions': False, 'autouse_added': False, 'actual_test_euid_gid_stat_fstat_inode_mode_open_fsync_preserved': True, 'native_core1001_image_mount_p0_auth_qualification': False}
for rel in (prod, recovery):
    bindings = imports(rel)
    assert bindings['files'] == {'module': 'tests.unit.service.test_brain_account_context', 'name': 'files'}
    assert bindings['status_files'] == {'module': 'tests.unit.service.test_brain_account_status', 'name': 'status_files'}
    fixture_graph['modules'][rel] = {'bindings': {name: bindings[name] for name in ('files', 'status_files')}, 'dependency_path': ['status_files(files)', 'files(tmp_path,monkeypatch)', 'same original synthetic-context-mount/status actual755'], 'target_functions': sorted(row for row in affected_function_ids if row.startswith(rel + '::'))}
bindings = imports(refresh)
assert bindings['files'] == {'module': 'tests.unit.service.test_brain_account_context', 'name': 'files'}
assert bindings['account_context_files'] == {'module': 'tests.unit.service.test_brain_account_status', 'name': 'status_files'}
fixture_graph['modules'][refresh] = {'bindings': {name: bindings[name] for name in ('files', 'account_context_files')}, 'dependency_path': ['account_context_files=existing status_files(files)', 'files(tmp_path,monkeypatch)', 'same original synthetic-context-mount/status actual755'], 'target_functions': sorted(row for row in affected_function_ids if row.startswith(refresh + '::'))}
bindings = imports(pack)
assert bindings['files'] == {'module': 'trader.sys.service', 'name': 'brain_packs'}
assert bindings['account_context_files'] == {'module': 'tests.unit.service.brain_status_fixture', 'name': 'owned_status_files'}
fixture_graph['modules'][pack] = {'bindings': {name: bindings[name] for name in ('files', 'account_context_files')}, 'dependency_path': ['account_context_files=existing independent owned_status_files(tmp_path,monkeypatch)', 'owned-status-context-DATA/{calls,login,status}', 'original _DirectoriesData measures actual tester UID/GID/755/heldFD/inode/lstat'], 'no_named_files_fixture_dependency': True, 'brain_packs_files_module_alias_unchanged': True}
manifest = 'src/trader_safebox/data/MANIFEST.toml'
assert sha((W / manifest).read_bytes()) == '86e3a47375fc141a3f00968ac1954b815e15b494018123481e848f47dc6a8c38'
assert all(rel.encode('utf-8') not in (W / manifest).read_bytes() for rel in old)
noqa_delta = {}
for rel in old:
    before_comments = [line.split('#', 1)[1].strip() for line in old[rel].decode('utf-8').splitlines() if 'noqa' in line]
    after_comments = [line.split('#', 1)[1].strip() for line in new[rel].decode('utf-8').splitlines() if 'noqa' in line]
    added = after_comments.copy()
    for line in before_comments:
        assert line in added
        added.remove(line)
    assert added == (['noqa: PLC0414 -- Explicit opt-in pytest fixture re-export.'] if rel in (prod, recovery) else [])
    noqa_delta[rel] = added
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
proof = {
    'utc': now,
    'status': 'FROZEN_SOURCE4_FIXTURE_INPUT_REPAIR_STATIC4_PASS_RUNTIME23_REQUIRED',
    'claim_commit': prep['claim_commit'],
    'claim_sha256': prep['claim_sha256'],
    'before': prep['before'],
    'after': refinement['after'],
    'whole_byte_inverse_all4': inverses,
    'all_functions_classes_helpers_business_body_source_AST_exact': True,
    'all_ordered_asserts_and_parametrize_AST_exact': True,
    'all_other_top_level_nonimport_nondefinition_AST_exact': True,
    'only_source_delta': 'Canonical existing status fixture re-export imports and10 exact function opt-in marks; pack switches only existing fixture alias to independent owned_status_files with import sort. Existing shared implementations and all business bodies/data held.',
    'all_definition_pins': definitions,
    'source33_original_exact_before_after': prep['original_source33_exact'],
    'all40_dependencies_before_after': prep['dependencies'],
    'manifest_untouched': {'sha256': prep['dependencies'][manifest], 'source4_not_named_in_any_row': True, 'MF_update_authorized_or_needed': False},
    'census': per_file,
    'total_testfunctions': 39,
    'total_literal_cases': 69,
    'affected_function_count': 11,
    'affected_literal_cases_including_prior_pass_cuts': 26,
    'selected_actual_failed_cases_only': 23,
    'excluded_prior_pass': excluded,
    'passing11764_preserved': 'Original full-gate custody retained; no passing-case replay by author. Changed empty directory setup is explicitly disclosed for3 earlier cuts; no assertion/body or early constructor-cut change. New focused23 PASS would not replace whole54 RED.',
    'import_only_lint_annotations': {'Root_explicitly_permitted_existing_pytest_reexport_convention': True, 'added': noqa_delta, 'business_security_or_source_guard_waiver': False},
    'original_actual': {'ROOT': 'ce905a36de74754fe89ce1159fdadce881ef7f6daa8680927ab6bd28f221c1a4', 'raw': '452861c9f18abf5e08f665f137f6dfdcac520d6e3724c128b2d7922fbd9013b0', 'outcomes': {'failed': 23, 'passed': 11764}, 'status': 'RED preserved; normal64 STOP'},
    'static001_preserved': {'sha256': sha((E / 'static-001/RESULT.json').read_bytes()), 'result': 'Ruff one new import ordering failure; format4 and strictMypy4 PASS; only import placement corrected'},
    'static002': {'sha256': sha(static_path.read_bytes()), 'Ruff4': 'PASS', 'format4': 'PASS', 'strictMypy4': 'PASS'},
    'fixture_graph': 'FIXTURE_GRAPH.json',
    'forbidden_effects': {'production_source_change': False, 'shared_fixture_change': False, 'no_op_recovery': False, 'fake_native_UID_or_receipt_or_cleanup': False, 'timeouts_limits_payload_or_expected_exception_change': False, 'Git_HF_index_MF_sync': False, 'product_test_imports_pytest_native_auth_paid_router': False},
    'next': 'Parent Root integrated delta review/commit/new originalPG, then Gate typed exact23 original-failure-only diagnostic under fresh release. No passing11764 replay or normal64 until qualification. Full current/phase/native/default/deploy/release/merge acceptance remains OPEN.',
}
payloads = {'PROOF.json': proof, 'SELECTORS.json': census, 'FAILED23_TYPED_SELECTORS.json': {'status': 'DATA_FOR_PARENT_TYPED_DISPATCH_NOT_RUN_AUTHORITY', 'source': refinement['after'], 'actual_root': 'ce905a36de74754fe89ce1159fdadce881ef7f6daa8680927ab6bd28f221c1a4', 'cases': typed, 'selected_case_count': 23, 'excluded_prior_pass': excluded, 'no_broad_wildcard_bracket_waiver': True}, 'FIXTURE_GRAPH.json': fixture_graph}
for name, value in payloads.items():
    assert not (E / name).exists()
    (E / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')
(E / 'RULE.txt').write_text('A factory prerequisite change must be qualified against the caller fixture closure. Provision only an already-declared test-owned directory category through an explicit existing fixture before the genuine factory/fork. Preserve the original native custody/UID/FD/mode/fsync and recovery behavior, every business assertion and failure control. Fixture aliases must resolve their own named dependencies; do not collide with an existing product-module alias or convert a setup failure into product success. Keep full-gate RED separate from focused repair qualification.\n', encoding='utf-8', newline='\n')
checkpoint = {
    'utc': now,
    'status': proof['status'],
    'sources': {rel: {'before_sha256': prep['before'][rel], 'sha256': refinement['after'][rel]} for rel in old},
    'proof_sha256': sha((E / 'PROOF.json').read_bytes()),
    'static_sha256': sha(static_path.read_bytes()),
    'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()),
    'failed23_typed_selectors_sha256': sha((E / 'FAILED23_TYPED_SELECTORS.json').read_bytes()),
    'fixture_graph_sha256': sha((E / 'FIXTURE_GRAPH.json').read_bytes()),
    'whole_byte_inverse4_exact': True,
    'all_business_bodies_assertions_payloads_parametrize_exact': True,
    'source33_and40_dependencies_held': True,
    'testfunctions': 39,
    'literal_cases': 69,
    'selected_actual_failed_cases': 23,
    'selected_functions': 11,
    'excluded_prior_pass_cases': 3,
    'MF_edit': False,
    'runtime_run': False,
    'original_whole54': 'RED23/11764 preserved; focused qualification does not upgrade it',
    'next': proof['next'],
    'HOLD': 'Author source4 frozen; no additional source/runtime/GitHF activity without Root release',
}
assert not (E / 'CHECKPOINT.json').exists()
(E / 'CHECKPOINT.json').write_text(json.dumps(checkpoint, indent=2) + '\n', encoding='utf-8', newline='\n')
assert {rel: (W / rel).read_bytes() for rel in new} == new
assert {rel: sha((W / rel).read_bytes()) for rel in prep['dependencies']} == prep['dependencies']
print(json.dumps({'checkpoint_path': str(E / 'CHECKPOINT.json'), 'checkpoint_sha256': sha((E / 'CHECKPOINT.json').read_bytes()), 'sources': refinement['after'], 'proof_sha256': checkpoint['proof_sha256'], 'static_sha256': checkpoint['static_sha256'], 'selectors_sha256': checkpoint['selectors_sha256'], 'failed23_typed_selectors_sha256': checkpoint['failed23_typed_selectors_sha256'], 'fixture_graph_sha256': checkpoint['fixture_graph_sha256'], 'census': per_file, 'testfunctions': 39, 'literal_cases': 69, 'failed_cases_selected': 23, 'earlier_passing_cases_excluded': 3}, indent=2))

"""Prepare the exact former failed23 only; never creates a worktree or runs a gate."""
from pathlib import Path
import ast
import hashlib
import json
import math
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
F = R / '.claude/worktrees/p6-startup-current54-a'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'


def cache_io(path):
    assert path.is_absolute() and path.is_relative_to(R / '.cache') and '..' not in path.parts
    return Path('\\\\?\\' + str(path)) if sys.platform == 'win32' else path


E = cache_io(B / 'root-startup-formal54-v1/failed23-diagnostic-preparation-v1')
ROOT_RESULT = cache_io(B / 'root-startup-formal54-v1/PRE-P6-STARTUP-CURRENT54-A/ROOT_ACTUAL_RESULT.json')
DIAGNOSIS = cache_io(B / 'root-startup-formal54-v1/actual23-fixture-diagnosis-v1/DIAGNOSIS.json')
ORIGINAL = R / '_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py'
TARGET = R / '_wf/codex-01a187fc/run_startup_failed23_exact_params_20261113.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()

PINS = {
    'tests/unit/brain/test_pack_store.py': '7fe09f840be4ff99f979ca6194a02a070a5987ab433c502f75607372afbf836c',
    'tests/unit/service/test_brain_account_production.py': '081902809a4334768e1466113c64c96e8a2b092b0350f77003aa0f5fa46f880c',
    'tests/unit/service/test_brain_context_startup_recovery.py': 'f47ec3d5328cae61874ce03550962cbd8ca429c1539fb8c226082839a2cbef0e',
    'tests/unit/service/test_brain_installation_refresh.py': '4867b1948a55fcc5030c7e5b640f53c235fa40392e1fcd1641904b28d32cb9cd',
}
PACK = 'tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure'
CUT = 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners'
EXCLUDED = [PACK + '[True]', CUT + '[reader]', CUT + '[publisher]']


def parametrize(node):
    return [call for call in node.decorator_list if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize']


def profile(scope, tree):
    name = scope.split('::')[1]
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(matches) == 1, scope
    node = matches[0]
    calls = parametrize(node)
    assert len(calls) <= 1, scope
    if calls:
        call = calls[0]
        assert len(call.args) == 2 and not call.keywords
        parameter = ast.literal_eval(call.args[0])
        values = ast.literal_eval(call.args[1])
        assert type(parameter) is str and parameter.isidentifier() and parameter != 'request'
        assert isinstance(call.args[1], ast.List) and type(values) is list and values
        assert all(type(value) in {bool, str} for value in values)
        assert len({str(value) for value in values}) == len(values)
        ids = [scope + '[' + str(value) + ']' for value in values]
    else:
        parameter, values, ids = None, [], [scope]
    return {'parameter': parameter, 'literal_values': values,
            'native_types': [type(value).__name__ for value in values],
            'case_ids': ids, 'custom_ids': False,
            'parametrize_ast': [ast.dump(call, include_attributes=False) for call in calls],
            'body_ast_sha256': sha(ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False).encode('utf-8'))}


def census(tree):
    functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_')]
    cases = 0
    for node in functions:
        factors = []
        for call in parametrize(node):
            assert len(call.args) == 2 and not call.keywords
            names = ast.literal_eval(call.args[0])
            if isinstance(names, str):
                names = [value.strip() for value in names.split(',')]
            assert isinstance(names, (list, tuple)) and names and all(isinstance(value, str) and value != 'request' for value in names)
            assert isinstance(call.args[1], (ast.List, ast.Tuple))
            factors.append(len(call.args[1].elts))
        cases += math.prod(factors)
    return {'functions': len(functions), 'literal_cases': cases, 'reserved_request': False}


def main():
    # The packet identifier is supplied only after its actual sealed schema is inspected.
    assert len(sys.argv) == 3
    packet_rel, packet_sha = sys.argv[1:]
    packet = R / packet_rel
    assert packet.is_relative_to(B) and '..' not in packet.parts
    packet = cache_io(packet)
    packet_raw = packet.read_bytes()
    assert sha(packet_raw) == packet_sha
    checkpoint = json.loads(packet_raw)
    assert checkpoint['status'] == 'FROZEN_SOURCE4_FIXTURE_INPUT_REPAIR_STATIC4_PASS_RUNTIME23_REQUIRED'
    assert checkpoint['whole_byte_inverse4_exact'] and checkpoint['all_business_bodies_assertions_payloads_parametrize_exact']
    assert checkpoint['source33_and40_dependencies_held'] and checkpoint['runtime_run'] is False and checkpoint['MF_edit'] is False
    assert {name: row['sha256'] for name, row in checkpoint['sources'].items()} == PINS
    final_source = packet.parent / 'after'
    author_proof = packet.parent / 'PROOF.json'
    assert sha(author_proof.read_bytes()) == checkpoint['proof_sha256']
    typed_path = packet.parent / 'FAILED23_TYPED_SELECTORS.json'
    assert sha(typed_path.read_bytes()) == checkpoint['failed23_typed_selectors_sha256']
    author_typed = json.loads(typed_path.read_bytes())
    assert author_typed['source'] == PINS and author_typed['excluded_prior_pass'] == EXCLUDED
    static_path = packet.parent / 'static-002/RESULT.json'
    assert sha(static_path.read_bytes()) == checkpoint['static_sha256']
    static = json.loads(static_path.read_bytes())
    assert static['sources'] == PINS and static['source_before_after_held']
    dependencies = static['dependencies_before_after_held']
    assert 'deploy/router/bootstrap.toml' not in dependencies
    assert all(sha((W / name).read_bytes()) == pin for name, pin in dependencies.items())
    assert dependencies['src/trader_safebox/data/MANIFEST.toml'] == '86e3a47375fc141a3f00968ac1954b815e15b494018123481e848f47dc6a8c38'
    raw = ORIGINAL.read_bytes()
    assert sha(raw) == '4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2'
    result_raw = ROOT_RESULT.read_bytes()
    assert sha(result_raw) == 'ce905a36de74754fe89ce1159fdadce881ef7f6daa8680927ab6bd28f221c1a4'
    actual = json.loads(result_raw)
    assert actual['head'] == '8fb909673c07d0307fdc737ac0e1b7f829c3f4c5'
    assert actual['outcomes'] == {'failed': 23, 'passed': 11764} and actual['skips'] == {} and actual['deselected'] == 0
    failed = [row['id'] for row in actual['failures']]
    assert len(failed) == len(set(failed)) == 23
    assert [row['actual_original_failed_id'] for row in author_typed['cases']] == failed
    diagnosis_raw = DIAGNOSIS.read_bytes()
    assert sha(diagnosis_raw) == 'af9ce149e755c35ac05d9be4f9e84fb4e74eed2452a4ea2b7a2ea2ea9c5af4fb'
    assert json.loads(diagnosis_raw)['actual_original_failure']['failed_selectors'] == failed
    old_inputs = json.loads(cache_io(B / 'root-startup-formal54-v1/PRE-P6-STARTUP-CURRENT54-A/AFTER.json').read_bytes())
    trees_before, trees_after, source_proof, counts = {}, {}, {}, {}
    for name, expected in PINS.items():
        before = (F / name).read_bytes()
        after = (final_source / name).read_bytes()
        assert sha(before) == old_inputs['files'][name]['sha256']
        assert sha(before) == checkpoint['sources'][name]['before_sha256']
        assert sha(after) == expected and (W / name).read_bytes() == after
        trees_before[name] = ast.parse(before.decode('utf-8'))
        trees_after[name] = ast.parse(after.decode('utf-8'))
        counts[name] = census(trees_after[name])
        assert counts[name] == census(trees_before[name])
        source_proof[name] = {'before_sha256': sha(before), 'frozen_after_sha256': sha(after), 'live_matches_frozen': True}
    assert sum(row['functions'] for row in counts.values()) == 39
    assert sum(row['literal_cases'] for row in counts.values()) == 69
    scopes = list(dict.fromkeys(value.split('[')[0] for value in failed))
    assert len(scopes) == 11 and {scope.split('::')[0] for scope in scopes} == set(PINS)
    profiles = {}
    for scope in scopes:
        name = scope.split('::')[0]
        old = profile(scope, trees_before[name])
        new = profile(scope, trees_after[name])
        assert old == new, scope
        profiles[scope] = new
    assert profiles[PACK]['parameter'] == 'failure'
    assert profiles[PACK]['literal_values'] == [False, True] and profiles[PACK]['native_types'] == ['bool', 'bool']
    assert profiles[CUT]['parameter'] == 'cut'
    assert profiles[CUT]['literal_values'] == ['reader', 'publisher', 'settings', 'admin', 'server', 'bind-login', 'bind-call']
    all_cases = [case for scope in scopes for case in profiles[scope]['case_ids']]
    assert len(all_cases) == len(set(all_cases)) == 26
    assert set(all_cases) - set(failed) == set(EXCLUDED) and set(failed) <= set(all_cases)
    selectors = []
    for scope in scopes:
        group = [case for case in profiles[scope]['case_ids'] if case in failed]
        if scope in {PACK, CUT}:
            selectors.extend(group)
        else:
            assert group == profiles[scope]['case_ids']
            selectors.append(scope)
    assert len(selectors) == len(set(selectors)) == 15
    expanded = [case for selector in selectors for case in ([selector] if '[' in selector else profiles[selector]['case_ids'])]
    assert expanded == failed
    for row in author_typed['cases']:
        scope = row['file'] + '::' + row['function']
        selected = row['actual_original_failed_id']
        observed = profiles[scope]
        assert row['source_sha256'] == PINS[row['file']]
        assert row['selected_parameter_names'] == ([observed['parameter']] if observed['parameter'] else [])
        if row['case_id'] is None:
            assert observed['parameter'] is None and row['selected_parameter_values'] == []
        else:
            index = observed['case_ids'].index(selected)
            value = observed['literal_values'][index]
            assert row['selected_parameter_values'] == [value]
            assert type(row['selected_parameter_values'][0]) is type(value)
            assert row['case_id'] == str(value)
    selector_raw = (json.dumps(selectors, indent=2) + '\n').encode('utf-8')
    typed = {selector: {'scope': selector.split('[')[0], 'selected_id': selector.rsplit('[', 1)[1][:-1]}
             for selector in selectors if '[' in selector}
    assert len(typed) == 6 and {row['scope'] for row in typed.values()} == {PACK, CUT}
    compact_profiles = {scope: {key: row[key] for key in ('parameter', 'literal_values', 'native_types', 'case_ids')}
                        for scope, row in profiles.items()}
    # Insertions only: every original risk[schedule] line and original orchestration byte remains exact.
    newline = '\r\n' if b'\r\n' in raw else '\n'
    text = raw.decode('utf-8')
    additions = []
    constants = (
        '\n# Exact frozen failed23 contract; no other selector array or parameter exception is admitted.\n'
        f'FAILED23_SOURCE_PINS = {PINS!r}\n'
        f'FAILED23_PROFILES = {compact_profiles!r}\n'
        f'FAILED23_TYPED = {typed!r}\n'
        f'FAILED23_SELECTORS = {selectors!r}\n'
        "assert mode == 'pytest' and leg == 'A'\n"
        f'assert sha(S.read_bytes()) == {sha(selector_raw)!r}\n'
        'assert selectors == FAILED23_SELECTORS\n'
        f'assert sha((R / {packet_rel!r}).read_bytes()) == {packet_sha!r}\n'
    ).replace('\n', newline)
    additions.append(("N.mkdir()" + newline, constants))
    source_check = (
        "assert all(before['files'][name]['sha256'] == pin for name, pin in FAILED23_SOURCE_PINS.items())\n"
    ).replace('\n', newline)
    additions.append(('seen = {}' + newline, source_check))
    dispatch = (
        '    failed23_parameter = FAILED23_TYPED.get(selector)\n'
        '    if failed23_parameter is not None:\n'
        '        assert len(parts) == 2\n'
        '        assert selector in FAILED23_SELECTORS\n'
        "        assert before['files'][name]['sha256'] == FAILED23_SOURCE_PINS[name]\n"
        "        parts[-1] = failed23_parameter['scope'].split('::')[1]\n"
    ).replace('\n', newline)
    additions.append(("    if '[' in parts[-1]:" + newline, dispatch))
    validation = (
        "    failed23_scope = name + '::' + parts[-1]\n"
        '    assert failed23_scope in FAILED23_PROFILES and isinstance(node, ast.FunctionDef)\n'
        '    expected_profile = FAILED23_PROFILES[failed23_scope]\n'
        "    assert before['files'][name]['sha256'] == FAILED23_SOURCE_PINS[name]\n"
        '    failed23_calls = [item for item in node.decorator_list if isinstance(item, ast.Call)\n'
        "                      and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize']\n"
        "    if expected_profile['parameter'] is None:\n"
        '        assert not failed23_calls and failed23_parameter is None\n'
        '    else:\n'
        '        assert len(failed23_calls) == 1\n'
        '        failed23_call = failed23_calls[0]\n'
        '        assert len(failed23_call.args) == 2 and not failed23_call.keywords\n'
        "        assert ast.literal_eval(failed23_call.args[0]) == expected_profile['parameter']\n"
        '        assert isinstance(failed23_call.args[1], ast.List)\n'
        '        failed23_values = ast.literal_eval(failed23_call.args[1])\n'
        "        assert type(failed23_values) is list and failed23_values == expected_profile['literal_values']\n"
        "        assert [type(value).__name__ for value in failed23_values] == expected_profile['native_types']\n"
        "        failed23_ids = [failed23_scope + '[' + str(value) + ']' for value in failed23_values]\n"
        "        assert failed23_ids == expected_profile['case_ids']\n"
        '        if failed23_parameter is not None:\n'
        '            assert selector in failed23_ids\n'
        "            assert selector == failed23_scope + '[' + failed23_parameter['selected_id'] + ']'\n"
        "        literal_parameter_inputs[selector] = dict(expected_profile, selected_id=failed23_parameter['selected_id'] if failed23_parameter else None, frozen_source_sha256=FAILED23_SOURCE_PINS[name])\n"
    ).replace('\n', newline)
    additions.append(('    if selected_parameter is not None:' + newline, validation))
    current = text
    for anchor, insertion in additions:
        assert current.count(anchor) == 1, anchor
        current = current.replace(anchor, insertion + anchor, 1)
    compile(ast.parse(current), str(TARGET), 'exec')
    inverse = current
    for anchor, insertion in reversed(additions):
        assert inverse.count(insertion + anchor) == 1
        inverse = inverse.replace(insertion + anchor, anchor, 1)
    assert inverse.encode('utf-8') == raw and ORIGINAL.read_bytes() == raw
    original_risk = text[text.index("    if '[' in parts[-1]:"):text.index("    assert name.startswith('tests/')")]
    assert current.count(original_risk) == 1
    canonical = {
        '_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
        '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
        '_wf/codex-01a187fc/archive_current_bounded_x86.py': 'da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c',
        '_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py': '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267',
    }
    assert all(sha((R / name).read_bytes()) == pin for name, pin in canonical.items())
    scope_proof = {'status': 'PREPARED_ONLY_NO_HEAD_TREE_OR_GREEN_PG_BINDING_NO_EXECUTION',
                   'original_normal54_result_sha256': sha(result_raw), 'diagnosis_sha256': sha(diagnosis_raw),
                   'author_checkpoint_relative': packet_rel, 'author_checkpoint_sha256': packet_sha,
                   'author_proof_sha256': checkpoint['proof_sha256'], 'author_static_sha256': checkpoint['static_sha256'],
                   'author_typed_selectors_sha256': checkpoint['failed23_typed_selectors_sha256'],
                   'source33_and_dependency_pins_held': dependencies, 'observed_dependency_pin_count': len(dependencies),
                   'source4': source_proof, 'census4': counts, 'affected_function_profiles': profiles,
                   'affected_functions': 11, 'affected_literal_cases': 26, 'exact_failed_cases': failed,
                   'excluded_already_passing_cases': EXCLUDED, 'selected_cases': expanded,
                   'selector_strings': 15, 'selected_literal_cases': 23, 'typed_parameter_exceptions': typed,
                   'original_before_after_case_lists_exact': True, 'reserved_request': False,
                   'canonical_tool_pins': canonical, 'selectors_sha256': sha(selector_raw),
                   'head': None, 'tree': None, 'pregate': None,
                   'execution_barrier': 'Root must preserve/review/commit exactsource, supply exact H/T and matching GREEN original pregate, then explicitly release. No gate or runtime was run by preparation.'}
    proof = {'status': 'PREPARED_AST_COMPILE_ONLY', 'original_sha256': sha(raw), 'derived_sha256': sha(current.encode('utf-8')),
             'entire_original_byte_inverse_exact': True, 'original_risk_schedule_guard_bytes_exact': True,
             'changes': 'Four finite insertions only: immutable selector/source contract, source pins, exact six literal parameter dispatches, and actual eleven-function literal profile validation. Original3da/845 invocation/diagnostic flags/capture/cleanup/receipt/archive unchanged.',
             'insertions': [{'anchor': anchor, 'insertion': insertion} for anchor, insertion in additions]}
    assert not E.exists() and not TARGET.exists()
    E.mkdir()
    (E / 'ORIGINAL_ADAPTER.py').write_bytes(raw)
    (E / 'SELECTORS.json').write_bytes(selector_raw)
    (E / 'SOURCE_SCOPE_PROOF.json').write_text(json.dumps(scope_proof, indent=2) + '\n', encoding='utf-8')
    (E / 'WORKFLOW_BYTE_INVERSE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
    (E / 'AUTHOR_CHECKPOINT.json').write_bytes(packet_raw)
    TARGET.write_bytes(current.encode('utf-8'))
    preparation = {'status': scope_proof['status'], 'wrapper': str(TARGET), 'wrapper_sha256': sha(TARGET.read_bytes()),
                   'source_scope_proof_sha256': sha((E / 'SOURCE_SCOPE_PROOF.json').read_bytes()),
                   'workflow_inverse_proof_sha256': sha((E / 'WORKFLOW_BYTE_INVERSE_PROOF.json').read_bytes()),
                   'selectors_sha256': sha(selector_raw), 'selectors': len(selectors), 'cases': len(expanded),
                   'excluded3': EXCLUDED, 'canonical_tools': canonical, 'no_runtime_or_gate': True}
    (E / 'PREFLIGHT.json').write_text(json.dumps(preparation, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(preparation, preflight_sha256=sha((E / 'PREFLIGHT.json').read_bytes()))))


if __name__ == '__main__':
    main()

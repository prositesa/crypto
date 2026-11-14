"""Read-only frozen-Git AST qualification; shared HTTP debt prevents runtime dispatch."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import math
import os
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-http-runtime-next-v1'
E = Q / 'disable-remaining139-preparation-v1'
H = '666535529600c3b90718638ba22c14b59cd53d60'
T = 'b2caec98f996309613076fee7ad20febec41bdb3'
HEALTHY = 'tests/unit/dash/test_http_disable.py::test_paired_disable_uses_original_device_human_journal_and_current_noop'
PROTECTED = 'deploy/router/bootstrap.toml'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
READS = []
assert not E.exists()
E.mkdir()


def git(*args):
    command = ['git', '-c', 'core.fsmonitor=false', *args]
    proc = subprocess.Popen(command, cwd=R, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = proc.communicate()
    READS.append({'command': command, 'pid': proc.pid, 'exit': proc.returncode, 'stdout_sha256': SHA(out), 'stderr_sha256': SHA(err)})
    assert proc.returncode == 0, (args, proc.returncode)
    return out


def source(name):
    assert name != PROTECTED and not name.startswith('/') and '..' not in name.split('/')
    return git('show', H + ':' + name)


def load(path, expected=None):
    raw = path.read_bytes()
    if expected:
        assert SHA(raw) == expected, path
    return json.loads(raw)


def names_of(arg):
    value = ast.literal_eval(arg)
    if isinstance(value, str):
        names = [item.strip() for item in value.split(',')]
    else:
        assert isinstance(value, list | tuple)
        names = list(value)
    assert names and all(isinstance(name, str) and name and name != 'request' for name in names)
    assert len(names) == len(set(names))
    return names


def parameters(node):
    result = []
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert len(decorator.args) == 2
            rows = decorator.args[1]
            assert isinstance(rows, ast.List | ast.Tuple) and rows.elts and not any(isinstance(row, ast.Starred) for row in rows.elts)
            result.append({'names': names_of(decorator.args[0]), 'rows': len(rows.elts),
                           'literal_values_AST': [ast.dump(row, include_attributes=False) for row in rows.elts]})
    return result


def inventory():
    result = {}
    for item in git('ls-tree', '-r', '-z', H).split(b'\0'):
        if item:
            meta, name = item.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split()
            result[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'git_blob': oid}
    assert len(result) == 2543 and PROTECTED not in result
    return result


try:
    assert git('rev-parse', H + '^{tree}').decode().strip() == T
    metadata_before = inventory()
    cp_path = Q / 'disable-author-v1/checkpoint-003-final-source7/CHECKPOINT.json'
    cp = load(cp_path, '024f5344e53fce142e7e060ec13bbc70e3077facb7ed0ed886499d199981bceb')
    catalogue_path = Q / 'disable-author-v1/FINAL_SELECTORS.json'
    catalogue = load(catalogue_path, 'f40d284d02a390d76e48f7942b60351a55083c6aefaec62c6eeeae9e446ac0bc')
    proof_path = Q / 'disable-author-v1/FINAL_PROOF.json'
    proof = load(proof_path, '9535658689797e1ddd79e098f1e5910f6b6a3bded4ae1d23908173f9a2be8348')
    review_path = Q / 'integrated-review-v1/DISABLE_FINAL7_SOURCE_REVIEW.json'
    review = load(review_path, 'd580c537eb85f0ed979448f85b4a84e4f1124a648b576727df9cb62f035ca321')
    assert cp['source_pins'] == review['source_pins'] and len(cp['source_pins']) == 7
    pg_path = Q / 'disable-current-pregate-v1/RESULT.json'
    pg = load(pg_path, '5f63f4c4e8c79e7574ba5cef9c71fc1e47a56d69cd1ffd727743bc32943a8ac5')
    assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['git_metadata_count'] == pg['physical_included_count'] == 2543
    assert len(pg['actual_affected_paths']) == 67 and pg['included_RAW_and_all_metadata_before_after_exact']
    capture = load(Q / 'disable-current-pregate-v1/AFTER.json', pg['after_sha256'])
    assert capture == load(Q / 'disable-current-pregate-v1/BEFORE.json')
    assert all(capture['files'][name]['git_blob'] == row['git_blob'] and capture['files'][name]['mode'] == row['mode'] for name, row in metadata_before.items())
    groups = {'new54': catalogue['new'], 'old_affected_HTTP52': catalogue['old52'], 'changed_old_architecture34': catalogue['affected_original_architecture']}
    expected = {'new54': (15, 54), 'old_affected_HTTP52': (26, 52), 'changed_old_architecture34': (4, 34)}
    cache = {}
    trees = {}
    checked = {}
    union = []
    for group, rows in groups.items():
        assert (len(rows), sum(row['literal_cases'] for row in rows)) == expected[group]
        for row in rows:
            selector = row['selector']
            match = re.fullmatch(r'(tests/[A-Za-z0-9_/]+\.py)::(test_[A-Za-z0-9_]+)', selector)
            assert match and selector not in checked
            filename, function_name = match.groups()
            if filename not in cache:
                cache[filename] = source(filename)
                trees[filename] = ast.parse(cache[filename].decode('utf-8'), filename=filename)
                assert SHA(cache[filename]) == capture['files'][filename]['sha256']
            functions = [node for node in trees[filename].body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == function_name]
            assert len(functions) == 1
            node = functions[0]
            assert node.lineno == row['line'], (selector, node.lineno, row['line'])
            params = parameters(node)
            assert params == row['parameters'], selector
            cases = math.prod(param['rows'] for param in params)
            assert cases == row['literal_cases']
            checked[selector] = {'group': group, 'literal_cases': cases, 'parameter_names': [p['names'] for p in params],
                                 'literal_parameter_rows': [p['rows'] for p in params],
                                 'parameters_AST_sha256': SHA(json.dumps(params, sort_keys=True).encode()),
                                 'function_AST_sha256': SHA(ast.dump(node, include_attributes=False).encode()),
                                 'frozen_file_sha256': SHA(cache[filename]), 'line': node.lineno}
            union.append(selector)
    assert len(union) == len(set(union)) == 45 and sum(row['literal_cases'] for row in checked.values()) == 140
    for tree in trees.values():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
                names_of(node.args[0])
    healthy_path = Q / 'disable-healthy1-preparation-v1/DIAG-P6-DISABLE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json'
    healthy = load(healthy_path, 'fae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8')
    healthy_summary = load(healthy_path.parent / 'actual-results/summary.json', healthy['actual_artifacts']['summary.json']['sha256'])
    healthy_snapshot_count = healthy_summary['steps']['snapshot']['files']
    assert healthy_snapshot_count == 2544
    start = load(healthy_path.parent / 'START.json')
    assert healthy['head'] == H and healthy['tree'] == T and healthy['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert healthy['exit'] == 0 and healthy['verdict'] == 'GREEN' and healthy['outcomes'] == {'passed': 1}
    assert start['command'][start['command'].index('--') + 1:] == [HEALTHY]
    assert checked[HEALTHY]['literal_cases'] == 1 and checked[HEALTHY]['group'] == 'new54'
    selected = [selector for selector in union if selector != HEALTHY]
    assert len(selected) == len(set(selected)) == 44 and sum(checked[s]['literal_cases'] for s in selected) == 139
    source_and_dependencies = dict(cp['source_pins'])
    source_and_dependencies.update(proof['fixed_dependencies'])
    assert PROTECTED not in source_and_dependencies
    bound_before = {name: SHA(source(name)) for name in source_and_dependencies}
    assert bound_before == source_and_dependencies
    frozen_plans_before = {}
    canonical_plans_before = {}
    for name, pin in proof['plan_pins'].items():
        frozen_plans_before[name] = SHA((R / name).read_bytes()) if name.startswith('.cache/') else SHA(source(name))
        canonical_plans_before[name] = SHA((R / name).read_bytes())
        assert frozen_plans_before[name] == canonical_plans_before[name] == pin, name
    authority = {name: SHA(source(name)) for name in ['docs/spec/master-prompt.md', 'docs/spec/dev-error-protection.md']}
    assert all(SHA((R / name).read_bytes()) == pin for name, pin in authority.items())
    tool_pins = {
        '_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
        '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
        '_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py': '4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2',
        '_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py': '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267',
        '_wf/codex-01a187fc/archive_current_bounded_x86.py': 'da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c',
    }
    assert {name: SHA((R / name).read_bytes()) for name in tool_pins} == tool_pins
    actual2_path = Q / 'normal66-final-doccarrier-v1/leg-a-v1/PRE-P6-PORTAL-HTTP66-A/ROOT_ACTUAL_RESULT.json'
    actual2 = load(actual2_path, 'f8c61256a8fe2e4430b5cb86ed970f24b54ec51957b2b2ce95183fe9b08692c4')
    diagnosis_path = Q / 'normal66-final-doccarrier-v1/actual2-source-diagnosis-v1/DIAGNOSIS.json'
    diagnosis = load(diagnosis_path, '575cbbba981979e498fd8d2fcc23daa2a91b99b4995a71f1b42fe831ab0da583')
    debt_ids = [row['id'] for row in actual2['failures']]
    assert debt_ids == diagnosis['actual_failed_ids'] and not set(debt_ids) & set(selected)
    trip_tree = trees['tests/architecture/test_tripwires.py']
    debt_nodes = {}
    for selector in debt_ids:
        nodes = [n for n in trip_tree.body if isinstance(n, ast.FunctionDef) and n.name == selector.split('::')[1]]
        assert len(nodes) == 1
        debt_nodes[selector] = {'line_in_frozen666': nodes[0].lineno, 'AST_sha256': SHA(ast.dump(nodes[0], include_attributes=False).encode())}
    init_raw = source('src/trader_dash/__init__.py')
    app_raw = source('src/trader_dash/app.py')
    app_tree = ast.parse(app_raw.decode())
    bare_calls = [n.lineno for n in app_tree.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                  and isinstance(n.value.func, ast.Name) and n.value.func.id == 'http_source_declarations']
    missing_plans = [name for name in ['.cache/linux-design/PLAN.md', '.cache/brain-design/PLAN.md'] if name not in init_raw.decode()]
    assert len(bare_calls) == 1 and len(missing_plans) == 2
    # Re-read all actual source/dependency/cache/authority/tool inputs before sealing.
    bound_after = {name: SHA(source(name)) for name in source_and_dependencies}
    frozen_plans_after = {name: SHA((R / name).read_bytes()) if name.startswith('.cache/') else SHA(source(name)) for name in proof['plan_pins']}
    canonical_plans_after = {name: SHA((R / name).read_bytes()) for name in proof['plan_pins']}
    assert bound_after == bound_before and frozen_plans_after == frozen_plans_before and canonical_plans_after == canonical_plans_before
    assert {name: SHA((R / name).read_bytes()) for name in tool_pins} == tool_pins
    assert {name: SHA(source(name)) for name in authority} == authority
    assert all(SHA((R / name).read_bytes()) == pin for name, pin in authority.items())
    assert inventory() == metadata_before
    package_inputs = {name: row['sha256'] for name, row in capture['files'].items() if name.startswith(('tests/architecture/', 'src/trader_safebox/data/', 'deploy/router/brain_root_policy.py')) or name.endswith(('/__init__.py', '.lock')) or name in {'pyproject.toml', 'pytest.ini', 'mypy.ini', '.python-version'}}
    selected_raw = (json.dumps(selected, indent=2) + '\n').encode()
    qualification = {
        'utc': datetime.now(timezone.utc).isoformat(), 'status': 'PREPARED_FROZEN_AST_139_RUNTIME_HOLD_SHAREDINPUTDEBT',
        'head': H, 'tree': T, 'Git_tracked_count': 2543, 'original_healthy_runner_snapshot_count': healthy_snapshot_count,
        'count_note': 'Runner snapshot2544 includes runner metadata; it is not Git tracked source count2543.',
        'catalogue_sha256': SHA(catalogue_path.read_bytes()), 'checkpoint_sha256': SHA(cp_path.read_bytes()),
        'source_review_sha256': SHA(review_path.read_bytes()), 'original_PG_sha256': SHA(pg_path.read_bytes()),
        'union_components': {name: {'functions': expected[name][0], 'literal_cases': expected[name][1]} for name in groups},
        'union_before_exclusion': {'functions': 45, 'literal_cases': 140},
        'excluded': {'selector': HEALTHY, 'literal_cases': 1, 'actual_ROOT': SHA(healthy_path.read_bytes()), 'receipt_head_unchanged': H},
        'selection': {'plain_function_selectors': 44, 'literal_cases': 139, 'bracket_selectors': False, 'all_catalogue_parameter_AST_rows_exact': True,
                      'literal_reserved_request_absent': True, 'all_selected_source_file_parametrize_names_checked': True,
                      'counts_are_AST_prospective_not_native_collection_or_passed_IDs': True, 'selectors_sha256': SHA(selected_raw)},
        'selected_function_proof': {s: checked[s] for s in selected},
        'source_and_fixed_dependencies_before': bound_before, 'source_and_fixed_dependencies_after': bound_after,
        'frozen_plan_pins_before': frozen_plans_before, 'frozen_plan_pins_after': frozen_plans_after,
        'canonical_plan_pins_before': canonical_plans_before, 'canonical_plan_pins_after': canonical_plans_after,
        'master_dev_error_before_after': authority, 'package_grant_config_frozen_PG_pins': package_inputs,
        'tool_pins_before_after': tool_pins, 'full_frozen_Git_metadata_before_after_exact': True,
        'SHAREDINPUTDEBT': {'actual_HTTP_source': actual2['head'], 'actual_HTTP_ROOT': SHA(actual2_path.read_bytes()),
            'actual_outcomes': actual2['outcomes'], 'raw_sha256': actual2['actual_artifacts']['pytest-A.log']['sha256'],
            'diagnosis_sha256': SHA(diagnosis_path.read_bytes()), 'earliest_global_architecture_selectors': debt_ids,
            'debt_selectors_are_antecedents_not_silently_appended_to139': True, 'frozen666_debt_function_AST': debt_nodes,
            'static_inherited_source_observation_not_executed_new_scanner': {'init_missing_exact_plan_literals': missing_plans, 'app_module_bare_declaration_call_lines': bare_calls,
                'init_sha256': SHA(init_raw), 'app_sha256': SHA(app_raw)},
            'disposition': 'Known actual upstream architecture RED has not been cured on666; do not schedule139 on inputs immediately invalidated by the pending qualified HTTP app/init repair.'},
        'runtime_authorized': False, 'runtime_dispatch_or_tests_containers_scanner_performed': False,
        'next': 'Root first qualifies HTTP app/init repair, preserves original safe-operand provenance and architecture oracles, ordinarily integrates the exact dependency into197 and freezes new H/T/count. Only then compare actual source/package/grant/config/plan deltas, qualify shared global architecture debt, derive new/changed/invalidated function scope and revalidate literal selectors/counts against that actual frozen source before any release.',
        'future_scope_limit': 'This44-function139-case array is bound only to666. No precise post-merge affected scope/count or blanket replay is claimed; keep prior healthy1 fae on666 and all previous12608 passes on their original source. A future changed healthy dependency needs an explicit finite input bridge or measured affected control, never automatic acceptance transfer or automatic whole replay.',
        'ownership': 'Root owns DisableW/main coordination; SBox author owns claimed HTTP repair. This action wrote ignored workflow/evidence only, no W/Git/HF/source edits.',
        'protected_access': 'Only Git ls-tree metadata of frozen666; protected path absent. Never stat/read/hash protected bootstrap.',
        'phase_native_default_cohort_merge_release_deploy': 'OPEN; realaccounts BLOCKED P7P8',
        'git_read_process_results': READS,
    }
    (E / 'SELECTORS.json').write_bytes(selected_raw)
    (E / 'QUALIFICATION.json').write_bytes((json.dumps(qualification, indent=2, ensure_ascii=False) + '\n').encode())
    print(json.dumps({'status': qualification['status'], 'functions': 44, 'literal_cases': 139,
                      'selectors_sha256': SHA(selected_raw), 'qualification_sha256': SHA((E / 'QUALIFICATION.json').read_bytes()), 'runtime': 'HOLD'}))
except BaseException as exc:
    (E / 'FAILURE.json').write_bytes((json.dumps({'status': 'READ_ONLY_PREPARATION_REFUSED_NO_RUNTIME_OR_SOURCE_ACTION',
        'type': type(exc).__name__, 'message': str(exc), 'git_read_process_results': READS}, indent=2) + '\n').encode())
    raise

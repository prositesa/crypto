"""Root bounded measurement through the unchanged shared receipt tool."""
from pathlib import Path
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')

def extended_io(path, root=R / '.cache'):
    raw = str(path)
    if raw.startswith('\\\\?\\'):
        raw = raw[4:]
    normal = Path(raw)
    assert root.is_absolute() and root.is_relative_to(R) and '..' not in root.parts
    assert normal.is_absolute() and normal.is_relative_to(root) and '..' not in normal.parts
    return Path('\\\\?\\' + str(normal)) if sys.platform == 'win32' else normal

assert len(sys.argv) == 7
pg_rel, work_name, label, mode, leg, selector_rel = sys.argv[1:]
assert re.fullmatch('[a-z0-9-]+', work_name)
assert re.fullmatch('[A-Z0-9-]+', label)
assert mode in {'pytest', 'router-pytest'} and leg in {'A', 'B'}
P = extended_io(R / pg_rel, R / '.cache/p6-full-closure')
S = extended_io(R / selector_rel, R / '.cache/p6-full-closure')
pg = json.loads((P / 'RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
HEAD, TREE = pg['head'], pg['tree']
expected_count = pg['git_metadata_count']
F = R / '.claude/worktrees' / work_name
N = S.parent / label
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda data: hashlib.sha256(data).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
assert not F.exists() and not N.exists()
selectors = json.loads(S.read_bytes())
assert isinstance(selectors, list) and selectors and len(set(selectors)) == len(selectors)

# Exact frozen failed23 contract; no other selector array or parameter exception is admitted.
FAILED23_SOURCE_PINS = {'tests/unit/brain/test_pack_store.py': '7fe09f840be4ff99f979ca6194a02a070a5987ab433c502f75607372afbf836c', 'tests/unit/service/test_brain_account_production.py': '081902809a4334768e1466113c64c96e8a2b092b0350f77003aa0f5fa46f880c', 'tests/unit/service/test_brain_context_startup_recovery.py': 'f47ec3d5328cae61874ce03550962cbd8ca429c1539fb8c226082839a2cbef0e', 'tests/unit/service/test_brain_installation_refresh.py': '4867b1948a55fcc5030c7e5b640f53c235fa40392e1fcd1641904b28d32cb9cd'}
FAILED23_PROFILES = {'tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure': {'parameter': 'failure', 'literal_values': [False, True], 'native_types': ['bool', 'bool'], 'case_ids': ['tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[False]', 'tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[True]']}, 'tests/unit/service/test_brain_account_production.py::test_factory_owns_one_real_context_publisher_and_releases_all_locks': {'parameter': None, 'literal_values': [], 'native_types': [], 'case_ids': ['tests/unit/service/test_brain_account_production.py::test_factory_owns_one_real_context_publisher_and_releases_all_locks']}, 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners': {'parameter': 'cut', 'literal_values': ['reader', 'publisher', 'settings', 'admin', 'server', 'bind-login', 'bind-call'], 'native_types': ['str', 'str', 'str', 'str', 'str', 'str', 'str'], 'case_ids': ['tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[reader]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[publisher]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[settings]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[admin]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[server]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[bind-login]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[bind-call]']}, 'tests/unit/service/test_brain_account_production.py::test_actual_admin_fsync_context_then_relay_and_durable_reopen': {'parameter': 'rollover', 'literal_values': [False, True], 'native_types': ['bool', 'bool'], 'case_ids': ['tests/unit/service/test_brain_account_production.py::test_actual_admin_fsync_context_then_relay_and_durable_reopen[False]', 'tests/unit/service/test_brain_account_production.py::test_actual_admin_fsync_context_then_relay_and_durable_reopen[True]']}, 'tests/unit/service/test_brain_account_production.py::test_fsynced_admin_publication_refusal_has_zero_start_and_retains_exact_lineage': {'parameter': 'failure', 'literal_values': ['native-identity', 'context-write'], 'native_types': ['str', 'str'], 'case_ids': ['tests/unit/service/test_brain_account_production.py::test_fsynced_admin_publication_refusal_has_zero_start_and_retains_exact_lineage[native-identity]', 'tests/unit/service/test_brain_account_production.py::test_fsynced_admin_publication_refusal_has_zero_start_and_retains_exact_lineage[context-write]']}, 'tests/unit/service/test_brain_account_production.py::test_actual_unlink_retirement_debt_relays_cancel_but_never_applied_and_releases_owners': {'parameter': None, 'literal_values': [], 'native_types': [], 'case_ids': ['tests/unit/service/test_brain_account_production.py::test_actual_unlink_retirement_debt_relays_cancel_but_never_applied_and_releases_owners']}, 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_restart_revokes_durable_login_before_admission_and_new_human_start': {'parameter': 'rollover', 'literal_values': [False, True], 'native_types': ['bool', 'bool'], 'case_ids': ['tests/unit/service/test_brain_context_startup_recovery.py::test_factory_restart_revokes_durable_login_before_admission_and_new_human_start[False]', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_restart_revokes_durable_login_before_admission_and_new_human_start[True]']}, 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation': {'parameter': 'guard', 'literal_values': ['admin-lineage', 'add-lineage', 'session', 'foreign-alias', 'malformed'], 'native_types': ['str', 'str', 'str', 'str', 'str'], 'case_ids': ['tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation[admin-lineage]', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation[add-lineage]', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation[session]', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation[foreign-alias]', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation[malformed]']}, 'tests/unit/service/test_brain_installation_refresh.py::test_real_signin_source_withdrawal_keeps_health_and_no_unowned_permit': {'parameter': 'withdrawal', 'literal_values': ['after-admin-fsync', 'after-context-publication'], 'native_types': ['str', 'str'], 'case_ids': ['tests/unit/service/test_brain_installation_refresh.py::test_real_signin_source_withdrawal_keeps_health_and_no_unowned_permit[after-admin-fsync]', 'tests/unit/service/test_brain_installation_refresh.py::test_real_signin_source_withdrawal_keeps_health_and_no_unowned_permit[after-context-publication]']}, 'tests/unit/service/test_brain_installation_refresh.py::test_real_unstarted_retirement_permission_failure_latches_debt_without_start': {'parameter': None, 'literal_values': [], 'native_types': [], 'case_ids': ['tests/unit/service/test_brain_installation_refresh.py::test_real_unstarted_retirement_permission_failure_latches_debt_without_start']}, 'tests/unit/service/test_brain_installation_refresh.py::test_unstarted_retirement_refuses_owned_sid_and_preserves_foreign_sid_permit': {'parameter': None, 'literal_values': [], 'native_types': [], 'case_ids': ['tests/unit/service/test_brain_installation_refresh.py::test_unstarted_retirement_refuses_owned_sid_and_preserves_foreign_sid_permit']}}
FAILED23_TYPED = {'tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[False]': {'scope': 'tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure', 'selected_id': 'False'}, 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[settings]': {'scope': 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners', 'selected_id': 'settings'}, 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[admin]': {'scope': 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners', 'selected_id': 'admin'}, 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[server]': {'scope': 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners', 'selected_id': 'server'}, 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[bind-login]': {'scope': 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners', 'selected_id': 'bind-login'}, 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[bind-call]': {'scope': 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners', 'selected_id': 'bind-call'}}
FAILED23_SELECTORS = ['tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[False]', 'tests/unit/service/test_brain_account_production.py::test_factory_owns_one_real_context_publisher_and_releases_all_locks', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[settings]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[admin]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[server]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[bind-login]', 'tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[bind-call]', 'tests/unit/service/test_brain_account_production.py::test_actual_admin_fsync_context_then_relay_and_durable_reopen', 'tests/unit/service/test_brain_account_production.py::test_fsynced_admin_publication_refusal_has_zero_start_and_retains_exact_lineage', 'tests/unit/service/test_brain_account_production.py::test_actual_unlink_retirement_debt_relays_cancel_but_never_applied_and_releases_owners', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_restart_revokes_durable_login_before_admission_and_new_human_start', 'tests/unit/service/test_brain_context_startup_recovery.py::test_factory_startup_holds_unproven_login_without_admission_or_file_mutation', 'tests/unit/service/test_brain_installation_refresh.py::test_real_signin_source_withdrawal_keeps_health_and_no_unowned_permit', 'tests/unit/service/test_brain_installation_refresh.py::test_real_unstarted_retirement_permission_failure_latches_debt_without_start', 'tests/unit/service/test_brain_installation_refresh.py::test_unstarted_retirement_refuses_owned_sid_and_preserves_foreign_sid_permit']
assert mode == 'pytest' and leg == 'A'
assert sha(S.read_bytes()) == 'bffc16559f0fd4439f0e14dccc972542fe0956929796753193e3db8ca883faed'
assert selectors == FAILED23_SELECTORS
assert sha((R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-startup-formal54-v1/failed23-fixture-repair-v1/CHECKPOINT.json').read_bytes()) == '715d87716fe5a982bebf1685a1f8998e9e76055b01befd706b693d40b72e3e73'
N.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)

page_preflight = None
page_importers = {'tests/unit/service/test_native_paper_market_refresh.py', 'tests/unit/service/test_native_paper_order_records.py', 'tests/unit/service/test_native_paper_primary_observed.py', 'tests/unit/service/test_native_paper_operating_recovery.py'}
if any(selector.split('::')[0] in page_importers for selector in selectors):
    page_guard = R / '_wf/codex-01a187fc/page_source_pin_preflight.py'
    page_namespace = {'__name__': '_root_frozen_page_preflight'}
    exec(compile(page_guard.read_text(encoding='utf-8'), str(page_guard), 'exec'), page_namespace)
    page_preflight = page_namespace['validate_page_pins'](F)
    page_preflight['guard_sha256'] = sha(page_guard.read_bytes())

# Reuse the exact already-qualified public RAW/index capture; no protected file access.
capture_path = R / '_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py'
CAPTURE_SHA = '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267'
capture_source_bytes = capture_path.read_bytes()
assert sha(capture_source_bytes) == CAPTURE_SHA
source = ast.parse(capture_source_bytes.decode('utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
import stat
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-current-public-source-capture>', 'exec'), namespace)
capture = namespace['capture']
assert sha(capture_path.read_bytes()) == CAPTURE_SHA
before = capture()
assert sha(capture_path.read_bytes()) == CAPTURE_SHA
saved_after_bytes = (P / 'AFTER.json').read_bytes()
assert sha(saved_after_bytes) == pg['after_sha256']
assert before == json.loads(saved_after_bytes)
assert all(before['files'][name]['sha256'] == pin for name, pin in FAILED23_SOURCE_PINS.items())
seen = {}
directory_AST_inputs = {}
literal_parameter_inputs = {}
for selector in selectors:
    assert isinstance(selector, str) and not selector.startswith('-')
    parts = selector.split('::')
    name = parts[0]
    selected_parameter = None
    failed23_parameter = FAILED23_TYPED.get(selector)
    if failed23_parameter is not None:
        assert len(parts) == 2
        assert selector in FAILED23_SELECTORS
        assert before['files'][name]['sha256'] == FAILED23_SOURCE_PINS[name]
        parts[-1] = failed23_parameter['scope'].split('::')[1]
    if '[' in parts[-1]:
        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\[(schedule)\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
        assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
        parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
    assert name.startswith('tests/') and '..' not in name.split('/')
    assert name != PROTECTED
    if not name.endswith('.py'):
        assert len(parts) == 1 and name in pg['actual_affected_paths']
        literal_inputs = sorted(path for path in before['files'] if path.startswith(name.rstrip('/') + '/') and path.endswith('.py'))
        assert literal_inputs
        directory_AST_inputs[name] = literal_inputs
        for literal_input in literal_inputs:
            seen.setdefault(literal_input, ast.parse((F / literal_input).read_text(encoding='utf-8')))
        continue
    tree = seen.setdefault(name, ast.parse((F / name).read_text(encoding='utf-8')))
    node = tree
    for literal in parts[1:]:
        assert re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', literal)
        matches = [item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and item.name == literal]
        assert len(matches) == 1, selector
        node = matches[0]
    failed23_scope = name + '::' + parts[-1]
    assert failed23_scope in FAILED23_PROFILES and isinstance(node, ast.FunctionDef)
    expected_profile = FAILED23_PROFILES[failed23_scope]
    assert before['files'][name]['sha256'] == FAILED23_SOURCE_PINS[name]
    failed23_calls = [item for item in node.decorator_list if isinstance(item, ast.Call)
                      and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize']
    if expected_profile['parameter'] is None:
        assert not failed23_calls and failed23_parameter is None
    else:
        assert len(failed23_calls) == 1
        failed23_call = failed23_calls[0]
        assert len(failed23_call.args) == 2 and not failed23_call.keywords
        assert ast.literal_eval(failed23_call.args[0]) == expected_profile['parameter']
        assert isinstance(failed23_call.args[1], ast.List)
        failed23_values = ast.literal_eval(failed23_call.args[1])
        assert type(failed23_values) is list and failed23_values == expected_profile['literal_values']
        assert [type(value).__name__ for value in failed23_values] == expected_profile['native_types']
        failed23_ids = [failed23_scope + '[' + str(value) + ']' for value in failed23_values]
        assert failed23_ids == expected_profile['case_ids']
        if failed23_parameter is not None:
            assert selector in failed23_ids
            assert selector == failed23_scope + '[' + failed23_parameter['selected_id'] + ']'
        literal_parameter_inputs[selector] = dict(expected_profile, selected_id=failed23_parameter['selected_id'] if failed23_parameter else None, frozen_source_sha256=FAILED23_SOURCE_PINS[name])
    if selected_parameter is not None:
        assert isinstance(node, ast.FunctionDef)
        decorators = [item for item in node.decorator_list if isinstance(item, ast.Call)
                      and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize']
        assert len(decorators) == 1 and not decorators[0].keywords
        args = decorators[0].args
        assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
        assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
        literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
for tree in seen.values():
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize' and call.args:
            arg = call.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert 'request' not in {item.strip() for item in arg.value.split(',')}
            elif isinstance(arg, (ast.List, ast.Tuple)):
                assert all(not (isinstance(item, ast.Constant) and item.value == 'request') for item in arg.elts)

command = [mode, '--leg', leg, '--label', label, '--', *selectors]
if literal_parameter_inputs:
    (N / 'LITERAL_PARAMETERS.json').write_text(json.dumps(literal_parameter_inputs, indent=2) + '\n', encoding='utf-8')
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': label, 'command': command, 'selectors_literal_AST_validated': True, 'directory_AST_inputs': directory_AST_inputs, 'no_reserved_literal_request': True, 'page_source_pin_preflight': page_preflight, 'pregate_result_sha256': sha((P / 'RESULT.json').read_bytes()), 'wrapper_sha256': WSHA, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), label, '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_BOUNDED_DIAGNOSTIC_RUNNING', label, child.pid, flush=True)
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = (before == after and sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
         and sha(capture_path.read_bytes()) == CAPTURE_SHA
         and sha((P / 'AFTER.json').read_bytes()) == pg['after_sha256'])
result = {'head': HEAD, 'label': label, 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': exact, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'status': 'TERMINAL_OUTER_CHECK_ACTUAL_RECEIPT_AND_SUMMARY'}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL', json.dumps(result), flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)

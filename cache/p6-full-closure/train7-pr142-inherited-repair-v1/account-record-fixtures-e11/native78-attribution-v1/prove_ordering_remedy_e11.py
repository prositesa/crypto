from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
W = ROOT / '.claude/worktrees/p6-private-vault-migration-source'
Q = ROOT / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
BEFORE = '6a7b771bcb8ac91d0c642a925f8c6f17a7b59189'
ADMIN = 'src/trader/sys/service/brain_admin.py'
OPERATION = 'src/trader/sys/service/brain_account_operation.py'
TEST = 'tests/unit/service/test_brain_account_status.py'
NEW_TESTS = {
    'test_signout_retains_human_intent_before_actual_pending_status_retirement',
    'test_signout_status_unlink_failure_retains_unknown_without_run',
}


def old(path: str) -> bytes:
    return subprocess.check_output(['git', '-C', str(W), 'show', f'{BEFORE}:{path}'])


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def function(tree: ast.Module, cls: str, name: str) -> ast.FunctionDef:
    owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    return next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == name)


def direct_call(node: ast.AST, text: str) -> bool:
    return isinstance(node, ast.Expr) and ast.unparse(node.value) == text


admin_before = ast.parse(old(ADMIN).decode('utf-8'))
admin_now = ast.parse((W / ADMIN).read_text(encoding='utf-8'))
admin_inverse = copy.deepcopy(admin_now)
action = function(admin_inverse, 'BrainAdmin', '_action')
targets = [n for n in ast.walk(action) if isinstance(n, ast.Assign) and ast.unparse(n.value) == 'operations.prepare(native, entry)']
assert len(targets) == 1
parents = [n for n in ast.walk(action) if isinstance(getattr(n, 'body', None), list) and targets[0] in n.body]
assert len(parents) == 1
block = parents[0].body
block.insert(block.index(targets[0]), ast.parse('runtime.revoke_account_controls(provider, account)').body[0])
assert dump(admin_inverse) == dump(admin_before)

op_before = ast.parse(old(OPERATION).decode('utf-8'))
op_now = ast.parse((W / OPERATION).read_text(encoding='utf-8'))
op_inverse = copy.deepcopy(op_now)
prepare = function(op_inverse, 'AccountOperationOwner', 'prepare')
tries = [n for n in prepare.body if isinstance(n, ast.Try)]
assert len(tries) == 1
call_text = "self.runtime.revoke_account_controls(provider, cast('str', account))"
assert direct_call(tries[0].body[0], call_text)
assert len([n for n in ast.walk(op_inverse) if direct_call(n, call_text)]) == 1
tries[0].body.pop(0)
assert dump(op_inverse) == dump(op_before)
actual_prepare = function(op_now, 'AccountOperationOwner', 'prepare')
intent_index = next(i for i, n in enumerate(actual_prepare.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'intent' for t in n.targets))
try_index = next(i for i, n in enumerate(actual_prepare.body) if isinstance(n, ast.Try))
assert intent_index + 1 == try_index
assert 'self._journal.append' in ast.unparse(actual_prepare.body[intent_index])
assert 'self._pending[operation] = pending' in ast.unparse(actual_prepare.body[try_index])

test_before = ast.parse(old(TEST).decode('utf-8'))
test_now = ast.parse((W / TEST).read_text(encoding='utf-8'))
test_inverse = copy.deepcopy(test_now)
new_functions = [n for n in test_inverse.body if isinstance(n, ast.FunctionDef) and n.name in NEW_TESTS]
assert {n.name for n in new_functions} == NEW_TESTS
test_inverse.body = [n for n in test_inverse.body if n not in new_functions]
new_imports = {'AccountOperationRecordV1', 'ProviderBookState', 'ProviderStateRecord'}
imports = [n for n in test_inverse.body if isinstance(n, ast.ImportFrom) and n.module == 'trader_domain.brain_records']
assert len(imports) == 1
assert new_imports <= {n.name for n in imports[0].names}
imports[0].names = [n for n in imports[0].names if n.name not in new_imports]
assert dump(test_inverse) == dump(test_before)
for tree in (test_now,):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            assert node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
            assert 'request' not in [p.strip() for p in node.args[0].value.split(',')]

agents = (W / 'AGENTS.md').read_bytes()
original_agents = old('AGENTS.md')
lesson = (
    '  (61) When durable admission requires the HUMAN record to be the current journal tip, validate\n'
    '  and retain its INTENT before local cleanup can append state. Retire previous operations before\n'
    '  registering the new pending operation, so cleanup cannot cancel that new operation itself. Keep\n'
    '  exact HUMAN/INTENT lineage and UNKNOWN handling on real cleanup failure; never relax the tip\n'
    '  check or infer physical completion from publication.\n'
).encode('utf-8')
assert agents.count(lesson) == 1
assert agents.replace(lesson, b'', 1) == original_agents
changed = subprocess.check_output(['git', '-C', str(W), 'diff', '--name-only', BEFORE], encoding='utf-8').splitlines()
allowed = {ADMIN, OPERATION, TEST, 'AGENTS.md', 'docs/HANDOFF.md'}
assert set(changed) == allowed, changed

inputs = [
    'src/trader/agent/brain/runtime.py',
    'src/trader/agent/brain/accounts.py',
    'src/trader/agent/brain/journal.py',
    'src/trader/sys/service/brain_account_context.py',
    'src/trader_domain/brain_records.py',
    'src/trader_domain/brain_adminwire.py',
    'src/trader_domain/brain_wire.py',
    'src/trader_domain/brain_specs.py',
    'tests/architecture/rules/scope_brain.py',
    'tests/unit/brain/test_admin_accounts.py',
    'tests/unit/brain/test_admin_account_rules.py',
    'tests/unit/brain/test_admin.py',
    'tests/unit/brain/test_account_operation_current_rpc.py',
]
input_hashes = {}
for path in inputs:
    assert (W / path).is_file(), path
    data = (W / path).read_bytes()
    assert data == old(path), path
    input_hashes[path] = sha(data)

selectors = [
    TEST + '::test_actual_lifecycle_retires_only_its_pending_status_intent[signout]',
    *(TEST + '::' + name for name in sorted(NEW_TESTS)),
    TEST + '::test_real_journal_signout_defeats_old_signin_lineage',
    'tests/unit/brain/test_account_operation_current_rpc.py::test_actual_journal_rejects_unowned_human_lineage_before_any_intent_or_context',
    'tests/unit/brain/test_admin.py::test_actual_prepare_failure_early_unknown_replay_is_deferred_without_dispatch_or_lookup',
]
for selector in selectors:
    path, name = selector.split('::')
    bare = name.split('[')[0]
    tree = ast.parse((W / path).read_text(encoding='utf-8'))
    assert len([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == bare]) == 1

result = {
    'status': 'SOURCE_PREPARATION_ONLY_NATIVE_AFTER_UNRUN',
    'before': BEFORE,
    'claim': 'de9df93cd5c0cd48a7f7d50ee9fe3d00df0fed4b',
    'measured_cause_packet': 'TERMINAL_OBSERVER_6A7B_MEASURED_CAUSE_E11.json',
    'source_sha256': {path: sha((W / path).read_bytes()) for path in sorted(allowed - {'docs/HANDOFF.md'})},
    'inverse_proof': {
        'WHOLE_admin_module_after_reinserting_only_caller_revoke': True,
        'WHOLE_operation_module_after_removing_only_first_try_revoke': True,
        'WHOLE_test_module_after_removing_only_two_new_tests_and_three_imports': True,
        'AGENTS_byte_inverse_outside_only_Rule61': True,
        'all_other_product_config_deploy_dependency_files_byte_exact': True,
        'actual_INTENT_append_immediately_before_existing_try_revoke_and_before_new_pending': True,
    },
    'new_test_ast_sha256': {n.name: sha(dump(n).encode('utf-8')) for n in new_functions},
    'qualified_unchanged_inputs': input_hashes,
    'grant_schema_pin_disposition': 'No grant/schema/old static policy mutation. Actual rg source refs are scope_brain exact original import grant and test_admin_accounts constructor/enum/source-census assertions, unchanged. Current default pregate must judge additional suppliers; no blind pin rewrite.',
    'initial_explicit_selectors': selectors,
    'native_after': 'UNRUN. Further actual affected physical signout/remove/cancel/recovery selectors to be qualified by current all-owner graph before Root dispatch; no prior4/73/385 replay by default.',
    'statics': {'ruff': {'chunk': '1bbf18', 'exit': 0}, 'format': {'chunk': 'd4f9ed', 'exit': 0}, 'mypy3': {'chunk': 'fac223', 'exit': 0}},
    'limits': 'Actual journal/files original publication DATA controls; no fake terminalCLI completion, realUID/Root/transport proof, wholephase/fullgate/ARM/merge acceptance.',
}
out = Q / 'ORDERING_REMEDY_SOURCE_PROOF_E11.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'files': len(allowed), 'new_tests': sorted(NEW_TESTS)}, indent=2))

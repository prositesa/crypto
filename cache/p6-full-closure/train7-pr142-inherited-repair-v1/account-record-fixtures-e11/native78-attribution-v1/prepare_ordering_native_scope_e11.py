import ast
import hashlib
import json
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
groups = {
    'tests/unit/service/test_brain_account_status.py': [
        'test_actual_lifecycle_retires_only_its_pending_status_intent[signout]',
        'test_signout_retains_human_intent_before_actual_pending_status_retirement',
        'test_signout_status_unlink_failure_retains_unknown_without_run',
        'test_real_journal_signout_defeats_old_signin_lineage',
    ],
    'tests/unit/brain/test_admin.py': [
        'test_absent_owner_capabilities_do_not_fabricate_auth_or_dispatch',
        'test_identical_human_replay_queues_distinct_lookup_without_new_human_or_effect',
        'test_identical_human_unknown_lookup_without_current_runner_is_held_without_queue',
        'test_known_late_unknown_human_replay_emits_no_lookup_or_run_and_keeps_debt',
        'test_actual_admin_retained_known_result_requires_full_sealed_operation_lineage',
        'test_actual_prepare_failure_early_unknown_replay_is_deferred_without_dispatch_or_lookup',
    ],
    'tests/unit/brain/test_admin_accounts.py': [
        'test_cancel_and_signout_journal_first_then_relay_and_need_sign_in',
        'test_crash_between_record_and_effect_leaves_the_record_without_any_effect',
        'test_each_admin_effect_starts_only_after_its_record_is_durable',
        'test_every_account_scoped_record_carries_the_terms_chip_shown',
    ],
    'tests/unit/brain/test_admin_account_rules.py': [
        'test_signout_without_a_runner_is_refused_before_the_journal',
        'test_signout_drops_the_signed_out_accounts_canary',
    ],
    'tests/unit/brain/test_account_operation_current_rpc.py': [
        'test_actual_journal_rejects_unowned_human_lineage_before_any_intent_or_context',
        'test_retirement_failure_is_visible_after_original_runtime_cleanup',
        'test_native_permits_retire_before_real_journal_io_refusal_and_c_is_attempted',
        'test_retirement_retry_is_not_shortcircuited_by_local_revocation',
        'test_old_retirement_never_deletes_newer_current_and_rejects_read_barrier_swap',
        'test_recovery_retires_native_permit_before_unknown_journal_append',
    ],
}
manifest = {}
selectors = []
for path, names in groups.items():
    data = (w / path).read_bytes()
    tree = ast.parse(data.decode('utf-8'))
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    nodes = {}
    for name in names:
        bare = name.split('[')[0]
        assert bare in funcs, (path, name)
        node = funcs[bare]
        if '[' in name:
            assert name.endswith('[signout]')
            assert any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize' and any(isinstance(n, ast.Constant) and n.value == 'signout' for n in ast.walk(d)) for d in node.decorator_list)
        nodes[name] = {'first_line': node.lineno, 'ast_sha256': hashlib.sha256(ast.dump(node, include_attributes=False).encode('utf-8')).hexdigest()}
        selectors.append(path + '::' + name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            assert node.args
            declared = ast.literal_eval(node.args[0])
            names = declared.split(',') if isinstance(declared, str) else declared
            assert isinstance(names, (list, tuple))
            assert all(isinstance(name, str) for name in names)
            assert 'request' not in [name.strip() for name in names]
    manifest[path] = {'sha256': hashlib.sha256(data).hexdigest(), 'functions': nodes}
packet = {
    'status': 'PROPOSED_LITERAL_NATIVE_SCOPE_AST_QUALIFIED_NOT_DISPATCHED',
    'head': 'c7dcde111b50107ad165f474618c384b33471b14',
    'selectors': selectors,
    'literal_functions': len(selectors),
    'selector_manifest': manifest,
    'purpose': 'Two new actual journal/STATUS controls + original failed public signout ONCE + genuinely affected HUMAN/INTENT physical signout/remove, cancel/retire/recovery and three forged-HUMAN variants; no original diagnostic duplicate.',
    'reuse': 'Prior4 corrected fixturePASS and original73/385 kept. Only old physical-operation controls selected again because actual BrainAdmin._action/AccountOperationOwner.prepare producer inputs changed; no blanket prior73/385/4 replay.',
    'conditions': ['current default pregate clean GREEN and printed full all-owner scope', 'Root coordinated available native slot', 'frozen exact source and official receipt before/after', 'no claim of whole/all-owner/fullgate/ARM/phase acceptance from this bounded scope'],
}
out = q / 'ORDERING_REMEDY_NATIVE_SCOPE_PROPOSAL_E11.json'
out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'functions': len(selectors)}, indent=2))

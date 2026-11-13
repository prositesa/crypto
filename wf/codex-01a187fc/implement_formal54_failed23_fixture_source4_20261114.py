from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-startup-formal54-v1/failed23-fixture-repair-v1'
claim_path = B / 'root-startup-formal54-v1/failed23-fixture-claim-v2/CLAIM.json'
claim = json.loads(claim_path.read_text(encoding='utf-8'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
before_pins = claim['source4_before']
assert len(before_pins) == 4
before = {rel: (W / rel).read_bytes() for rel in before_pins}
assert {rel: sha(raw) for rel, raw in before.items()} == before_pins
assert not E.exists(), 'Preserve existing packet; do not overwrite it'
diagnosis = json.loads((B / 'root-startup-formal54-v1/actual23-fixture-diagnosis-v1/DIAGNOSIS.json').read_text(encoding='utf-8'))
preflight = json.loads((B / 'root-remaining235-v1/failed3-mapping-actual-v1/PREFLIGHT.json').read_text(encoding='utf-8'))
assert len(preflight['source_pins']) == 33
dependencies = {**preflight['source_pins'], **{rel: pin for rel, pin in diagnosis['source']['pins'].items() if rel not in before}}
dependencies['pyproject.toml'] = sha((W / 'pyproject.toml').read_bytes())
assert not set(before_pins) & set(dependencies)
assert {rel: sha((W / rel).read_bytes()) for rel in dependencies} == dependencies
prod = 'tests/unit/service/test_brain_account_production.py'
recovery = 'tests/unit/service/test_brain_context_startup_recovery.py'
refresh = 'tests/unit/service/test_brain_installation_refresh.py'
pack = 'tests/unit/brain/test_pack_store.py'
targets = {
    prod: [
        'test_factory_owns_one_real_context_publisher_and_releases_all_locks',
        'test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners',
        'test_actual_admin_fsync_context_then_relay_and_durable_reopen',
        'test_fsynced_admin_publication_refusal_has_zero_start_and_retains_exact_lineage',
        'test_actual_unlink_retirement_debt_relays_cancel_but_never_applied_and_releases_owners',
    ],
    recovery: [
        'test_factory_restart_revokes_durable_login_before_admission_and_new_human_start',
        'test_factory_startup_holds_unproven_login_without_admission_or_file_mutation',
    ],
    refresh: [
        'test_real_signin_source_withdrawal_keeps_health_and_no_unowned_permit',
        'test_real_unstarted_retirement_permission_failure_latches_debt_without_start',
        'test_unstarted_retirement_refuses_owned_sid_and_preserves_foreign_sid_permit',
    ],
}
after = {}
edit_records = {}
fixture_import = ('from tests.unit.service.test_brain_account_status import (\n'
                  '    status_files as status_files,  # noqa: PLC0414 -- Explicit opt-in pytest fixture re-export.\n'
                  ')\n')
for rel in before:
    text = before[rel].decode('utf-8')
    edits = []
    if rel in (prod, recovery):
        anchor = next(line + '\n' for line in text.splitlines() if line.startswith('from tests.unit.service.test_brain_account_context import files as files'))
        assert text.count(anchor) == 1
        replacement = anchor + fixture_import
        text = text.replace(anchor, replacement, 1)
        edits.append({'old': anchor, 'new': replacement, 'kind': 'canonical_existing_fixture_import'})
    if rel == pack:
        old = ('from tests.unit.service.test_app import settings_at\n'
               'from tests.unit.service.test_brain_account_context import (\n'
               '    files as account_context_files,  # noqa: F401 -- Non-autouse actual-files DATA fixture.\n'
               ')\n')
        new = ('from tests.unit.service.brain_status_fixture import (\n'
               '    owned_status_files as account_context_files,  # noqa: F401 -- Non-autouse actual-files DATA fixture.\n'
               ')\n'
               'from tests.unit.service.test_app import settings_at\n')
        assert text.count(old) == 1
        text = text.replace(old, new, 1)
        edits.append({'old': old, 'new': new, 'kind': 'complete_existing_self_contained_fixture_import_no_files_collision'})
    for name in targets.get(rel, []):
        old = 'def ' + name + '(\n'
        fixture = 'account_context_files' if rel == refresh else 'status_files'
        new = '@pytest.mark.usefixtures("' + fixture + '")\n' + old
        assert text.count(old) == 1
        text = text.replace(old, new, 1)
        edits.append({'old': old, 'new': new, 'kind': 'exact_function_existing_fixture_opt_in', 'function': name})
    after[rel] = text.encode('utf-8')
    inverse = text
    for edit in reversed(edits):
        assert inverse.count(edit['new']) == 1
        inverse = inverse.replace(edit['new'], edit['old'], 1)
    assert inverse.encode('utf-8') == before[rel], rel
    old_tree, new_tree = ast.parse(before[rel].decode('utf-8')), ast.parse(text)
    old_defs = {n.name: n for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    new_defs = {n.name: n for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert old_defs.keys() == new_defs.keys()
    for name, old_node in old_defs.items():
        new_node = new_defs[name]
        assert ast.dump(ast.Module(body=old_node.body, type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=new_node.body, type_ignores=[]), include_attributes=False), (rel, name)
        assert ast.get_source_segment(before[rel].decode('utf-8'), old_node) == ast.get_source_segment(text, new_node), (rel, name)
    edit_records[rel] = edits
E.mkdir(parents=True)
for rel, raw in before.items():
    target = E / 'before' / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
preparation = {
    'claim_commit': 'cc1b9c03e8d20b99cae88c8c9703dd4280768dc7',
    'claim_sha256': sha(claim_path.read_bytes()),
    'before': before_pins,
    'after': {rel: sha(raw) for rel, raw in after.items()},
    'dependencies': dependencies,
    'original_source33_exact': preflight['source_pins'],
    'edits': edit_records,
    'all_bodies_source_ast_before_write_exact': True,
    'whole_byte_inverse_before_write_exact': True,
    'import_only_lint_annotation': 'Root explicitly permits established PLC0414 pytest canonical re-export convention in production/recovery. No business/security/source guard waiver; pack existing F401 comment unchanged.',
}
(E / 'PREPARATION.json').write_text(json.dumps(preparation, indent=2) + '\n', encoding='utf-8', newline='\n')
for rel, raw in after.items():
    assert (W / rel).read_bytes() == before[rel], rel
    (W / rel).write_bytes(raw)
assert {rel: (W / rel).read_bytes() for rel in after} == after
assert {rel: sha((W / rel).read_bytes()) for rel in dependencies} == dependencies
print(json.dumps({'sources': preparation['after'], 'dependencies_held': len(dependencies), 'source33_held': 33, 'modified_function_marks': 10, 'business_body_changes': False, 'preparation_sha256': sha((E / 'PREPARATION.json').read_bytes())}, indent=2))

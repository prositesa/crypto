from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-healthz-author-v1'
p = 'tests/architecture/test_tripwires.py'
before = (E / 'before' / p).read_bytes()
after = (W / p).read_bytes()
def definitions(raw):
    return {n.name: ast.dump(n) for n in ast.parse(raw.decode('utf-8')).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
old, current = definitions(before), definitions(after)
assert all(current[name] == body for name, body in old.items())
q = E / 'ARCHITECTURE_INPUT_AMENDMENT_PROPOSAL.json'
assert not q.exists()
d = {
    'status': 'PROPOSAL_ONLY_BEFORE_OLD_ARCHITECTURE_EDITS_OR_GRANT_REASON_EDITS',
    'before_sha256': hashlib.sha256(before).hexdigest(),
    'current_sha256': hashlib.sha256(after).hexdigest(),
    'old_definition_bodies_ast_exact': len(old),
    'all_old_test_payloads_oracles_ast_exact_before_proposed_input_amendment': True,
    'source_snapshot': str(E / 'source4-review-snapshot-v1/CHECKPOINT.json'),
    'actual_original_scanner': 'REQUESTED_ROOT_NOT_RUN_BY_AUTHOR_EXPECTATION_NOT_CREDIT',
    'expected_raw_delta_only': 'one original open_unix_connection in PortalCoreClient.health; old raw12 prospectively13, Core raw4 prospectively5 / NET3 prospectively4',
    'proposed_exact_dependent_old_functions': {
        '_assert_portal_core_bindings': 'add actual declared health_wire as hw and TYPE_CHECKING CodeType to finite exact-import set; keep unshadowed native authority checks',
        '_assert_portal_core_exchange': 'join exact THREE actual connection AST objects owned separately by read/disable/health, preserving original read exchange statements/order/peer/EOF/frame/cleanup',
        '_assert_portal_core_network_context': 'call new bounded health transport context in addition to unchanged native original guards and fixed disable role guard',
        'test_portal_core_network_grants_are_exact_live_and_context_bounded': 'raw SCOPE-NET4 matches [1,3], same original two identity-owned rows, exact three owners validated by context before grant application',
        'test_portal_disable_method_rows_and_all_original_raw_findings_are_closed': 'actual union13 if scanner confirms; unchanged original POST4 meanings/counts and complete NET/POST union',
        'test_portal_disable_same_raw_method_rows_refuse_changed_consumption': 'raw Core5 if scanner confirms; all original8 payloads and context-refusal oracles unchanged',
        'test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings': 'raw Core5 if scanner confirms; all original6 payloads and role/order/identity oracles unchanged'
    },
    'scope_portal_only_delta': 'same existing PORTAL_CORE_GRANTS two owned rows/details, reason now explicitly THREE purposes existingread/originalHUMANdisable/freshoriginalHealthRequestv1; no new generic row or rule',
    'new_architecture': {'positive_functions': 1, 'same_raw_fault_function_cases': 12, 'scope': 'selected protected health channel, original code/request/cap/correlation/EOF/peer/cleanup/source-after-cleanup; public original watchdog metadata, empty RUNNING response'},
    'unchanged': ['APP2 table/factories/13 mutants', 'HTTP7', 'Pair4', 'POST4 contexts and existing payloads', 'all old read/disable business methods/tests except explicit claimed finite3 expected list'],
    'runtime_pytest_product_imports_by_author': False,
}
q.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(q), 'sha256': hashlib.sha256(q.read_bytes()).hexdigest(), 'old_defs_preserved': len(old)}, indent=2))

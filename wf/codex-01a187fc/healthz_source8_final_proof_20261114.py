from pathlib import Path
import ast
import base64
import difflib
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'public-healthz-author-v1'
O = E / 'source8-preservation-v2-final'
assert not O.exists()
sha = lambda b: hashlib.sha256(b).hexdigest()
paths = ['src/trader_dash/app.py', 'src/trader_dash/core.py', 'src/trader_dash/security.py',
         'src/trader_domain/health_wire.py', 'tests/unit/dash/test_http_reads.py',
         'tests/unit/dash/test_http_disable.py', 'tests/architecture/rules/scope_portal.py',
         'tests/architecture/test_tripwires.py']
before = {p: (E / 'before' / p).read_bytes() for p in paths}
after = {p: (W / p).read_bytes() for p in paths}
def defs(raw):
    result = {}
    def visit(node, prefix=''):
        for item in getattr(node, 'body', []):
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + item.name
                result[name] = item
                if isinstance(item, ast.ClassDef):
                    visit(item, name + '.')
    visit(ast.parse(raw.decode('utf-8')))
    return result
def body_bytes(raw, node):
    rows = raw.splitlines(keepends=True)
    return b''.join(rows[node.lineno - 1:node.end_lineno])
allowed = {
 'src/trader_dash/app.py': {'_sources', '_Input', '_Input.of', '_HTTP', '_HTTP.__init__', '_HTTP._request', '_HTTP._send', '_HTTP._admit', '_HTTP.__call__', '_Runtime', '_Runtime.__init__', '_Runtime.__call__'},
 'src/trader_dash/core.py': {'PortalCoreClient'},
 'src/trader_dash/security.py': {'PortalSecurity', 'http_source_declarations'},
 'src/trader_domain/health_wire.py': set(),
 'tests/unit/dash/test_http_reads.py': {'_http_role_sources'},
 'tests/unit/dash/test_http_disable.py': {'test_finite_two_role_data_restores_original_parent_tuple_in_nested_owners'},
 'tests/architecture/rules/scope_portal.py': set(),
 'tests/architecture/test_tripwires.py': {'_assert_portal_core_bindings', '_assert_portal_core_exchange', '_assert_portal_core_network_context', 'test_portal_core_network_grants_are_exact_live_and_context_bounded', 'test_portal_disable_method_rows_and_all_original_raw_findings_are_closed', 'test_portal_disable_same_raw_method_rows_refuse_changed_consumption', 'test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings'}
}
reports = {}
inverse_packets = {}
for path in paths:
    old, now = defs(before[path]), defs(after[path])
    assert old.keys() <= now.keys(), path
    changed = {name for name in old if ast.dump(old[name]) != ast.dump(now[name])}
    assert changed <= allowed[path], (path, changed - allowed[path])
    exact = sorted(set(old) - changed)
    # Inverse each actual byte edit and join to the preserved complete original.
    original_lines, current_lines = before[path].splitlines(keepends=True), after[path].splitlines(keepends=True)
    edits = []
    reconstructed = []
    for tag, a, b, c, d in difflib.SequenceMatcher(None, original_lines, current_lines, autojunk=False).get_opcodes():
        if tag == 'equal':
            assert original_lines[a:b] == current_lines[c:d]
            reconstructed.extend(current_lines[c:d])
        else:
            removed, added = b''.join(original_lines[a:b]), b''.join(current_lines[c:d])
            edits.append({'kind': tag, 'old_line_span': [a, b], 'new_line_span': [c, d],
                          'old_base64': base64.b64encode(removed).decode('ascii'), 'new_base64': base64.b64encode(added).decode('ascii')})
            reconstructed.extend(original_lines[a:b])
    assert b''.join(reconstructed) == before[path]
    inverse_packets[path] = edits
    reports[path] = {'before_sha256': sha(before[path]), 'after_sha256': sha(after[path]),
                     'old_definitions': len(old), 'old_ast_exact_names': exact, 'old_ast_changed_within_lease': sorted(changed),
                     'new_definitions': sorted(set(now) - set(old)), 'whole_byte_inverse_exact': True}

wire = 'src/trader_domain/health_wire.py'
assert after[wire].startswith(before[wire])
disable = 'tests/unit/dash/test_http_disable.py'
old_token = b'assert rows == ["read", "disable"]'
new_token = b'assert rows == ["read", "disable", "health"]'
assert before[disable].count(old_token) == after[disable].count(new_token) == 1
assert after[disable].replace(new_token, old_token, 1) == before[disable]
reads = 'tests/unit/dash/test_http_reads.py'
inverse_reads = after[reads].replace(b'"read", "disable", "health"', b'"read", "disable"')
inverse_reads = inverse_reads.replace(b'Adapt only original read/disable/health roles; not native authority proof.', b'Adapt only original read/disable roles; this is not native authority proof.')
assert inverse_reads == before[reads]
trip = 'tests/architecture/test_tripwires.py'
old_defs, new_defs = defs(before[trip]), defs(after[trip])
mutants = ['test_portal_core_import_grant_cannot_admit_a_changed_native_context', 'test_portal_app_framework_imports_cannot_admit_a_changed_context', 'test_portal_disable_same_raw_method_rows_refuse_changed_consumption', 'test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings']
mutant_proof = {}
for name in mutants:
    old, new = old_defs[name], new_defs[name]
    assert ast.dump(ast.Module(body=old.decorator_list, type_ignores=[])) == ast.dump(ast.Module(body=new.decorator_list, type_ignores=[]))
    if name not in allowed[trip]:
        assert ast.dump(old) == ast.dump(new)
    else:
        previous = body_bytes(before[trip], old)
        expected = previous.replace(b'assert len(findings) == 4', b'assert len(findings) == 5').replace(b'assert len(original) == 4', b'assert len(original) == 5')
        assert body_bytes(after[trip], new) == expected
    mutant_proof[name] = {'same_decorators_params_payloads_controlflow_refusal_oracle': True, 'only_raw_cardinality_input_delta': name in allowed[trip]}

scope = 'tests/architecture/rules/scope_portal.py'
def assignments(raw):
    out = {}
    for n in ast.parse(raw.decode('utf-8')).body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name): out[t.id] = ast.dump(n)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            out[n.target.id] = ast.dump(n)
    return out
old, new = assignments(before[scope]), assignments(after[scope])
assert old.keys() == new.keys()
assert [name for name in old if old[name] != new[name]] == ['PORTAL_CORE_GRANTS']
for path, names in {
    'src/trader_dash/core.py': ['PortalCoreClient.read', 'PortalCoreClient.disable', 'PortalCoreClient._finish', 'PortalCoreClient.close', '_Endpoint', '_peer'],
    'src/trader_dash/app.py': ['_initialize_safe_response', '_safe_error', '_framework', 'compose_http_app', 'create_app', '_HTTP._get', '_HTTP._disable', '_HTTP._pair', '_Runtime.close', '_Runtime.lifespan'],
    'src/trader_dash/security.py': ['PortalSecurity.__init__', 'PortalSecurity._check', 'PortalSecurity.paired_read', 'PortalSecurity.paired_write', '_Definition']
}.items():
    old, new = defs(before[path]), defs(after[path])
    assert all(ast.dump(old[name]) == ast.dump(new[name]) for name in names)

# Qualify original scanner reuse without importing it or claiming a new scan.
snapshot = E / 'source4-review-snapshot-v1'
assert after['src/trader_dash/core.py'] == (snapshot / 'src/trader_dash/core.py').read_bytes()
assert after['src/trader_dash/app.py'] == (snapshot / 'src/trader_dash/app.py').read_bytes()
security = 'src/trader_dash/security.py'
original_security, current_security = ast.parse((snapshot / security).read_text(encoding='utf-8')), ast.parse(after[security].decode('utf-8'))
def posts(tree):
    return [ast.dump(n) for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == 'POST']
def imports(tree):
    return [ast.dump(n) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
assert posts(original_security) == posts(current_security)
assert imports(original_security) == imports(current_security)
native_names = {'open_unix_connection', 'socket', 'sock_accept', 'sock_recv', 'sock_sendall', 'create_connection', 'listen', 'bind', 'send', 'recv', 'connect', 'request', 'post', 'get', 'Popen', 'run', 'system', 'exec', 'eval'}
def candidates(tree):
    return [ast.dump(n) for n in ast.walk(tree) if isinstance(n, ast.Call) and ((isinstance(n.func, ast.Attribute) and n.func.attr in native_names) or (isinstance(n.func, ast.Name) and n.func.id in native_names))]
assert candidates(original_security) == candidates(current_security)
assert imports(ast.parse(before[wire].decode('utf-8'))) == imports(ast.parse(after[wire].decode('utf-8')))
claim = json.loads((H / 'public-healthz-claim-v1/CLAIM.json').read_text(encoding='utf-8'))
plan_pins = {}
for p, expected in claim['current_plan_pins'].items():
    actual = sha(((R if p.startswith('.cache/') else W) / p).read_bytes())
    assert actual == expected, p
    plan_pins[p] = actual
assert after == {p: (W / p).read_bytes() for p in paths}
O.mkdir()
(O / 'WHOLE_BYTE_INVERSE_EDITS.json').write_text(json.dumps(inverse_packets, indent=2) + '\n', encoding='utf-8')
for p, raw in after.items():
    destination = O / p
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
proof = {'status': 'SOURCE8_PRESERVATION_PART_OF_FINAL9_STATIC_ONLY_NOT_RUNTIME', 'sources': reports,
         'wire_whole_old_prefix_bytes_held': True, 'disable_only_one_literal_list_inverse_exact': True,
         'reads_finite3_only_inverse_exact': True, 'old_mutants': mutant_proof,
         'fixed_scope_tables_HTTP7_Pair4_APP2_POST4_AST_exact': True,
         'all6_effective_plan_pins': plan_pins,
         'original_scanner': {'result': str(H / 'healthz-original-scope-scan-v1/RESULT.json'), 'sha256': '705255ce4c0dad9e1c086ae75a859689e1732eeb98108190caa762f47824086d',
                             'app_core_raw_exact_to_scanned_snapshot': True, 'security_POST_and_import_and_native_call_candidates_AST_exact': True,
                             'healthwire_old_prefix_exact_no_added_import': True, 'later_delta_is_only_declaring_storage_MRO_or_security_local_guard_dispatch': True,
                             'scope': 'SOURCE_ONLY_REUSE_QUALIFICATION_ROOT_REVIEW_PENDING_NO_NEW_SCANNER_EXECUTION'},
         'static': str(E / 'static-final-source9-002/RESULT.json'), 'static_sha256': '24265f3a2c42d1528d4c45601b6fbffb1ce56e353d9f56d56bdb3fb72e180617',
         'whole_byte_inverse_artifact_sha256': sha((O / 'WHOLE_BYTE_INVERSE_EDITS.json').read_bytes()),
         'newtest': 'EXCLUSIVE_SIBLING_NO_SOURCE8_AUTHOR_EDIT_OR_STAGE', 'runtime_product_imports': False}
(O / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(O / 'PROOF.json'), 'sha256': sha((O / 'PROOF.json').read_bytes()), 'source_hashes': {p:sha(b) for p,b in after.items()}}, indent=2))

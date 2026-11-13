from pathlib import Path
import ast
import datetime
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/framework-architecture2-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
prep = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
static_path = E / 'static-002/RESULT.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
pure_path = E / 'PURE_AST_PROOF.json'
pure = json.loads(pure_path.read_text(encoding='utf-8'))
assert all(value['exit'] == 0 for value in static['checks'].values())
assert pure['sources'] == static['sources']
before = {p: (E / 'before' / p).read_bytes() for p in prep['before']}
after = {p: (W / p).read_bytes() for p in prep['before']}
assert {p: sha(raw) for p, raw in before.items()} == prep['before']
assert {p: sha(raw) for p, raw in after.items()} == static['sources']
assert {p: sha((W / p).read_bytes()) for p in prep['fixed_dependencies']} == prep['fixed_dependencies']
scope = 'tests/architecture/rules/scope_portal.py'
trip = 'tests/architecture/test_tripwires.py'
definitions = {}
new_definitions = []
selectors = []
inverses = {}
for path in before:
    old_text, new_text = before[path].decode('utf-8'), after[path].decode('utf-8')
    old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
    old_defs = {n.name: n for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    new_defs = {n.name: n for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert old_defs.keys() <= new_defs.keys()
    for name, old in old_defs.items():
        new = new_defs[name]
        assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False), (path, name)
        assert ast.get_source_segment(old_text, old) == ast.get_source_segment(new_text, new), (path, name)
    definitions[path] = {'before': len(old_defs), 'after': len(new_defs), 'old_complete_definition_AST_and_body_source_exact': True}
    for name in new_defs.keys() - old_defs.keys():
        node = new_defs[name]
        new_definitions.append({'path': path, 'name': name, 'line': node.lineno, 'AST_sha256': sha(ast.dump(node, include_attributes=False).encode('utf-8'))})
        if not name.startswith('test_'):
            continue
        cases = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                names = ast.literal_eval(decorator.args[0])
                assert names == 'fault' and names != 'request'
                values = ast.literal_eval(decorator.args[1])
                assert type(values) is list and all(type(value) is str for value in values)
                cases *= len(values)
        selectors.append({'selector': path + '::' + name, 'literal_cases': cases, 'source_sha256': sha(after[path]), 'function_AST_sha256': sha(ast.dump(node, include_attributes=False).encode('utf-8'))})
    if path == scope:
        assert new_text.startswith(old_text)
        added = new_tree.body[len(old_tree.body):]
        assert len(added) == 1 and isinstance(added[0], ast.AnnAssign)
        assert isinstance(added[0].target, ast.Name) and added[0].target.id == 'PORTAL_APP_GRANTS'
        assert isinstance(added[0].value, ast.Tuple) and len(added[0].value.elts) == 2
        inverse = new_text[:len(old_text)]
    else:
        anchor = '\ndef _assert_portal_app_import_context('
        assert new_text.count(anchor) == 1
        prefix = new_text.split(anchor, 1)[0]
        import_line = '    PORTAL_APP_GRANTS,\n'
        wiring_line = 'ALL_GRANTS += PORTAL_APP_GRANTS\n'
        assert prefix.count(import_line) == prefix.count(wiring_line) == 1
        inverse = prefix.replace(import_line, '', 1).replace(wiring_line, '', 1).rstrip('\n') + '\n'
    assert inverse.encode('utf-8') == before[path], path
    inverses[path] = sha(inverse.encode('utf-8'))
    for label, data in [('after', after[path]), ('inverse', inverse.encode('utf-8'))]:
        target = E / label / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
assert sum(row['before'] for row in definitions.values()) == 146
assert len(new_definitions) == 9
assert len(selectors) == 4 and sum(row['literal_cases'] for row in selectors) == 22
assert len(pure['context_mutants']) == 13
assert len(pure['unrelated_original_scanner_mutants']) == 5
assert len(pure['identity_helper_data_mutants']) == 3
old_comments = [line.split('#', 1)[1].strip() for raw in before.values() for line in raw.decode('utf-8').splitlines() if 'noqa' in line]
new_comments = [line.split('#', 1)[1].strip() for raw in after.values() for line in raw.decode('utf-8').splitlines() if 'noqa' in line]
assert old_comments == new_comments
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
proof = {
    'utc': now,
    'status': 'FROZEN_ARCHITECTURE2_APP_IMPORT_CONTEXT_ONLY_STATIC_PASS_RUNTIME_REQUIRED',
    'claim_commit': prep['claim_commit'],
    'claim_sha256': prep['claim_sha256'],
    'before': prep['before'],
    'after': static['sources'],
    'whole_byte_inverse2': inverses,
    'existing_definition_census': definitions,
    'all146_old_complete_definitions_AST_and_source_exact': True,
    'historical131_census_corrected_not_source_deleted': True,
    'old_HTTP7_Pair4_Core2_table_source_and_identity_construction_unchanged': True,
    'only_delta': 'Independent identity-owned APP2 table, exactly one import and ALL_GRANTS wiring,9 appended new definitions (5 AST/identity helpers and4 test functions/22literal cases). No scanner/conftest/scope.py/source5/business method or old context change.',
    'finite_rows': [['src/trader_dash/app.py', 'SCOPE-NET', 'imports fastapi'], ['src/trader_dash/app.py', 'SCOPE-NET', 'imports starlette']],
    'contexts': 'One unaliased original FastAPI import; exact TYPE_CHECKING starlette.types imports; original short _framework/compose/create signatures and wiring only, mandatory core_path:Path DATA/no default/callback/authflag, single constructor with6closed kwargs/debugFalse/docsNone/owner-lifespan, single original owner root mount and returned local application, no rebinding/extra consumption. C05 separately covers all HTTP/auth/lifetime business logic.',
    'proof_scope': 'Pure AST helper calls with unmodified actual original scanner and full real conftest, not pytest/test module/product import, Linux/native test or ALL_GRANTS gate. Exact actual wiring AST plus actual row object identity DATA controls; original Linux scanner68f68 retained separately.',
    'pure_AST_proof_sha256': sha(pure_path.read_bytes()),
    'static2_sha256': sha(static_path.read_bytes()),
    'static001_preserved': {'sha256': sha((E / 'static-001/RESULT.json').read_bytes()), 'result': 'strictMypy2 PASS; Ruff new composite assert/quote/line style and format failures; fixed only appended helpers formatting/assert splits, old146 preserved'},
    'new_definitions': sorted(new_definitions, key=lambda row: (row['path'], row['line'])),
    'all_new_literal_parametrize_names_checked_not_reserved_request': True,
    'new_tests': 4,
    'new_literal_cases': 22,
    'pure_AST_mutants': {'same_raw2_context_refused': 13, 'unrelated_original_scanner_refused': 5, 'identity_refused': 3},
    'fixed_dependencies74': prep['fixed_dependencies'],
    'fixed_qualified_inputs': {'composed': prep['composed_qualification'], 'source5CP': prep['source5_CP'], 'source5C0': prep['source5_C0'], 'source5_new52': 'UNRUN; no route/UID/default/TLS credit'},
    'no_added_noqa_or_general_scope_waiver': True,
    'no_new_STREAM_send_listen_UID_process_provider_credential_Coreverb_or_Root_grant': True,
    'author_effects': 'Only claimed2 architecture files and ignored evidence/workflow. No GitHF/index/MF/sync/product imports/pytest/Docker/native/network/provider auth/paid/RouterOS. Pure original architecture scanner import on Windows is labeled only pure AST.',
    'next': 'Root final integrated delta review/commit/source7 H/T and count2542 qualification, originalPG and original architecture checks, then actual HTTP healthy1 before remaining52/affected scope. Reuse old passes; originalformal54RED/phase6/native/default/TLS/release remains OPEN.',
}
(E / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
(E / 'BYTE_INVERSE.json').write_text(json.dumps({'before': prep['before'], 'inverse': inverses, 'both_exact': True, 'old146_definitions_source_AST_exact': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
(E / 'SELECTORS.json').write_text(json.dumps(sorted(selectors, key=lambda row: row['selector']), indent=2) + '\n', encoding='utf-8', newline='\n')
(E / 'RULE.txt').write_text('A framework import grant is an exact finite composition exception, not server or write authority. Count and identify each original row once; bind imports to their actual targets/type-only context and the actual consumed closed owner/root mount. Refuse changed debug/docs/default/auth/callback/binding context even when raw import findings stay the same. Leave unrelated network/provider/credential/process/write findings to the unmodified original scanner. Keep source and pure-AST evidence distinct from native runtime/gate acceptance.\n', encoding='utf-8', newline='\n')
checkpoint = {'utc': now, 'status': proof['status'], 'sources': {p: {'before_sha256': prep['before'][p], 'sha256': static['sources'][p]} for p in before}, 'proof_sha256': sha((E / 'PROOF.json').read_bytes()), 'static_sha256': sha(static_path.read_bytes()), 'inverse_sha256': sha((E / 'BYTE_INVERSE.json').read_bytes()), 'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()), 'pure_AST_sha256': sha(pure_path.read_bytes()), 'old_definitions_held': 146, 'new_testfunctions': 4, 'new_literal_cases': 22, 'fixed_dependencies_held': 74, 'source5_runtime52': 'UNRUN', 'runtime_or_pytest_run': False, 'next': proof['next'], 'HOLD': 'Author architecture2 frozen; no further source/GitHF/runtime action without Root release'}
assert not (E / 'CHECKPOINT.json').exists()
(E / 'CHECKPOINT.json').write_text(json.dumps(checkpoint, indent=2) + '\n', encoding='utf-8', newline='\n')
assert {p: (W / p).read_bytes() for p in after} == after
assert {p: sha((W / p).read_bytes()) for p in prep['fixed_dependencies']} == prep['fixed_dependencies']
print(json.dumps({'checkpoint_path': str(E / 'CHECKPOINT.json'), 'checkpoint_sha256': sha((E / 'CHECKPOINT.json').read_bytes()), 'sources': static['sources'], 'proof_sha256': checkpoint['proof_sha256'], 'static_sha256': checkpoint['static_sha256'], 'inverse_sha256': checkpoint['inverse_sha256'], 'selectors_sha256': checkpoint['selectors_sha256'], 'pure_AST_sha256': checkpoint['pure_AST_sha256'], 'old_definitions_held': 146, 'new_testfunctions': 4, 'new_literal_cases': 22}, indent=2))

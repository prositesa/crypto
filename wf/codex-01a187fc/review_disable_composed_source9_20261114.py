"""Independent bounded source-only review; stdlib AST/bytes, no product imports."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import copy
import hashlib
import json
import os
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
Q = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = Q / 'disable-http-actual2-integration-author-v1'
C = E / 'checkpoint-001-final-source9'
OUT = Q / 'integrated-review-v1/COMPOSED_SOURCE9_REVIEW.json'
H = '40c2c7a9603bd53464fc326a04c95eb7ef75c19b'
T = 'c4929b8191bc1f2862ea25edf59299b60b1698ec'
P = '208085cf9bb290b690d92dedc62d46bf3565cbcf'
U = '52fda10bf9f501d35b5f0f4b73ccf8fd48f53662'
OLD = '666535529600c3b90718638ba22c14b59cd53d60'
PROTECTED = 'deploy/router/bootstrap.toml'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read(base, rel):
    # The protected NAME branch must precede even Path construction/stat.
    assert rel != PROTECTED, 'PROTECTED_NAME_NO_PHYSICAL_IO'
    return (base / rel).read_bytes()

def git(*args):
    run = subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return run.stdout

def blob(head, rel):
    assert rel != PROTECTED, 'PROTECTED_NAME_GIT_METADATA_ONLY'
    return git('show', head + ':' + rel)

def load(path, expected=None):
    raw = path.read_bytes()
    if expected is not None:
        assert sha(raw) == expected, str(path)
    return json.loads(raw), sha(raw)

def dump(node):
    return ast.dump(node, include_attributes=False)

def parse(raw):
    return ast.parse(raw.decode('utf-8'))

def definitions(raw):
    out = {}
    def visit(body, prefix=''):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, prefix + node.name + '.')
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert prefix + node.name not in out
                out[prefix + node.name] = node
    visit(parse(raw).body)
    return out

def segment(raw, node):
    return ast.get_source_segment(raw.decode('utf-8'), node)

def globals_(raw):
    out = {}
    for node in parse(raw).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        key = (ast.unparse(node.target) if isinstance(node, ast.AnnAssign)
               else ','.join(ast.unparse(x) for x in node.targets) if isinstance(node, ast.Assign)
               else ast.unparse(node))
        assert key not in out
        out[key] = node
    return out

def imports(raw):
    return sorted((('from', node.module or '', node.level,
                    tuple((a.name, a.asname or '') for a in node.names))
                   if isinstance(node, ast.ImportFrom)
                   else ('import', '', 0, tuple((a.name, a.asname or '') for a in node.names)))
                  for node in ast.walk(parse(raw)) if isinstance(node, (ast.Import, ast.ImportFrom)))

def tree(head):
    raw = git('ls-tree', '-r', '-z', head)
    out = {}
    for row in raw.split(b'\0'):
        if row:
            metadata, name = row.split(b'\t', 1)
            mode, kind, oid = metadata.decode('ascii').split()
            out[name.decode('utf-8')] = {'mode': mode, 'kind': kind, 'oid': oid}
    return out, sha(raw)

def capture(source_pins, deps, plans, tools):
    metadata, metadata_sha = tree(H)
    index_raw = git('ls-files', '--stage', '-z')
    index = {}
    for row in index_raw.split(b'\0'):
        if row:
            metadata_row, name = row.split(b'\t', 1)
            mode, oid, stage = metadata_row.decode('ascii').split()
            assert stage == '0'
            index[name.decode('utf-8')] = {'mode': mode, 'kind': 'blob', 'oid': oid}
    assert index == metadata and len(index) == 2543
    actual_sources = {p: sha(read(W, p)) for p in source_pins}
    actual_deps = {p: sha(read(W, p)) for p in deps}
    actual_plans = {p: sha(read(R, p)) for p in plans}
    actual_tools = {p: sha(read(R, p)) for p in tools}
    assert actual_sources == source_pins
    assert actual_deps == deps
    assert actual_plans == plans
    assert actual_tools == tools
    assert git('rev-parse', 'HEAD').decode('ascii').strip() == H
    return {'head': H, 'tree': git('rev-parse', H + '^{tree}').decode('ascii').strip(),
            'count': len(index), 'tree_metadata_sha256': metadata_sha,
            'index_metadata_sha256': sha(index_raw), 'sources': actual_sources,
            'source_mode_oid': {p: metadata[p] for p in source_pins},
            'fixed_dependencies': actual_deps, 'plans': actual_plans, 'tools': actual_tools,
            'protected_NAME': {'path': PROTECTED, 'Git_metadata': metadata.get(PROTECTED),
                               'physical_status': 'UNREAD_UNQUALIFIED_NO_PATH_STAT_READ_HASH'}}

assert not OUT.exists(), 'IMMUTABLE_OUTPUT_ALREADY_EXISTS'
cp, cp_sha = load(C / 'CHECKPOINT.json', 'daffccac065a41b641cb542c5c5bf05f2fa2ad8f0df384b50a3556f0f096cc16')
proof, proof_sha = load(C / 'PROOF.json', cp['proof_sha256'])
inverse, inverse_sha = load(C / 'BYTE_INVERSE.json', cp['inverse_sha256'])
static, static_sha = load(E / 'static-source9-001/RESULT.json', cp['static_sha256'])
claim, claim_sha = load(Q / 'disable-http-actual2-integration-claim-v1/CLAIM.json', cp['claim_sha256'])
prior7, prior7_sha = load(Q / 'integrated-review-v1/DISABLE_FINAL7_SOURCE_REVIEW.json',
                         'd580c537eb85f0ed979448f85b4a84e4f1124a648b576727df9cb62f035ca321')
prior3, prior3_sha = load(Q / 'integrated-review-v1/ACTUAL2_FINAL3_SOURCE_REVIEW.json')
assert prior3_sha.startswith('b9c0920e')
assert cp['first_parent'] == P and cp['upstream'] == U
assert git('rev-list', '--parents', '-n', '1', H).decode('ascii').split() == [H, P, U]
assert git('rev-parse', H + '^{tree}').decode('ascii').strip() == T
assert static['status'] == 'PASS_STATIC_ONLY' and static['before_after_exact'] is True
assert all(x['exit'] == 0 for x in static['checks'].values())
assert cp['sources'] == static['source9'] == proof['source9']
pins = cp['sources']
plans = claim['plan_pins_before_after']
tools = claim['tool_pins_before_after']
before = capture(pins, static['fixed_dependencies'], plans, tools)
mt, _ = tree(H)
pt, _ = tree(P)
ut, _ = tree(U)
changed = sorted(p for p in set(mt) | set(pt) if mt.get(p) != pt.get(p))
assert changed == ['AGENTS.md', 'docs/HANDOFF.md', 'src/trader_dash/__init__.py',
                   'src/trader_dash/app.py', 'tests/unit/dash/test_app.py']
raws = {p: blob(H, p) for p in pins}
assert {p: sha(b) for p, b in raws.items()} == pins
for p, metadata in cp['modes_oids'].items():
    assert mt[p] == dict(metadata, kind='blob')

app_path = 'src/trader_dash/app.py'
old_app, new_app, upstream_app = blob(P, app_path), raws[app_path], blob(U, app_path)
of, nf, uf = map(definitions, (old_app, new_app, upstream_app))
assert set(nf) - set(of) == {'_initialize_safe_response'} and not set(of) - set(nf)
ctors = {'_HTTP.__init__', '_Runtime.__init__'}
method_proof = {}
for name, node in of.items():
    current = nf[name]
    if name in ctors:
        assert [ast.unparse(n) for n in current.body[:2]] == ['_sources()', '_initialize_safe_response()']
        assert [dump(n) for n in current.body[2:]] == [dump(n) for n in node.body]
        assert segment(new_app, current).replace('        _sources()\n        _initialize_safe_response()\n', '', 1) == segment(old_app, node)
        assert dump(current) == dump(uf[name])
        method_proof[name] = 'ONLY_TWO_PREFIX_CALLS; exact upstream constructor, before all fields/effects'
    else:
        assert dump(current) == dump(node) and segment(new_app, current) == segment(old_app, node), name
        method_proof[name] = 'WHOLE_SOURCE_AND_AST_EXACT_197_PARENT'
upstream_exact = ['_initialize_safe_response', '_sources', '_Operation.of', '_Operation.original',
                  '_Operation.check', '_safe_error', '_Runtime._refused',
                  '_framework', 'compose_http_app', 'create_app']
for name in upstream_exact:
    assert dump(nf[name]) == dump(uf[name]) and segment(new_app, nf[name]) == segment(upstream_app, uf[name]), name
og, ng, ug = map(globals_, (old_app, new_app, upstream_app))
assert set(og) - set(ng) == {'http_source_declarations()'} and not set(ng) - set(og)
assert {k for k in set(og) & set(ng) if dump(og[k]) != dump(ng[k])} == {'_SAFE_HEADERS', '_FUNCTIONS'}
for key in ('_SAFE_HEADERS', '_SAFE_BODY', '_SAFE_RESPONSE'):
    assert dump(ng[key]) == dump(ug[key]), key
safe_headers = ast.literal_eval(ng['_SAFE_HEADERS'].value)
assert type(safe_headers) is tuple and len(safe_headers) == 10
assert all(type(row) is tuple and len(row) == 2 and all(type(x) is bytes for x in row) for row in safe_headers)
assert ast.literal_eval(ng['_SAFE_BODY'].value) == b'{"code":"PORTAL_REQUEST_REFUSED"}'
assert safe_headers[-1] == (b'content-length', b'33')
assert dump(ng['_SOURCES']) == dump(og['_SOURCES'])
functions_inverse = copy.deepcopy(ng['_FUNCTIONS'])
source_tuple = functions_inverse.value.args[0].generators[0].iter
assert isinstance(source_tuple, ast.Tuple)
assert sum(isinstance(n, ast.Name) and n.id == '_initialize_safe_response' for n in source_tuple.elts) == 1
source_tuple.elts = [n for n in source_tuple.elts if not (isinstance(n, ast.Name) and n.id == '_initialize_safe_response')]
assert dump(functions_inverse) == dump(og['_FUNCTIONS'])
assert imports(old_app) == imports(new_app)
assert all(not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                and ast.unparse(n.value) == 'http_source_declarations()') for n in parse(new_app).body)
old_lines, new_lines = old_app.splitlines(keepends=True), new_app.splitlines(keepends=True)
restored = list(new_lines)
for row in reversed(inverse['opcodes']):
    a, b = row['before_lines']
    c, d = row['after_lines']
    assert sha(b''.join(old_lines[a:b])) == row['before_sha256']
    assert sha(b''.join(new_lines[c:d])) == row['after_sha256']
    restored[c:d] = old_lines[a:b]
assert b''.join(restored) == old_app and sha(old_app) == inverse['app_before_sha256']

six = set(pins) - {app_path, 'src/trader_dash/__init__.py', 'tests/unit/dash/test_app.py'}
assert len(six) == 6
for path in six:
    assert mt[path] == pt[path] and raws[path] == blob(P, path) == blob(OLD, path)
for path in ('src/trader_dash/__init__.py', 'tests/unit/dash/test_app.py'):
    assert mt[path] == ut[path] and raws[path] == blob(U, path)
assert raws['tests/unit/dash/test_app.py'].startswith(blob(P, 'tests/unit/dash/test_app.py'))
for path, pin in static['fixed_dependencies'].items():
    assert mt[path] == pt[path] == ut[path], path
    assert sha(blob(H, path)) == pin, path
mf_path = 'src/trader_safebox/data/MANIFEST.toml'
mf = tomllib.loads(blob(H, mf_path).decode('utf-8'))
assert len(mf['file']) == 321 and len({r['path'] for r in mf['file']}) == 321
assert not set(pins) & {r['path'] for r in mf['file']}
locks = {p: pin for p, pin in static['fixed_dependencies'].items() if p.startswith('deps/locks/')}
assert len(locks) == 7

# Rebind the already prepared plain catalogue to the real merged source, AST only.
catalogue, catalogue_sha = load(Q / 'disable-remaining139-preparation-v1/QUALIFICATION.json',
                              '6f5be93cf7b4e2630727712a143f085c4573bdff6c8116b386358f31dfa801e1')
sel_raw = (Q / 'disable-remaining139-preparation-v1/SELECTORS.json').read_bytes()
selectors = json.loads(sel_raw)
assert type(selectors) is list and len(selectors) == 44 and len(set(selectors)) == 44
ast_cache = {}
selected = {}
for selector in selectors:
    path, name = selector.split('::')
    assert '[' not in selector
    if path not in ast_cache:
        ast_cache[path] = definitions(blob(H, path))
    node = ast_cache[path][name]
    ast_sha = sha(dump(node).encode('utf-8'))
    old_row = catalogue['selected_function_proof'][selector]
    assert ast_sha == old_row['function_AST_sha256']
    cases = 1
    parameter_rows = []
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            names = ast.literal_eval(decorator.args[0])
            names = [x.strip() for x in names.split(',')] if isinstance(names, str) else list(names)
            assert all(type(n) is str for n in names) and 'request' not in names
            rows = decorator.args[1]
            assert isinstance(rows, (ast.List, ast.Tuple))
            cases *= len(rows.elts)
            parameter_rows.append({'names': names, 'rows': len(rows.elts), 'values_AST_sha256': sha(dump(rows).encode('utf-8'))})
    assert cases == old_row['literal_cases']
    selected[selector] = {'source_sha256': sha(blob(H, path)), 'function_AST_sha256': ast_sha,
                          'literal_cases': cases, 'parameters': parameter_rows, 'runtime': 'UNRUN_ON_40c'}
assert len(selected) == 44 and sum(r['literal_cases'] for r in selected.values()) == 139

companion, companion_sha = load(Q / 'disable-http-actual2-integration-claim-v1/DOC_LESSON_COMPANION.json')
lesson = (companion['lesson_literal'] + '\n\n').encode('utf-8')
agents_new, agents_old = blob(H, 'AGENTS.md'), blob(P, 'AGENTS.md')
assert agents_new.count(lesson) == 1 and agents_new.replace(lesson, b'', 1) == agents_old
hf_resolution, hf_resolution_sha = load(C / 'HANDOFF_RESOLUTION.json')
assert sha(blob(H, 'docs/HANDOFF.md')) == hf_resolution['resolved_HF_sha256']
canonical_hf = blob(hf_resolution['canonical_main'], 'docs/HANDOFF.md').decode('utf-8')
assert sha(canonical_hf.encode('utf-8')) == hf_resolution['canonical_HF_sha256']
assert (E / 'CANONICAL_HANDOFF_RESOLUTION_BASE.md').read_bytes() == canonical_hf.encode('utf-8')
assert hf_resolution['inverse_to_exact_canonical_except_own_current_state'] is True
assert hf_resolution['otherP5_P6_owners_bytes_preserved'] is True
refusal_path = Q / 'integrated-review-v1/review-source9-preparation-refusal-001'
refusal_sha = sha((refusal_path / 'REFUSAL.json').read_bytes())
refused_workflow_sha = sha((refusal_path / 'WORKFLOW.py').read_bytes())

healthy, healthy_sha = load(Q / 'disable-healthy1-preparation-v1/DIAG-P6-DISABLE-HEALTHY1-A/ROOT_ACTUAL_RESULT.json', cp['actual_old_healthy1_666'])
upstream8, upstream8_sha = load(Q / 'actual2-failed-new-affected8-preparation-v1/DIAG-P6-HTTP-ACTUAL2-REPAIR8-A/ROOT_ACTUAL_RESULT.json', cp['actual_upstream8_72c'])
after = capture(pins, static['fixed_dependencies'], plans, tools)
assert before == after
result = {
    'at': datetime.now(timezone.utc).isoformat(), 'reviewer': '/root/p6_gate_orchestrator; independent nonauthor delta',
    'status': 'CLOSED0_COMPOSED_SOURCE9_SOURCE_ONLY', 'findings': [], 'open_findings': 0,
    'source': {'head': H, 'tree': T, 'count': 2543, 'ordinary_noff_parents': [P, U], 'pins': pins, 'modes_oids': cp['modes_oids']},
    'checkpoint_sha256': cp_sha, 'author_proof_sha256': proof_sha, 'author_inverse_sha256': inverse_sha,
    'author_static_sha256': static_sha, 'author_static_reuse': 'Exact9 Ruff/format/strictMypy PASS; same source/dependencies held; not replayed',
    'prior_review_reuse': {'Disable7_C0_sha256': prior7_sha, 'HTTP3_C0_sha256': prior3_sha,
                          'scope': 'Unchanged prior portions only; composed app independently checked below'},
    'independent_delta': {
        'actual_changed_names': changed, 'six_original_otherfiles_mode_oid_bytes_exact_P_and666': sorted(six),
        'upstream_init_and_testapp_mode_oid_bytes_exact': True,
        'app_import_module_level_name_alias_bindings_exact_197': imports(new_app),
        'app_original_methods': method_proof, 'exact_upstream_definitions': upstream_exact,
        'app_whole_byte_inverse_to_197_parent': sha(b''.join(restored)),
        'passive_safe_headers': {'count': 10, 'body_bytes': 33, 'original_upstream_AST_exact': True},
        'source_capsules': '_SOURCES exact197 finite read/disable union; _FUNCTIONS differs only exact upstream initialization helper; original response/operation/global guards held',
        'role_DATA_fixture': 'Original afb reads/helper tuple intact from666: only original read/disable _PORTAL_UID bindings adapted; every other original binding fixed. No pristine/native-role credit.',
        'architecture': 'Scope/rules/tripwires exact666; HTTP7/Pair4/Core2/App2 + finite POST4/full12 guards and causal controls unchanged; scanner/restricted grants unchanged',
        'manual_semantics': [
            'Exact original _disable_route, _Input.of, _request/_disable/_send/_admit route only HUMAN/current paired-write POST; body/query/settings digest and original source checks held.',
            'Exact original Core client and custody helper retain one native disable frame, same endpoint/peer/current device/hash-CSRF, EOF/cleanup then original replyclass check; App rechecks disable origins and owners after cleanup await before classification.',
            'Exact upstream real _HTTP/_Runtime constructors call original source guard then initialization before fields or native effects. Helper checks declaring originals around original policy header computation, rechecks source operands, validates original retained function/code/header/body without resealing.',
            'Passive ten-row header tuple/body33 remove import-time validation/donor execution. Exact three factory bodies and original read/cleanup/error paths retained.',
            'New upstream testapp controls remain exact: donor before constructor has zero foreign/native effects; original header-return operand drift rejected before fields with genuine restoration. These are source controls, not new executed results.'
        ],
        'fixed_dependency_identity': {'count': len(static['fixed_dependencies']), 'both_parents_tree_metadata_equal': True,
                                     'physical_and_Git_sha256_match': True, 'seven_locks': locks,
                                     'MF_sha256': sha(blob(H, mf_path)), 'MF_rows': 321,
                                     'MF_kind_data_order_entirebytes_equal_both_parents': True,
                                     'source9_disjoint_MF_closedset': True},
        'AGENTS': {'only_exact_authorized_postfix_lesson': True, 'companion_sha256': companion_sha,
                   'old_sha256': sha(agents_old), 'new_sha256': sha(agents_new), 'postfix_not_retroactive_fix_credit': True},
        'HANDOFF': {'resolution_sha256': hf_resolution_sha, 'canonical_main': hf_resolution['canonical_main'],
                    'independently_bound_canonical_and_resolved_Git_hashes': True,
                    'author_reported_only_own_current_state_and_stale_Disable_dependency_clause_changed': True,
                    'author_four_substitution_whole_byte_inverse_reused': True,
                    'independent_whole_HF_diff_hunk_credit': 'NONE; extra reviewer predicate refused, original refusal preserved'}
    },
    'old139_source_rebind': {'catalogue_sha256': catalogue_sha, 'plain_selectors_sha256': sha(sel_raw),
                            'functions': 44, 'literal_cases': 139, 'selected': selected,
                            'status': 'AST_DATA_REBOUND_40c_ONLY; NOT_DISPATCHED_NOT_RUNTIME_PASSED; future inputs/PG/actual affected scope need separate qualification'},
    'retained_runtime_provenance': {'healthy1_ROOT_sha256': healthy_sha, 'healthy1_original_head': OLD,
                                    'upstream8_ROOT_sha256': upstream8_sha, 'upstream8_original_source': '72c0db43a02c157e10201f62feb9fcc9067ad3f0',
                                    'whole_HTTP_NORMAL66': 'Original f8c61256 RED12608PASS2FAIL/CLEAN and B_STOP remain unchanged; focused8 does not upgrade whole gate',
                                    'on_composed40c': 'ALL_RUNTIME_AFTER_MERGE_UNRUN; no receipt retagging/transfer'},
    'before': before, 'after': after, 'before_after_exact': True,
    'read_only_preparation_refusal': {'tool_chunk': 'd6e677', 'reason': 'Handoff resolution first read at parent directory; actual checkpoint-local path measured and read. Read-only Get-Content exit1, no dependent mutation/run.', 'product_finding': False},
    'extra_HF_preparation_refusal': {'sha256': refusal_sha, 'original_workflow_sha256': refused_workflow_sha,
                                     'tool_chunk': 'e34eb7', 'status': 'UNQUALIFIED_EXTRA_HF_PREDICATE_ONLY; AUTHOR_INVERSE_REUSED',
                                     'product_finding': False},
    'not_credit': ['pytest/runtime/gates/scanner execution', 'actual native1001/1002/1003', 'pristine production closure',
                  'cohort/default/TLS/SSE', 'whole NORMAL66 GREEN/B', 'phase acceptance', 'merge-to-main/release/deploy/full6'],
    'next': 'Root custody/source9 HOLD; current-source original PG and specifically released healthy/global controls first; remaining scope only after actual identity/input and outcome qualification',
    'workflow_sha256': sha(Path(__file__).read_bytes())
}
OUT.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'status': result['status'], 'path': str(OUT.relative_to(R)), 'sha256': sha(OUT.read_bytes()),
                  'head': H, 'tree': T, 'count': 2543, 'runtime': 'UNRUN_ON_COMPOSED40c', 'open_findings': 0}))

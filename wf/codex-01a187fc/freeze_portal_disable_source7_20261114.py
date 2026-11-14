from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'disable-author-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
prep = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
static_path = E / 'static-whole7-004/RESULT.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
assert all(row['exit'] == 0 for row in static['checks'].values())
pins = static['sources']
assert {p: sha((W / p).read_bytes()) for p in pins} == pins
fixed = dict(prep['fixed_dependencies'])
fixed['tests/unit/dash/test_app.py'] = 'db879adf93f320508abbb5629e40dae2c04aaefe7c893bc53b9a5266f29d8760'
assert {p: sha((W / p).read_bytes()) for p in fixed} == fixed
assert {p: sha((R / p).read_bytes()) for p in prep['plan_pins']} == prep['plan_pins']

def save(name, value):
    p = E / name
    assert not p.exists(), name
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')
    return {'path': str(p), 'sha256': sha(p.read_bytes())}

def definitions(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

def span(text, node):
    start = min([node.lineno, *(n.lineno for n in node.decorator_list)])
    return ''.join(text.splitlines(keepends=True)[start - 1:node.end_lineno])

def imports(tree):
    return {
        (node.level, node.module, alias.name, alias.asname) if isinstance(node, ast.ImportFrom)
        else (0, None, alias.name, alias.asname)
        for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names
    }

allowed_defs = {
    'src/trader_dash/app.py': {'_Input', '_HTTP', '_disable_route'},
    'src/trader_dash/core.py': {'PortalCoreClient', '_disable_sources'},
    'src/trader_dash/security.py': {'http_source_declarations'},
    'tests/unit/dash/test_http_reads.py': {'_http_role_sources'},
    'tests/architecture/rules/scope_portal.py': set(),
    'tests/architecture/test_tripwires.py': {
        '_assert_portal_core_bindings', '_portal_core_single_local_binding',
        '_assert_portal_core_exchange', '_assert_portal_core_network_context',
        'test_portal_core_network_grants_are_exact_live_and_context_bounded',
        'test_portal_core_import_grant_cannot_admit_a_changed_native_context',
        'test_portal_app_framework_grants_are_exact_live_and_context_bounded',
        'test_portal_app_framework_imports_cannot_admit_a_changed_context',
    },
}
module_fields = {
    'src/trader_dash/app.py': {'_SETTINGS_SHA', '_SOURCES', '_FUNCTIONS'},
    'src/trader_dash/core.py': {'_ABSENT', '_DISABLE_REQUEST', '_DISABLE_REPLIES', '_DISABLE_WIRE'},
    'src/trader_dash/security.py': {'_HTTP_METHOD_SOURCES', '_HTTP_WRITE_BODY', '_HTTP_WRITE_CLOSURE'},
    'tests/unit/dash/test_http_reads.py': set(),
    'tests/architecture/rules/scope_portal.py': {'PORTAL_CORE_GRANTS', 'PINNED_PORTAL_DISABLE_METHODS', 'PORTAL_DISABLE_GRANTS'},
    'tests/architecture/test_tripwires.py': set(),
}
expected_new = {
    'src/trader_dash/app.py': {'_disable_route'},
    'src/trader_dash/core.py': {'_disable_sources'},
    'src/trader_dash/security.py': set(),
    'tests/unit/dash/test_http_reads.py': set(),
    'tests/architecture/rules/scope_portal.py': set(),
    'tests/architecture/test_tripwires.py': {
        '_portal_disable_qualified_owner', '_assert_portal_disable_methods',
        '_assert_portal_disable_exchange', '_assert_portal_disable_channel_uses',
        '_assert_portal_disable_app', '_assert_portal_disable_origins',
        '_assert_portal_disable_owned_table',
        'test_portal_disable_method_rows_and_all_original_raw_findings_are_closed',
        'test_portal_disable_method_grants_require_owned_identity',
        'test_portal_disable_same_raw_method_rows_refuse_changed_consumption',
    },
}
old_defs = {}
byte_inverse = {}
trees = {}
texts = {}
for row in prep['before']:
    rel = row['path']
    text = (W / rel).read_text(encoding='utf-8')
    tree = ast.parse(text)
    compile(text, rel, 'exec', dont_inherit=True)
    trees[rel] = tree
    texts[rel] = text
    if not row['exists_before']:
        continue
    old = (E / 'before' / rel).read_text(encoding='utf-8')
    original = ast.parse(old)
    before_defs, after_defs = definitions(original), definitions(tree)
    assert set(before_defs) <= set(after_defs)
    assert set(after_defs) - set(before_defs) == expected_new[rel], rel
    preserved = {}
    for name, node in before_defs.items():
        if name in allowed_defs[rel]:
            continue
        assert dump(node) == dump(after_defs[name]), (rel, name)
        assert span(old, node) == span(text, after_defs[name]), (rel, name, 'source')
        preserved[name] = sha(span(old, node).encode('utf-8'))
    # All remaining top-level statements must restore exactly by the claimed fields.
    def key(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return ('def', node.name)
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            return ('field', node.target.id)
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            return ('field', node.targets[0].id)
        return None
    originals = {key(node): node for node in original.body if key(node)}
    normalized = []
    for index, node in enumerate(tree.body):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if rel == 'src/trader_dash/core.py' and isinstance(node, ast.If) and ast.unparse(node.test) == 'TYPE_CHECKING':
            assert all(isinstance(item, ast.ImportFrom) for item in node.body)
            assert not node.orelse
            continue
        if isinstance(node, ast.AugAssign) and isinstance(node.value, ast.Name) and node.value.id == 'PORTAL_DISABLE_GRANTS':
            assert rel == 'tests/architecture/test_tripwires.py'
            assert ast.unparse(node) == 'ALL_GRANTS += PORTAL_DISABLE_GRANTS'
            continue
        k = key(node)
        if k and ((k[0] == 'def' and k[1] in allowed_defs[rel]) or (k[0] == 'field' and k[1] in module_fields[rel]) or k not in originals):
            if k in originals:
                normalized.append(copy.deepcopy(originals[k]))
            else:
                assert k[0] == 'def' or k[1] in module_fields[rel], (rel, k)
            continue
        if rel == 'src/trader_dash/core.py' and index == 0 and isinstance(node, ast.Expr):
            normalized.append(copy.deepcopy(original.body[0]))
        else:
            normalized.append(copy.deepcopy(node))
    expected = [node for node in original.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    assert dump(ast.Module(body=normalized, type_ignores=[])) == dump(ast.Module(body=expected, type_ignores=[])), rel
    assert imports(original) <= imports(tree), (rel, 'removed import')
    # Actual whole-byte inverse, with preserved source/AST guards independently above.
    old_lines, new_lines = old.splitlines(keepends=True), text.splitlines(keepends=True)
    chunks = list(difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False).get_opcodes())
    inverse_lines = list(new_lines)
    for tag, a, z, b, y in reversed(chunks):
        if tag != 'equal':
            inverse_lines[b:y] = old_lines[a:z]
    inverse = ''.join(inverse_lines)
    assert inverse.encode('utf-8') == (E / 'before' / rel).read_bytes()
    byte_inverse[rel] = {'before': sha(old.encode('utf-8')), 'after': sha(text.encode('utf-8')), 'inverse': sha(inverse.encode('utf-8')), 'changed_spans': [{'kind': tag, 'before_line_range_zero_based': [a,z], 'after_line_range_zero_based': [b,y], 'before_sha256': sha(''.join(old_lines[a:z]).encode('utf-8')), 'after_sha256': sha(''.join(new_lines[b:y]).encode('utf-8'))} for tag,a,z,b,y in chunks if tag != 'equal']}
    old_defs[rel] = {'before_definition_count': len(before_defs), 'preserved_whole_definition_source': preserved, 'authorized_changed_old_definitions': sorted(set(before_defs) & allowed_defs[rel]), 'new_definitions': sorted(set(after_defs) - set(before_defs)), 'added_imports': sorted([list(x) for x in imports(tree) - imports(original)], key=str)}

# Old product operations remain original: only these App members changed.
for rel, class_name, changed, added in [
    ('src/trader_dash/app.py', '_Input', {'of'}, set()),
    ('src/trader_dash/app.py', '_HTTP', {'_send','_admit','__call__'}, {'_disable','_request'}),
    ('src/trader_dash/core.py', 'PortalCoreClient', set(), {'disable'}),
]:
    old_text = (E / 'before' / rel).read_text(encoding='utf-8')
    original = definitions(ast.parse(old_text))[class_name]
    current = definitions(trees[rel])[class_name]
    old_members, current_members = definitions(original), definitions(current)
    assert set(current_members) - set(old_members) == added
    for name in old_members:
        if name not in changed:
            assert dump(old_members[name]) == dump(current_members[name]), (rel, class_name, name)
            assert span(old_text, old_members[name]) == span(texts[rel], current_members[name]), (rel, class_name, name, 'source')
    normalized = copy.deepcopy(current)
    normalized.body = [copy.deepcopy(old_members[n.name]) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in changed else n for n in normalized.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or n.name not in added]
    assert dump(normalized) == dump(original)

# All 52 original tests and all old helper bodies except the finite role adapter held.
fixture = 'tests/unit/dash/test_http_reads.py'
old_fixture = definitions(ast.parse((E / 'before' / fixture).read_text(encoding='utf-8')))
assert all(dump(node) == dump(definitions(trees[fixture])[name]) for name,node in old_fixture.items() if name.startswith('test_'))

def census(rel, names=None):
    rows = []
    for node in trees.get(rel, ast.parse((W / rel).read_text(encoding='utf-8'))).body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith('test_') or (names is not None and node.name not in names):
            continue
        count = 1
        params = []
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or ast.unparse(decorator.func) != 'pytest.mark.parametrize':
                continue
            value = ast.literal_eval(decorator.args[0])
            names_value = [n.strip() for n in value.split(',')] if isinstance(value,str) else list(value)
            assert 'request' not in names_value
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count *= len(decorator.args[1].elts)
            params.append({'names': names_value, 'rows': len(decorator.args[1].elts), 'literal_values_AST': [dump(x) for x in decorator.args[1].elts]})
        rows.append({'selector': rel+'::'+node.name, 'literal_cases': count, 'parameters': params, 'line': node.lineno})
    return rows

old52 = census(fixture) + census('tests/unit/dash/test_app.py')
assert len(old52) == 26 and sum(row['literal_cases'] for row in old52) == 52
trip = 'tests/architecture/test_tripwires.py'
before_trip = definitions(ast.parse((E / 'before' / trip).read_text(encoding='utf-8')))
after_trip = definitions(trees[trip])
mutants = {}
for name, count in [('test_portal_core_import_grant_cannot_admit_a_changed_native_context',19),('test_portal_app_framework_imports_cannot_admit_a_changed_context',13)]:
    a,b = before_trip[name],after_trip[name]
    assert [dump(x) for x in a.decorator_list] == [dump(x) for x in b.decorator_list]
    select = lambda n: next(x.value for x in ast.walk(n) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='replacements' for t in x.targets))
    assert dump(select(a)) == dump(select(b))
    assert dump(a.body[-1]) == dump(b.body[-1])
    assert sum(row['literal_cases'] for row in census(trip,{name})) == count
    mutants[name] = {'literal_cases':count,'parameter_payload_AST_exact':True,'replacement_dictionary_AST_exact':True,'expected_assertion_refusal_AST_exact':True}
new_arch_names = set(after_trip)-set(before_trip)
new = census('tests/unit/dash/test_http_disable.py') + census(trip,new_arch_names)
assert sum(row['literal_cases'] for row in new) == 54
selectors = save('FINAL_SELECTORS.json', {'status':'AST_ONLY_ALL_NEW54_RUNTIME_UNRUN','old52':old52,'new':new,'new_functions':len(new),'new_cases':54,'affected_original_architecture':census(trip,{n for n in allowed_defs[trip] if n.startswith('test_')}),'reserved_request_absent':True,'mutants':mutants})

# Closed native-scanner evidence reuse: compare only the exact actual reported AST operands.
raw_path = H / 'disable-original-scope-scan-v1/actual-v1/FINDINGS.json'
raw = json.loads(raw_path.read_text(encoding='utf-8'))
assert raw['finding_count'] == len(raw['findings']) == 12
old3dir = E / 'checkpoint-001-source3'
def operands(text, rel):
    tree = ast.parse(text)
    found = []
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom) and node.module in ('fastapi','starlette.types'):
            found.append((rel,'SCOPE-NET','imports '+node.module.split('.')[0],dump(node)))
        elif isinstance(node,ast.Import):
            for alias in node.names:
                if alias.name == 'socket':found.append((rel,'SCOPE-NET','imports socket',dump(node)))
        elif isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr == 'open_unix_connection':
            found.append((rel,'SCOPE-NET','calls open_unix_connection',dump(node)))
        elif isinstance(node,ast.Attribute) and ast.unparse(node) == 'WriteMethod.POST':
            found.append((rel,'SCOPE-STREAM','identifier POST',dump(node)))
    return sorted(found)
before_ops = sorted(x for rel in raw['targets'] for x in operands((old3dir/rel).read_text(encoding='utf-8'),rel))
after_ops = sorted(x for rel in raw['targets'] for x in operands(texts[rel],rel))
assert before_ops == after_ops
assert sorted((r['path'],r['rule'],r['detail']) for r in raw['findings']) == [x[:3] for x in after_ops]
raw_delta = save('RAW_FINDINGS_DELTA.json', {'status':'QUALIFIED_AST_DELTA_NOT_NEW_SCANNER_EXECUTION','original_actual_sha256':sha(raw_path.read_bytes()),'original_actual_result':'9a268ed43615d0b3ae81950b6cf958a66d32499c3d552bbb033eeebb0ff241d9','original_targets':raw['targets'],'current_targets':{p:pins[p] for p in raw['targets']},'exact12_reported_operand_AST_before_after_held':True,'operands':after_ops,'scope':'Only original measured12 operands, not a scanner fork or a claim of complete new scan. Full source inverses/closed approved delta and original scanner/conftest pins support Parent reuse decision.','runtime':'No scanner/test/helper/product module import/execution here.'})

inverse = save('FINAL_BYTE_INVERSE.json', {'status':'PASS','scope':'Whole7 original-before inversion (new test absent before), independently constrained by all other original definition source/AST, module statement/import and old member preservation guards.','paths':byte_inverse,'new_test_before_absent':True})
proof = save('FINAL_PROOF.json', {'status':'PASS_AST_AND_SOURCE_ONLY','old_definitions':old_defs,'old52_test_bodies_assertions_payloads_and_parameters_unchanged':True,'old_test_app_sha256':fixed['tests/unit/dash/test_app.py'],'original_read_body_AST_and_source_exact':True,'old19_and13_mutant_payloads_and_oracles_held':mutants,'fixture_scope':'Only _http_role_sources finite2 read+disable, original helper/prior/restoration and all old bodies unchanged. No native role credit.','NET_STREAM_scope':'Original measured12 operands unchanged by final narrow source deltas; exactly4POST contexts/two native connection owners; owned2 grant rows amended narrowly and new2 method rows. ExistingHTTP7/Pair4/APP2 source AST held except approved NET filtering in2 APP2 tests.','fixed_dependencies':fixed,'plan_pins':prep['plan_pins'],'compile':'All7 parsed/compiled without imports or code execution. Architecture callbacks not executed; AST proof is not pytest or native acceptance.','selectors':selectors,'raw_delta':raw_delta,'inverse':inverse})
assert {p:sha((W/p).read_bytes()) for p in pins} == pins
assert {p:sha((W/p).read_bytes()) for p in fixed} == fixed
C = E / 'checkpoint-003-final-source7'
assert not C.exists()
C.mkdir()
for p in pins:
    out=C/p;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes((W/p).read_bytes())
checkpoint = {'status':'SOURCE7_FROZEN_HOLD_STATIC_AND_PROOF_PASS_RUNTIME_UNRUN_NOT_MERGE_READY','claim':prep['claim_commit'],'source_pins':pins,'static':{'path':str(static_path),'sha256':sha(static_path.read_bytes()),'exact7_Ruff_format_strictMypy':'PASS'},'proof':proof,'inverse':inverse,'selectors':selectors,'raw_delta':raw_delta,'actual_findings':'9a268ed4 original measured12 retained; final delta is AST-qualified evidence reuse, not a new scan','new_functions':len(new),'new_literal_cases':54,'runtime':'UNRUN. Original read/pair52 and old19/13 are source-preserved/affected scopes, not newly passed here. Parent integrated review/defaultPG and healthy-only first precede released native runs. Native UID/provision/TLS/router/provider/paid/fullphase debt OPEN.','prior_failures_retained':['RUFF_INITIAL_FAILURE.json','static-tests2-001/RESULT.json','static-whole7-001/RESULT.json','static-whole7-002/RESULT.json'],'source_HOLD':True}
(C/'CHECKPOINT.json').write_text(json.dumps(checkpoint,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'checkpoint':str(C/'CHECKPOINT.json'),'sha256':sha((C/'CHECKPOINT.json').read_bytes()),'sources':pins,'proof':proof,'inverse':inverse,'selectors':selectors,'raw_delta':raw_delta,'new_functions':len(new),'new_cases':54},indent=2))

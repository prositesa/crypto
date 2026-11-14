from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'actual2-repair-author-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
release = json.loads((E / 'SOURCE_RELEASE_COMPANION.json').read_text(encoding='utf-8'))
static_path = E / 'static-002/RESULT.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
assert all(row['exit'] == 0 for row in static['checks'].values())
pins = static['sources']
assert {p:sha((W/p).read_bytes()) for p in pins} == pins
assert {p:sha((W/p).read_bytes()) for p in release['fixed']} == release['fixed']

def save(name, value):
    p = E / name
    assert not p.exists(), name
    p.write_text(json.dumps(value, indent=2)+'\n', encoding='utf-8', newline='\n')
    return {'path':str(p),'sha256':sha(p.read_bytes())}

def defs(tree):
    return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}

def field(tree, name):
    return next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name)

def source(text, node):
    first = min([node.lineno,*(d.lineno for d in getattr(node,'decorator_list',()))])
    return ''.join(text.splitlines(keepends=True)[first-1:node.end_lineno])

rel = 'src/trader_dash/app.py'
before = (E/'before'/rel).read_text(encoding='utf-8')
after = (W/rel).read_text(encoding='utf-8')
old, current = ast.parse(before), ast.parse(after)
od, cd = defs(old), defs(current)
assert set(cd)-set(od) == {'_initialize_safe_response'}
unchanged = {}
for name,node in od.items():
    if name in {'_HTTP','_Runtime'}:
        original_members,current_members=defs(node),defs(cd[name])
        assert set(original_members)==set(current_members)
        for method,original in original_members.items():
            actual=current_members[method]
            if method=='__init__':
                assert ast.unparse(actual.body[0])=='_sources()'
                assert ast.unparse(actual.body[1])=='_initialize_safe_response()'
                assert [dump(n) for n in actual.body[2:]]==[dump(n) for n in original.body]
                assert dump(actual.args)==dump(original.args)
            else:
                assert dump(actual)==dump(original),(name,method)
                assert source(after,actual)==source(before,original),(name,method,'bytes')
                unchanged[name+'.'+method]=sha(source(before,original).encode('utf-8'))
        restored=copy.deepcopy(cd[name]);restored.body=[copy.deepcopy(original_members['__init__']) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='__init__' else n for n in restored.body]
        assert dump(restored)==dump(node)
    else:
        assert dump(node)==dump(cd[name]),name
        assert source(before,node)==source(after,cd[name]),(name,'bytes')
        unchanged[name]=sha(source(before,node).encode('utf-8'))
assert all(name in unchanged for name in ('_framework','create_app','compose_http_app','_safe_error','_sources','_Runtime._refused'))

canonical = json.loads((E/'CANONICAL_SAFE_OPERANDS.json').read_text(encoding='utf-8'))
header_values=ast.literal_eval(field(current,'_SAFE_HEADERS').value)
expected_headers=tuple((k.encode('ascii'),v.encode('ascii')) for k,v in canonical['header_rows_ascii'])
assert header_values==expected_headers
body_value=ast.literal_eval(field(current,'_SAFE_BODY').value)
assert body_value==ast.literal_eval(field(old,'_SAFE_BODY').value)==canonical['body_ascii'].encode('ascii')
assert dump(field(current,'_SAFE_RESPONSE'))==dump(field(old,'_SAFE_RESPONSE'))
assert source(after,field(current,'_SAFE_RESPONSE'))==source(before,field(old,'_SAFE_RESPONSE'))
# Once-created retained tuple: only one production assignment, no per-request reseal.
stores=[n for n in ast.walk(current) if isinstance(n,ast.Name) and n.id=='_SAFE_RESPONSE' and isinstance(n.ctx,(ast.Store,ast.Del))]
assert len(stores)==1 and stores[0] is field(current,'_SAFE_RESPONSE').target
assert not any(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) for n in current.body)
helper=cd['_initialize_safe_response']
assert isinstance(helper,ast.FunctionDef)
body=helper.body[1:]
assert ast.unparse(body[0])=='http_source_declarations()'
assert isinstance(body[1],ast.Assign) and ast.unparse(body[1].targets[0])=='expected'
calls=[n for n in ast.walk(body[1]) if isinstance(n,ast.Call) and ast.unparse(n.func)=='policy.response_headers']
assert len(calls)==1
assert ast.unparse(calls[0])=='policy.response_headers(policy.ResponseKind.API)'
assert ast.unparse(body[2])=='http_source_declarations()'
assert ast.unparse(body[3])=='_sources()'
assert ast.unparse(body[4])=='function, code, headers, body = _SAFE_RESPONSE'
assert len(body)==6
assert not any(isinstance(n,(ast.Await,ast.Global,ast.Nonlocal)) for n in ast.walk(helper))
assert sum(isinstance(n,ast.Name) and n.id=='_initialize_safe_response' for n in ast.walk(field(current,'_FUNCTIONS')))==1
assert dump(field(current,'_SOURCES'))==dump(field(old,'_SOURCES'))

# Restore the app module AST by only the explicitly claimed regions.
normalized=[]
bare=next(n for n in old.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call))
for n in current.body:
    if isinstance(n,ast.FunctionDef) and n.name=='_initialize_safe_response':continue
    if isinstance(n,ast.ClassDef) and n.name in {'_HTTP','_Runtime'}:normalized.append(copy.deepcopy(od[n.name]));continue
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):
        if n.target.id=='_SAFE_BODY':normalized.append(copy.deepcopy(bare))
        if n.target.id in {'_SAFE_HEADERS','_FUNCTIONS'}:normalized.append(copy.deepcopy(field(old,n.target.id)));continue
    normalized.append(copy.deepcopy(n))
assert dump(ast.Module(body=normalized,type_ignores=[]))==dump(old)

test='tests/unit/dash/test_app.py'
tb=(E/'before'/test).read_bytes();ta=(W/test).read_bytes()
assert ta.startswith(tb)
told,tnew=ast.parse(tb.decode('utf-8')),ast.parse(ta.decode('utf-8'))
td0,td1=defs(told),defs(tnew)
assert set(td1)-set(td0)==set(release['new_test_functions'])
assert all(dump(n)==dump(td1[name]) for name,n in td0.items())
new=[]
for name in release['new_test_functions']:
    node=td1[name];count=1;params=[]
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and ast.unparse(d.func)=='pytest.mark.parametrize':
            names=ast.literal_eval(d.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else list(names);assert 'request' not in names;assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts);params.append({'names':names,'literal_rows':len(d.args[1].elts),'values_AST':[dump(n) for n in d.args[1].elts]})
    new.append({'selector':test+'::'+name,'literal_cases':count,'parameters':params,'line':node.lineno})
assert sum(r['literal_cases'] for r in new)==3
init_text=(W/'src/trader_dash/__init__.py').read_text(encoding='utf-8')
assert '.cache/linux-design/PLAN.md' in ast.get_docstring(ast.parse(init_text))
assert '.cache/brain-design/PLAN.md' in ast.get_docstring(ast.parse(init_text))

inverse={}
for p in release['source_paths']:
    original=(E/'before'/p).read_text(encoding='utf-8');actual=(W/p).read_text(encoding='utf-8')
    a,b=original.splitlines(keepends=True),actual.splitlines(keepends=True)
    edits=list(difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes());restored=list(b)
    for tag,a0,a1,b0,b1 in reversed(edits):
        if tag!='equal':restored[b0:b1]=a[a0:a1]
    assert ''.join(restored).encode('utf-8')==(E/'before'/p).read_bytes()
    ast.parse(actual);compile(actual,p,'exec',dont_inherit=True)
    inverse[p]={'before_sha256':sha(original.encode('utf-8')),'after_sha256':sha(actual.encode('utf-8')),'inverse_sha256':sha(''.join(restored).encode('utf-8')),'changed_line_spans':[{'tag':tag,'before':[a0,a1],'after':[b0,b1]} for tag,a0,a1,b0,b1 in edits if tag!='equal']}
inv=save('BYTE_INVERSE.json',{'status':'PASS','source3_whole_bytes':inverse,'app_AST_inverse_only_claimed_regions':True,'all_old_test_app_prefix_bytes_exact':True})
sel=save('SELECTORS.json',{'status':'AST_ONLY_NEW3_UNRUN','new':new,'new_cases':3,'reserved_request_absent':True,'affected_original_selectors':['tests/architecture/test_tripwires.py::test_the_early_portal_opens_only_its_own_package_and_names_both_plans','tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src','tests/unit/dash/test_app.py::test_runtime_source_hold_never_consumes_replaced_safe_response_operands','tests/unit/dash/test_http_reads.py::test_original_paired_http_read_reaches_native_core_without_mutation']})
proof=save('PROOF.json',{'status':'PASS_SOURCE_AST_ONLY_NOT_TEST_EXECUTION','headers_body_exact_original_C02ad_AST_derived_values':canonical,'literal_snapshot_has_no_header_donor_call_at_import':True,'original_safe_response_fn_code_tuple_source_AST_exact':True,'safe_error_refused_sources_and_all_factory3_whole_bodies_exact':True,'unchanged_definition_sources':unchanged,'owner_ctor_prefix_only':['original _sources()','sealed _initialize_safe_response() before all originalfields/effects'],'original_declaring_guard_before_and_after_original_headerfn_then_source_recheck_and_literal_equality':True,'no_safe_tuple_reassignment_or_late_request_recapture':True,'newhelper_once_in_FUNCTIONS_and_original_ctor_SOURCES_exact':True,'old52_all_business_test_prefix_AST_payload_oracles_and_safeoperand2_exact':True,'old_test_app_definition_count':len(td0),'remaining_source7_fixed':release['fixed'],'new3_not_run':True,'inverse':inv,'selectors':sel})
assert {p:sha((W/p).read_bytes()) for p in pins}==pins
assert {p:sha((W/p).read_bytes()) for p in release['fixed']}==release['fixed']
C=E/'checkpoint-001-final-source3';assert not C.exists();C.mkdir()
for p in pins:
    out=C/p;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes((W/p).read_bytes())
record={'status':'FROZEN_SOURCE3_STATIC_PROOF_PASS_HOLD_RUNTIME_UNRUN','claim_sha256':release['initial2_claim'],'test_amendment_sha256':release['support_test_amendment'],'sources':pins,'static':{'path':str(static_path),'sha256':sha(static_path.read_bytes()),'Ruff_format_strictMypy_exact3':'PASS'},'proof':proof,'inverse':inv,'selectors':sel,'original_NORMAL66_A':'RED12608PASS2FAIL/CLEAN/f8c61256 remainsRED; B neverstarted, no fullGREEN inferred','runtime':'UNRUN new3/failed2/affected; Parent review/currentoriginalPG and releasedfailed/affected only next. No import/test/scanner/native execution here.','held':'Source3 frozen; otherHTTP7/Disable197/healthz/security/factory3/APP2/sourceguards/old52/safeoperand2 exact within proved scope.','failures_retained':['CLAIM_PREPARATION_FAILURE_001.json','inline toolpolicy CreateProcess rejection recorded in beforeeditHF f3cd8b9ff8; corrected bounded workflow','static-001/RESULT.json']}
(C/'CHECKPOINT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'checkpoint':str(C/'CHECKPOINT.json'),'sha256':sha((C/'CHECKPOINT.json').read_bytes()),'sources':pins,'static':sha(static_path.read_bytes()),'proof':proof,'inverse':inv,'selectors':sel},indent=2))

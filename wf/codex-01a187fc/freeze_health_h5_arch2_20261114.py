from pathlib import Path
import ast
import base64
import difflib
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
A=H/'public-healthz-author-v1'; E=A/'h5-actual-arch2-repair-v1'; O=E/'checkpoint-001-final-h5-source10'; assert not O.exists()
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('rev-parse','HEAD')=='717e469de6aebdf2d788ccd8f704566089e7d4a1'
assert git('diff','--cached','--name-only')==''
claim=json.loads((H/'healthz-h5-and-actual-arch2-claim-v1/CLAIM.json').read_text(encoding='utf-8'))
changed=list(claim['source_paths3_before']); all_paths=changed+list(claim['other7_SOURCE10_held'])
raw={p:(W/p).read_bytes() for p in all_paths}; before={p:(E/'before'/p).read_bytes() for p in changed}
assert all(sha(before[p])==v for p,v in claim['source_paths3_before'].items())
assert all(sha(raw[p])==v for p,v in claim['other7_SOURCE10_held'].items())
static_path=A/'static-h5-final10-001/RESULT.json'; static=json.loads(static_path.read_text(encoding='utf-8'))
assert all(r['exit']==0 for r in static['checks'].values())
assert static['sources']=={p:sha(b) for p,b in raw.items()}
assert set(git('diff','--name-only').splitlines())==set(changed)|{'AGENTS.md'}

def defs(data):
    result={}
    def scan(node,prefix=''):
        for n in getattr(node,'body',[]):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                name=prefix+n.name;result[name]=n
                if isinstance(n,ast.ClassDef):scan(n,name+'.')
    scan(ast.parse(data.decode('utf-8')));return result
def span(data,node):return b''.join(data.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
security='src/trader_dash/security.py'; test='tests/unit/dash/test_http_healthz.py'; trip='tests/architecture/test_tripwires.py'
old,new=defs(before[security]),defs(raw[security])
changed_old={name for name in old if ast.dump(old[name])!=ast.dump(new[name])}
assert changed_old=={'PortalSecurity','PortalSecurity.healthz'}
for name in old:
    if name not in changed_old:assert span(before[security],old[name])==span(raw[security],new[name]),name
assert '_health_scope' in set(new)-set(old)
def assigns(data):
    result={}
    for n in ast.parse(data.decode('utf-8')).body:
        if isinstance(n,ast.Assign):
            for t in n.targets:
                if isinstance(t,ast.Name):result[t.id]=n
        elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):result[n.target.id]=n
    return result
oa,na=assigns(before[security]),assigns(raw[security])
assert all(ast.dump(n)==ast.dump(na[name]) for name,n in oa.items())
assert set(na)-set(oa)=={'_HTTP_HEALTH_ERRORS','_HTTP_HEALTH_PATH','_HTTP_HEALTH_FACTORY'}
method_source=na['_HTTP_METHOD_SOURCES'];assert ast.dump(method_source)==ast.dump(oa['_HTTP_METHOD_SOURCES'])
old_test,new_test=defs(before[test]),defs(raw[test])
assert all(ast.dump(n)==ast.dump(new_test[name]) for name,n in old_test.items())
new_runtime_names={'test_health_post_start_nested_delegate_drift_refuses_without_foreign_dispatch','test_health_primary_send_failure_survives_nested_delegate_drift'}
assert {n for n in set(new_test)-set(old_test) if n.startswith('test_')}==new_runtime_names
old_trip,new_trip=defs(before[trip]),defs(raw[trip])
allowed={'_assert_portal_disable_origins','_assert_portal_health_app'}
assert {n for n in old_trip if ast.dump(old_trip[n])!=ast.dump(new_trip[n])}==allowed
assert span(before[trip],old_trip['_portal_core_function'])==span(raw[trip],new_trip['_portal_core_function'])
assert all(ast.dump(n)==ast.dump(new_trip[name]) for name,n in old_trip.items() if name.startswith('test_'))
assert span(before[trip],old_trip['test_portal_health_third_owned_channel_refuses_same_raw_mutants'])==span(raw[trip],new_trip['test_portal_health_third_owned_channel_refuses_same_raw_mutants'])
old_origin=old_trip['_assert_portal_disable_origins']; new_origin=ast.parse(ast.unparse(new_trip['_assert_portal_disable_origins'])).body[0]
inputs=[n for n in ast.walk(new_origin) if isinstance(n,ast.Constant) and type(n.value)is str and n.value.startswith('_HTTP_METHOD_SOURCES: Final')]
assert len(inputs)==1 and inputs[0].value.count(', "_health_current", "healthz"')==1
inputs[0].value=inputs[0].value.replace(', "_health_current", "healthz"','')
assert ast.dump(new_origin)==ast.dump(old_origin)
ob=old_trip['_assert_portal_health_app'].body; nb=new_trip['_assert_portal_health_app'].body
cut=next(i for i,n in enumerate(ob) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='context' for t in n.targets))
assert [ast.dump(n) for n in ob[:cut]]==[ast.dump(n) for n in nb[:cut]]
assert len(nb)==cut+1 and ast.unparse(nb[-1])=='_assert_portal_health_delegates(security)'

inverse={}
for p in changed:
    left,right=before[p].splitlines(keepends=True),raw[p].splitlines(keepends=True);restored=[];edits=[]
    for kind,a,b,c,d in difflib.SequenceMatcher(None,left,right,autojunk=False).get_opcodes():
        if kind=='equal':assert left[a:b]==right[c:d];restored.extend(right[c:d])
        else:
            edits.append({'kind':kind,'old_lines':[a,b],'new_lines':[c,d],'old_base64':base64.b64encode(b''.join(left[a:b])).decode('ascii'),'new_base64':base64.b64encode(b''.join(right[c:d])).decode('ascii')});restored.extend(left[a:b])
    assert b''.join(restored)==before[p];inverse[p]=edits

def census(data,path):
    records=[]
    for name,n in defs(data).items():
        if not name.startswith('test_'):continue
        count=1;params=[]
        for dec in n.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                names=ast.literal_eval(dec.args[0]);names=[x.strip() for x in names.split(',')] if type(names)is str else list(names)
                assert 'request' not in names and all(type(x)is str for x in names)
                assert isinstance(dec.args[1],(ast.List,ast.Tuple));count*=len(dec.args[1].elts);params.append({'names':names,'rows':len(dec.args[1].elts)})
        records.append({'selector':path+'::'+name,'function':name,'literal_cases':count,'parameters':params})
    return records
runtime=census(raw[test],test); architecture=census(raw[trip],trip)
new_runtime=[r for r in runtime if r['function'] in new_runtime_names]
new_arch=[r for r in architecture if r['function']=='test_health_resumed_delegate_guard_refuses_same_raw_origin_mutants']
assert len(new_runtime)==2 and sum(r['literal_cases'] for r in new_runtime)==12
assert len(new_arch)==1 and new_arch[0]['literal_cases']==5
new17=new_runtime+new_arch
failed_names={'test_portal_health_transport_and_public_watchdog_context_are_closed','test_portal_disable_method_rows_and_all_original_raw_findings_are_closed'}
failed=[r for r in architecture if r['function'] in failed_names];assert len(failed)==2 and all(r['literal_cases']==1 for r in failed)
focused=failed+new17;assert len(focused)==5 and sum(r['literal_cases'] for r in focused)==19
first_name='test_unpaired_watchdog_health_reaches_real_current_core_without_effects'
assert all(r['function']!=first_name for r in focused)
old67=json.loads((A/'callback-origin-repair-v1/checkpoint-001-final-source10/ALL67_SELECTORS.json').read_text(encoding='utf-8'))
preserved=[r for r in runtime+architecture if r['selector'] in old67]
assert len(preserved)==24 and sum(r['literal_cases'] for r in preserved)==67
all84=preserved+new17;assert len(all84)==27 and sum(r['literal_cases'] for r in all84)==84
for p,b in raw.items():compile(ast.parse(b.decode('utf-8')),'<AST_ONLY_'+p+'>','exec')
literal=E/'LITERAL_PREDICATE_AST_QUALIFICATION.json';literal_record=json.loads(literal.read_text(encoding='utf-8'))
assert literal_record['security_sha256']==sha(raw[security]) and literal_record['architecture_sha256']==sha(raw[trip])
assert raw=={p:(W/p).read_bytes() for p in all_paths}
agents=(W/'AGENTS.md').read_bytes();assert agents.startswith((E/'before/AGENTS.md').read_bytes())
O.mkdir()
for p,b in raw.items():
    dest=O/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
(O/'WHOLE_SOURCE3_INVERSES.json').write_text(json.dumps(inverse,indent=2)+'\n',encoding='utf-8')
arrays={'FAILED2_SELECTORS.json':failed,'NEW17_SELECTORS.json':new17,'FOCUSED19_SELECTORS.json':focused,'PRESERVED67_SELECTORS.json':preserved,'ALL84_NEW_SCOPE_SELECTORS.json':all84}
selectors={}
for name,rows in arrays.items():
    (O/name).write_text(json.dumps([r['selector'] for r in rows],indent=2)+'\n',encoding='utf-8')
    selectors[name]={'sha256':sha((O/name).read_bytes()),'functions':len(rows),'literal_cases':sum(r['literal_cases'] for r in rows),'status':'AST_PREPARED_NOT_EXECUTED_NOT_PASS_IDS'}
cp={'status':'FROZEN_H5_PLUS_ACTUAL_ARCH2_SOURCE10_STATIC_PASS_RUNTIME_UNRUN_ROOT_IR_PENDING','head_at_freeze_before_sourcecommit':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),'source10':{p:sha(b) for p,b in raw.items()},'changed_source3':{p:{'before':sha(before[p]),'after':sha(raw[p])} for p in changed},
 'Rootclaim_sha256':'3328ffa3ef494ea4fca645bd6cae4a7aa8c8e5e2a2790b4ced8063720c508d43','own_beforeedit_pushed':'717e469de6aebdf2d788ccd8f704566089e7d4a1','other7rawheld':True,
 'security_oldbody_proof':{'only_oldbody_changed':'PortalSecurity.healthz','old_check_refuse_health_current_read_write_bootstrap_andallother_methodbodybytes_exact':True,'alloldpassivedeclarations_includingMETHODS9_AST_exact':True,'newfinitepath':'current/check/refuse +Definition.check/status/event-errorconstructors, exact8 closuremetadata rows +exact3 errorclass origin namespaces; no crawler','guard_lifetime':'Original privatefactory is authenticated beforeinitialcall; it returns local original verifier/refusal closures beforeyield. Source primitives/metadata reevaluated beforeeverydispatch; no late mutableglobalhelper. Request-scoped fixed CustodyHeldError createdbeforeyield, originalrefuser usedonlywhenreauthenticated; neverchangedself._refuse.'},
 'architecture_proof':{'oldgeneric_portal_core_function_decoratorban_byteexact':True,'health_context':'exactoneactualcontextmanager fromactualunaliasedstdlibimport; no genericdecorator exemption','disableMETHODSinput':'old7prefix/order +exactownedhealth2suffix9; oldhelperinverseexact exceptthisoneconstant','old12channelmutantbodybytesandalloldtestbodies_ASTexact':True,'health_guardoldfields_sendbody_ASTprefixexact':True,'literal_predicates_AST_only_qualification':str(literal),'literal_qualification_sha256':sha(literal.read_bytes()),'no_guard_callbacks_or_pytest_by_author':True},
 'tests':'All original67 casefunction bodies/decorators/payloads/oracles fixed exceptnecessaryimport. Append12 actualresponse.start class/instance/inplacecode donor0+primaryidentity/restoration; for_refuse alsoexistingownedpolicyholdtrigger toreachrefusalbranch. No retrospective503 claim. Append5 same-raw origin/order/instance/unchecked-refusal ASTmutants.',
 'selectors':selectors,'focused19_scope':'ONLYactualfailed2+new17; old195andfirst2notblanketreplayed. Broaderimportgraph/causalinputqualification belongsRoot; unchangedtestbodydoesnotbyitselfprovebehavior.',
 'static_path':str(static_path),'static_sha256':sha(static_path.read_bytes()),'all10_Ruff_format_strictMypy_zero':True,'inverse_sha256':sha((O/'WHOLE_SOURCE3_INVERSES.json').read_bytes()),
 'historical':{'originalsource9d':'9d15801f467a0a412b4c9cbc2e61e6728f39bdcb','first2':'PASS/CLEAN520a source9d only','remaining197':'195PASS2FAIL/CLEAN7c60575c8e22ca01673d8160fae7dda3f71fa37c797f615accb62a22dbfd1e23 source9d only','H5':'sourceIRdb74 only, not an observedruntime donor failure; currentrepaircontrolsUNRUN','initialstaticrefusals':'h5-security001 annotationcast; h5-source3-001/003/004 mechanical lint/format; preserved/no product relaxation'},
 'AGENTS_append_only':{'before':sha((E/'before/AGENTS.md').read_bytes()),'after':sha(agents)},'no_new_API_protocol_grant_role_or_permission':True,'runtime_gates_native_by_author':'NONE','phase6':'OPEN; realaccountsBLOCKEDP7P8, no Native1001/1002/default/TLS/cohort/wholegates/merge/release/deployacceptance',
 'next':'Publish3+AGENTS/HF, Gitidentitycompanion binds finalH/T/count/raw10, cleanreturnRoot allsourceHOLD. Root finalIR/currentPG thenonlyreleasedfailed/new/directlyaffected.'}
(O/'CHECKPOINT.json').write_text(json.dumps(cp,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(O),'checkpoint_sha256':sha((O/'CHECKPOINT.json').read_bytes()),'static_sha256':cp['static_sha256'],'selectors':selectors,'source3':cp['changed_source3']},indent=2))

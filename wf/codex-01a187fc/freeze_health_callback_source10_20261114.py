from pathlib import Path
from types import CodeType
import ast
import base64
import difflib
import hashlib
import json
import subprocess
import tomllib

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
A=H/'public-healthz-author-v1'; E=A/'callback-origin-repair-v1'; O=E/'checkpoint-001-final-source10'
assert not O.exists()
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args): return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('rev-parse','HEAD')=='dc995444d910d0b8896001d6a30fe46713151aca'
assert git('diff','--cached','--name-only')==''
assert set(git('diff','--name-only').splitlines())=={'src/trader_domain/canonical_json.py','src/trader_domain/health_wire.py','tests/unit/dash/test_http_healthz.py','AGENTS.md'}
previous=json.loads((A/'checkpoint-001-final-source9/CHECKPOINT.json').read_text(encoding='utf-8'))
paths=[*previous['source9'],'src/trader_domain/canonical_json.py']
raw={p:(W/p).read_bytes() for p in paths}
static_path=A/'static-final-source10-001/RESULT.json'
static=json.loads(static_path.read_text(encoding='utf-8'))
assert all(r['exit']==0 for r in static['checks'].values())
assert static['sources']=={p:sha(b) for p,b in raw.items()}
for p,digest in previous['source9'].items():
    if p not in {'src/trader_domain/health_wire.py','tests/unit/dash/test_http_healthz.py'}:
        assert sha(raw[p])==digest
canonical='src/trader_domain/canonical_json.py'; wire='src/trader_domain/health_wire.py'; tests='tests/unit/dash/test_http_healthz.py'
canonical_before=(E/'before'/canonical).read_bytes(); wire_before=(E/'before'/wire).read_bytes(); test_before=(E/'before'/tests).read_bytes()
assert raw[canonical].startswith(canonical_before)
def defs(data):
    return {n.name:n for n in ast.parse(data.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
old,new=defs(canonical_before),defs(raw[canonical])
assert all(ast.dump(n)==ast.dump(new[name]) for name,n in old.items())
assert set(new)-set(old)=={'health_canonical_check'}
old_test,new_test=defs(test_before),defs(raw[tests])
assert all(ast.dump(n)==ast.dump(new_test[name]) for name,n in old_test.items())
new_tests={name for name in new_test if name.startswith('test_') and name not in old_test}
assert new_tests=={'test_same_project_json_callback_code_refuses_before_dispatch_and_restores_health','test_actual_mapping_instancecheck_code_is_checked_before_project_json_dispatch','test_inherited_python_getter_code_and_closure_refuse_before_dispatch_and_restore'}
old_wire,new_wire=ast.parse(wire_before.decode('utf-8')),ast.parse(raw[wire].decode('utf-8'))
def canonical_import(tree):
    found=[n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module=='trader_domain.canonical_json']
    assert len(found)==1
    return found[0]
oi,ni=canonical_import(old_wire),canonical_import(new_wire)
old_aliases=[(n.name,n.asname) for n in oi.names]
new_aliases=[(n.name,n.asname) for n in ni.names]
assert [(n,a) for n,a in new_aliases if n not in {'HEALTH_CANONICAL_ORIGINALS','health_canonical_check'}]==old_aliases
assert [(n,a) for n,a in new_aliases if n not in {x for x,_ in old_aliases}]==[('HEALTH_CANONICAL_ORIGINALS',None),('health_canonical_check',None)]
assert ni.level==oi.level==0 and ni.module==oi.module
old_rows=wire_before.splitlines(keepends=True); new_rows=raw[wire].splitlines(keepends=True)
import_inverse=b''.join(new_rows[:ni.lineno-1])+b''.join(old_rows[oi.lineno-1:oi.end_lineno])+b''.join(new_rows[ni.end_lineno:])
original_wire=(A/'before'/wire).read_bytes()
assert import_inverse.startswith(original_wire)
for name in ('frame_length','_pack','_decode','encode_request','decode_reply','health_http_request','health_http_state','_health_http_storage_check'):
    assert ast.dump(defs(wire_before)[name])==ast.dump(defs(raw[wire])[name])
def import_keys(tree):
    return [(type(n).__name__,getattr(n,'level',0),getattr(n,'module',''),a.name,a.asname) for n in ast.walk(tree) if isinstance(n,(ast.Import,ast.ImportFrom)) for a in n.names]
before_imports=import_keys(old_wire); after_imports=import_keys(new_wire)
assert [r for r in after_imports if r[3] not in {'HEALTH_CANONICAL_ORIGINALS','health_canonical_check'}]==before_imports

# Preserve each actual source edit with a complete inverse to the frozen45 source.
inverses={}
for p,before in ((canonical,canonical_before),(wire,wire_before),(tests,test_before)):
    left,right=before.splitlines(keepends=True),raw[p].splitlines(keepends=True)
    restored=[]; edits=[]
    for kind,a,b,c,d in difflib.SequenceMatcher(None,left,right,autojunk=False).get_opcodes():
        if kind=='equal':
            assert left[a:b]==right[c:d]; restored.extend(right[c:d])
        else:
            edits.append({'kind':kind,'old_lines':[a,b],'new_lines':[c,d],'old_base64':base64.b64encode(b''.join(left[a:b])).decode('ascii'),'new_base64':base64.b64encode(b''.join(right[c:d])).decode('ascii')})
            restored.extend(left[a:b])
    assert b''.join(restored)==before
    inverses[p]=edits

def census(data,path):
    records=[]
    for name,n in defs(data).items():
        if not name.startswith('test_'):continue
        count=1; params=[]
        for dec in n.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                names=ast.literal_eval(dec.args[0]); names=[v.strip() for v in names.split(',')] if type(names)is str else list(names)
                assert 'request' not in names
                assert isinstance(dec.args[1],(ast.List,ast.Tuple))
                count*=len(dec.args[1].elts); params.append({'names':names,'rows':len(dec.args[1].elts)})
        records.append({'selector':path+'::'+name,'function':name,'literal_cases':count,'parameters':params})
    return records
http=census(raw[tests],tests)
arch=census(raw['tests/architecture/test_tripwires.py'],'tests/architecture/test_tripwires.py')
original60=json.loads((A/'checkpoint-001-final-source9/NEW60_SELECTORS.json').read_text(encoding='utf-8'))
old60=[r for r in http+arch if r['selector'] in original60]
new7=[r for r in http if r['function'] in new_tests]
assert len(old60)==21 and sum(r['literal_cases'] for r in old60)==60
assert len(new7)==3 and sum(r['literal_cases'] for r in new7)==7
all67=old60+new7
assert len({r['selector'] for r in all67})==24
first=[r for r in http if r['function']=='test_unpaired_watchdog_health_reaches_real_current_core_without_effects']
assert len(first)==1 and first[0]['literal_cases']==2
for p,data in raw.items(): compile(ast.parse(data.decode('utf-8')),'<AST_ONLY_'+p+'>','exec')

# Installed dependency trace, source/compile only: no package import or code execution.
trace_paths={'pydantic_model':'C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages/pydantic/_internal/_model_construction.py','pydantic_base':'C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages/pydantic/main.py','abc':'C:/Python314/Lib/abc.py','version':'C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages/pydantic/version.py'}
trace_raw={n:Path(p).read_bytes() for n,p in trace_paths.items()}
meta=ast.parse(trace_raw['pydantic_model'].decode('utf-8'))
metaclass=next(n for n in meta.body if isinstance(n,ast.ClassDef) and n.name=='ModelMetaclass')
native_aliases={}
for n in metaclass.body:
    if isinstance(n,ast.Assign):
        for t in n.targets:
            if isinstance(t,ast.Name) and t.id in {'__instancecheck__','__subclasscheck__'}:
                native_aliases[t.id]={'line':n.lineno,'value':ast.unparse(n.value)}
assert native_aliases['__instancecheck__']['value']=='type.__instancecheck__'
def code_paths(code,prefix=''):
    out={}
    for child in code.co_consts:
        if isinstance(child,CodeType):
            name=prefix+child.co_name; out[name]=list(child.co_freevars); out.update(code_paths(child,name+'.'))
    return out
codes={n:code_paths(compile(ast.parse(data.decode('utf-8')),'<SOURCE_COMPILE_ONLY_'+n+'>','exec')) for n,data in trace_raw.items() if n!='version'}
assert codes['pydantic_base']['BaseModel.__getattr__']==['__class__']
assert codes['pydantic_base']['BaseModel.__init__']==[]
assert codes['pydantic_base']['BaseModel.model_dump']==[]
assert codes['pydantic_model']['ModelMetaclass.__getattr__']==[]
assert codes['abc']['ABCMeta.__instancecheck__']==[]
assert all(Path(trace_paths[n]).read_bytes()==b for n,b in trace_raw.items())
mf_path=W/'src/trader_safebox/data/MANIFEST.toml'; mf=mf_path.read_bytes(); manifest=tomllib.loads(mf.decode('utf-8'))
listed={r['path'] for r in manifest['file']}
assert canonical not in listed and wire not in listed
assert raw=={p:(W/p).read_bytes() for p in paths}
agents=(W/'AGENTS.md').read_bytes(); assert agents.startswith((E/'before/AGENTS.md').read_bytes())
O.mkdir()
for p,b in raw.items():
    target=O/p; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(b)
(O/'WHOLE_SOURCE3_INVERSES.json').write_text(json.dumps(inverses,indent=2)+'\n',encoding='utf-8')
arrays={'NEW7_CALLBACK_SELECTORS.json':new7,'PRESERVED60_SELECTORS.json':old60,'ALL67_SELECTORS.json':all67,'FIRST_HEALTHY2_SELECTORS.json':first}
selectors={}
for name,rs in arrays.items():
    (O/name).write_text(json.dumps([r['selector'] for r in rs],indent=2)+'\n',encoding='utf-8')
    selectors[name]={'sha256':sha((O/name).read_bytes()),'functions':len(rs),'literal_cases':sum(r['literal_cases'] for r in rs),'runtime':'UNRUN_AST_ONLY_NOT_PASS_IDS'}
trace={'status':'SOURCE_AST_COMPILE_ONLY_NO_PACKAGE_IMPORT_NO_RUNTIME','source_pins':{n:{'path':trace_paths[n],'sha256':sha(b)} for n,b in trace_raw.items()},'ModelMeta_native_aliases':native_aliases,'compiled_freevars':{'BaseModel.__init__':[],'BaseModel.model_dump':[],'BaseModel.__getattr__':['__class__'],'ModelMetaclass.__getattr__':[],'ABCMeta.__instancecheck__':[]},'correction':'ModelMeta shadowing uses native type descriptors; only Mapping actualABCMeta Python path retained. No fabricated native CodeType/cell test; sharedABC fault onlysynchronousguard thenrestored beforeASGI. ModelMeta.__new__ class-creation graph intentionallynotcrawled.'}
(O/'ACTUAL_INHERITED_CALLBACK_PATH.json').write_text(json.dumps(trace,indent=2)+'\n',encoding='utf-8')
cp={'status':'FROZEN_SOURCE10_STATIC_PASS_RUNTIME_UNRUN_ROOT_IR_PENDING','head_at_freeze_before_sourcecommit':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),'source10':{p:sha(b) for p,b in raw.items()},'before_source45':'45f38151829b4a396786ed35335e3d9bf422bf7c','source45_originalPG72':'GREEN on original45 only; not retagged afterfix; no health runtime yet',
    'rootclaim':'b9fc24911b6502756a5d2b15cc61e9509d4e017eda9411a8c20c9cea4592e1ff','exactimportexception':'278d2ac573c2d2aa1b42d1ababa55fc4f7eeb555a4b6b43b3f469820d91bd84f','own_beforeedit_claims':['d1f75987710495c45b02ffcfd038a520f3c52d05','dc995444d910d0b8896001d6a30fe46713151aca'],
    'canonical_full_old_prefix_bytes_exact':True,'all_old_canonical_algorithms_IDs_grammar_limits_AST_exact':True,'wire_old_original_prefix_exact_after_onlydeclared2name_importinverse':True,'wire_originalschemas_codecs_and_existinghealth_request_state_body_AST_exact':True,'wire_import_oldnames_order_aliases_level_exact':True,
    'original60_all_bodies_params_payload_oracles_AST_exact':True,'other7_source9_paths_raw_held':True,'static_path':str(static_path),'static_sha256':sha(static_path.read_bytes()),'all10_Ruff_format_strictMypy_zero':True,
    'new_controls':'3functions7cases: project_plain/unique_keys in-placeCodeType2; actualMappingABCcode1; inheritedBase/Meta gettercode+Basegettercellreplaced/empty4. Healthyguard+genuineHTTPfirst/restoration; sharedfault synchronousonly, old60unchanged',
    'selectors':selectors,'inverse_sha256':sha((O/'WHOLE_SOURCE3_INVERSES.json').read_bytes()),'actual_source_trace_sha256':sha((O/'ACTUAL_INHERITED_CALLBACK_PATH.json').read_bytes()),'safeBoxManifest':{'sha256':sha(mf),'rows':len(manifest['file']),'canonical_wire_NOT_LISTED':True,'noMFedit':True},
    'AGENTS_append_only':{'before':sha((E/'before/AGENTS.md').read_bytes()),'after':sha(agents)},'preserved_static_refusal':'callback-source3-001/8fc46849 Ruff54statement/helperexport typing; fixed onlynewtest helperextraction+explicitMapping import, no waiver or runtime',
    'no_capability_or_protocol_change':True,'limits':'No product/helperimports/pytest/Docker/runtime/native/currentPG/router/main/sharedmemory. No arbitrarypackagecrawler/secondserializer/framework/Rootrole/ABI/permission or Phase1-4 reopening. Same GET/HEAD healthz; full6 OPEN, realaccountsBLOCKEDP7P8. Standard interpreter/library implementations trusted except finite actualconsumed callback path.',
    'next':'Publish source10+HF/AGENTS thenHOLD/cleanreturn; Root finalintegratedreview thennewcurrentPG/firsthealthy explicit release. Gitidentity companion binds actualpublishedH/T/count; no precommitHEAD/sourceclaim.'}
(O/'CHECKPOINT.json').write_text(json.dumps(cp,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(O),'checkpoint_sha256':sha((O/'CHECKPOINT.json').read_bytes()),'static_sha256':cp['static_sha256'],'selectors':selectors,'source10':cp['source10'],'manifest':cp['safeBoxManifest']},indent=2))

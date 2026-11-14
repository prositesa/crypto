"""Source-only custody proof and fresh canonical HANDOFF conflict resolution."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import copy
import difflib
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = H / 'disable-http-actual2-integration-claim-v1'
E = H / 'disable-http-actual2-integration-author-v1'
N = E / 'checkpoint-001-final-source9'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def text(*args):
    return git(*args).decode('utf-8').strip()
def dump(node):
    return ast.dump(node,include_attributes=False)
def funcs(raw):
    out={}
    def walk(body,prefix=''):
        for node in body:
            if isinstance(node,ast.ClassDef): walk(node.body,prefix+node.name+'.')
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)): out[prefix+node.name]=node
    walk(ast.parse(raw.decode('utf-8')).body)
    return out
def module_data(raw):
    out={}
    for node in ast.parse(raw.decode('utf-8')).body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): continue
        key=ast.unparse(node.target) if isinstance(node,ast.AnnAssign) else ','.join(ast.unparse(x) for x in node.targets) if isinstance(node,ast.Assign) else ast.unparse(node)
        assert key not in out
        out[key]=node
    return out
def imports(raw):
    return sorted((('from',node.module,node.level,tuple((a.name,a.asname) for a in node.names)) if isinstance(node,ast.ImportFrom) else ('import',None,0,tuple((a.name,a.asname) for a in node.names))) for node in ast.walk(ast.parse(raw.decode('utf-8'))) if isinstance(node,(ast.Import,ast.ImportFrom)))

assert not N.exists()
assert text('rev-parse','HEAD')=='208085cf9bb290b690d92dedc62d46bf3565cbcf'
assert text('rev-parse','MERGE_HEAD')=='52fda10bf9f501d35b5f0f4b73ccf8fd48f53662'
assert text('diff','--name-only','--diff-filter=U').splitlines()==['docs/HANDOFF.md']
assert text('diff','--name-only','HEAD').splitlines()==['AGENTS.md','docs/HANDOFF.md','src/trader_dash/__init__.py','src/trader_dash/app.py','tests/unit/dash/test_app.py']
claim=json.loads((C/'CLAIM.json').read_bytes())
pins={p:v['sha256'] for p,v in claim['forecast']['prospective_source9_metadata_and_pins'].items()}
raws={p:(W/p).read_bytes() for p in pins}
assert {p:sha(b) for p,b in raws.items()}==pins
st=json.loads((E/'static-source9-001/RESULT.json').read_bytes())
assert st['source9']==pins and st['status']=='PASS_STATIC_ONLY' and all(v['exit']==0 for v in st['checks'].values())
assert all(sha((W/p).read_bytes())==pin for p,pin in st['fixed_dependencies'].items())
stage_metadata={}
for entry in git('ls-files','--stage','-z').split(b'\0'):
    if entry:
        data,name=entry.split(b'\t',1)
        mode,oid,stage=data.decode('ascii').split()
        path=name.decode('utf-8')
        if path in pins:
            assert stage=='0'
            stage_metadata[path]={'mode':mode,'oid':oid}
assert stage_metadata=={p:{'mode':v['mode'],'oid':v['oid']} for p,v in claim['forecast']['prospective_source9_metadata_and_pins'].items()}
old_app=git('show','HEAD:src/trader_dash/app.py')
new_app=raws['src/trader_dash/app.py']
up_app=git('show',claim['upstream']['head']+':src/trader_dash/app.py')
old_f,new_f,up_f=map(funcs,(old_app,new_app,up_app))
assert set(new_f)-set(old_f)=={'_initialize_safe_response'} and not(set(old_f)-set(new_f))
assert dump(new_f['_initialize_safe_response'])==dump(up_f['_initialize_safe_response'])
assert ast.get_source_segment(new_app.decode('utf-8'),new_f['_initialize_safe_response'])==ast.get_source_segment(up_app.decode('utf-8'),up_f['_initialize_safe_response'])
ctor_names={'_HTTP.__init__','_Runtime.__init__'}
old_method_bytes={}
for name,node in old_f.items():
    current=new_f[name]
    old_part=ast.get_source_segment(old_app.decode('utf-8'),node)
    new_part=ast.get_source_segment(new_app.decode('utf-8'),current)
    if name in ctor_names:
        assert [ast.unparse(n) for n in current.body[:2]]==['_sources()','_initialize_safe_response()']
        assert [dump(n) for n in current.body[2:]]==[dump(n) for n in node.body]
        prefix='        _sources()\n        _initialize_safe_response()\n'
        assert new_part.replace(prefix,'',1)==old_part
        old_method_bytes[name]='EXACT_AFTER_INVERSE_OF_ONLY2_PREFIX_CALLS'
    else:
        assert dump(current)==dump(node) and old_part==new_part,name
        old_method_bytes[name]='WHOLE_ORIGINAL_FUNCTION_SOURCE_AND_AST_EXACT'
old_global,new_global,up_global=map(module_data,(old_app,new_app,up_app))
assert set(old_global)-set(new_global)=={'http_source_declarations()'}
assert not(set(new_global)-set(old_global))
assert {p for p in set(old_global)&set(new_global) if dump(old_global[p])!=dump(new_global[p])}=={'_SAFE_HEADERS','_FUNCTIONS'}
assert dump(new_global['_SAFE_HEADERS'])==dump(up_global['_SAFE_HEADERS'])
functions_inverse=copy.deepcopy(new_global['_FUNCTIONS'])
assert isinstance(functions_inverse.value,ast.Call) and isinstance(functions_inverse.value.func,ast.Name)
assert functions_inverse.value.func.id=='tuple' and len(functions_inverse.value.args)==1 and not functions_inverse.value.keywords
generator=functions_inverse.value.args[0]
assert isinstance(generator,ast.GeneratorExp) and len(generator.generators)==2
owned_sources=generator.generators[0].iter
assert isinstance(owned_sources,ast.Tuple)
assert sum(isinstance(x,ast.Name) and x.id=='_initialize_safe_response' for x in owned_sources.elts)==1
owned_sources.elts=[x for x in owned_sources.elts if not(isinstance(x,ast.Name) and x.id=='_initialize_safe_response')]
assert dump(functions_inverse)==dump(old_global['_FUNCTIONS'])
assert imports(old_app)==imports(new_app)
old_lines=old_app.splitlines(keepends=True)
new_lines=new_app.splitlines(keepends=True)
opcodes=difflib.SequenceMatcher(a=old_lines,b=new_lines,autojunk=False).get_opcodes()
reversed_lines=list(new_lines)
changed=[]
for tag,a,b,c,d in reversed(opcodes):
    if tag!='equal':
        assert reversed_lines[c:d]==new_lines[c:d]
        reversed_lines[c:d]=old_lines[a:b]
        changed.append({'kind':tag,'before_lines':[a,b],'after_lines':[c,d],
                        'before_sha256':sha(b''.join(old_lines[a:b])), 'after_sha256':sha(b''.join(new_lines[c:d]))})
assert b''.join(reversed_lines)==old_app
old_test=git('show','HEAD:tests/unit/dash/test_app.py')
assert raws['tests/unit/dash/test_app.py'].startswith(old_test)
old139=json.loads((H/'disable-remaining139-preparation-v1/QUALIFICATION.json').read_bytes())
cache={}
selected={}
for selector,row in old139['selected_function_proof'].items():
    path,name=selector.split('::')
    if path not in cache: cache[path]=funcs((W/path).read_bytes())
    assert sha(dump(cache[path][name]).encode('utf-8'))==row['function_AST_sha256'],selector
    selected[selector]={'function_AST_sha256':row['function_AST_sha256'],'literal_cases':row['literal_cases'],'status':'ACTUAL_SOURCE9_AST_ONLY_RUNTIME_HOLD'}
assert len(selected)==44 and sum(x['literal_cases'] for x in selected.values())==139
for path in pins:
    if path.startswith('tests/'):
        for node in ast.walk(ast.parse(raws[path].decode('utf-8'))):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
                names=ast.literal_eval(node.args[0])
                names=names.split(',') if isinstance(names,str) else names
                assert 'request' not in [s.strip() for s in names]
companion=json.loads((C/'DOC_LESSON_COMPANION.json').read_bytes())
lesson=companion['lesson_literal']
agents=(W/'AGENTS.md').read_bytes()
old_agents=(E/'BEFORE_AGENTS.md').read_bytes()
assert agents.replace((lesson+'\n\n').encode('utf-8'),b'',1)==old_agents
assert agents.count(lesson.encode('utf-8'))==1
for p,pin in claim['plan_pins_before_after'].items(): assert sha((R/p).read_bytes())==pin
for p,pin in claim['tool_pins_before_after'].items(): assert sha((R/p).read_bytes())==pin
proof={'status':'SOURCE9_STATIC_AND_CUSTODY_PASS_RUNTIME_GATE_HOLD_PENDING_ROOT_INTEGRATED_REVIEW',
       'source9':pins,'source9_stage_modes_oids':stage_metadata,'source9_automatic_forecast_exact':True,
       'nonDocdelta_from_197_parent':['src/trader_dash/__init__.py','src/trader_dash/app.py','tests/unit/dash/test_app.py'],
       'manual_product_edits':False,'original6_otherfiles_byte_mode_oid_exact':True,
       'old_app_function_sources_AST':old_method_bytes,
       'app_import_module_level_name_alias_bindings_exact':True,
       'app_global_closed_delta':{'removed':'bare http_source_declarations() Expr','changed':['_SAFE_HEADERS','_FUNCTIONS'],'new_global_function':'_initialize_safe_response exact upstream'},
       'old52_and_disable54_business_data_oracles':'EXACT original source-preserved; neither runtime passed on this source9',
       'old_test_app_wholebyte_prefix_exact':True,'new2function3case_data':'EXACT upstream12e; their988 receipt source72c retained, notsource9 pass',
       'old139_actual_source9_literal_AST':{'functions':44,'literal_cases':139,'runtime':'HOLD_NOT_AUTHORIZED_NOT_PASSED; oldexcludedhealthy1 credit remains666 only'},
       'literal_reserved_request_absent':True,'plans':claim['plan_pins_before_after'],'tools':claim['tool_pins_before_after'],
       'fixed_static_input_count':len(st['fixed_dependencies']),'AGENTS_only_missing_literal_postfix_doc':True,
       'native_auth_flags_capabilities_or_routes_added_by_integration':False}
inverse={'app_before_sha256':sha(old_app),'app_after_sha256':sha(new_app),'app_inverse_sha256':sha(b''.join(reversed_lines)),
         'opcodes':list(reversed(changed)),'other6_exact':True,'test_app_whole_old_prefix_sha256':sha(old_test),
         'AGENTS_before_sha256':sha(old_agents),'AGENTS_after_sha256':sha(agents),'AGENTS_exact_lesson_inverse_sha256':sha(agents.replace((lesson+'\n\n').encode('utf-8'),b'',1))}
N.mkdir()
(N/'PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
(N/'BYTE_INVERSE.json').write_text(json.dumps(inverse,indent=2)+'\n',encoding='utf-8')
(N/'OLD139_ACTUAL_SOURCE9_AST_HOLD.json').write_text(json.dumps(selected,indent=2)+'\n',encoding='utf-8')
checkpoint={'status':'FROZEN_SOURCE9_STATIC_AND_PROOF_PASS_RUNTIME_HOLD_ROOT_REVIEW_NEXT',
            'claim_sha256':sha((C/'CLAIM.json').read_bytes()),'release_sha256':sha((C/'ROOT_MAIN_RELEASE.json').read_bytes()),
            'first_parent':'208085cf9bb290b690d92dedc62d46bf3565cbcf','upstream':claim['upstream']['head'],
            'sources':pins,'modes_oids':stage_metadata,'static_sha256':sha((E/'static-source9-001/RESULT.json').read_bytes()),
            'proof_sha256':sha((N/'PROOF.json').read_bytes()),'inverse_sha256':sha((N/'BYTE_INVERSE.json').read_bytes()),
            'old139_AST_sha256':sha((N/'OLD139_ACTUAL_SOURCE9_AST_HOLD.json').read_bytes()),
            'actual_old_healthy1_666':'fae9308f180445f3d38820ea1d4f8eb117608f0cbdcefe33aac11523cd1e54d8',
            'actual_upstream8_72c':'98819bbeefa40616d7bc4525af2097db92e812f9cdf51582db76190b21e27259',
            'old_whole_NORMAL66':'RED12608PASS2FAIL/f8CLEAN/BSTOP staysRED',
            'runtime_gates_native_IR_merge_release_deploy_full6':'NOT_ACCEPTED_OPEN; source9 integratedreview/gate authorization separate'}
(N/'CHECKPOINT.json').write_text(json.dumps(checkpoint,indent=2)+'\n',encoding='utf-8')
cp_sha=sha((N/'CHECKPOINT.json').read_bytes())

# Fresh canonical Root work board is the conflict-resolution base; no canonical code is folded.
canonical_path=R/'docs/HANDOFF.md'
canonical=canonical_path.read_bytes()
canonical_head=subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','main'],cwd=R,env=env).decode('ascii').strip()
conflicted=(W/'docs/HANDOFF.md').read_bytes()
hf_text=canonical.decode('utf-8')
lines=hf_text.splitlines()
nows=[s for s in lines if ' TO ROOT / CODEX-P5: PORTALDISABLE7 ' in s]
rows=[s for s in lines if s.startswith('| P6 paired provider disable consumer |')]
assert len(nows)==len(rows)==1
old_sentence='أُجيز دمج هذا الاعتماد في فرع التعطيل مع فحص مصدره الجديد قبل بقية حالاته.'
assert hf_text.count(old_sentence)==1
new_sentence='دُمج هذا الاعتماد تطويريًا في فرع التعطيل، ونجح الفحص الثابت للملفات التسعة وبراهين حفظ منطقها؛ المصدر مقفول حتى مراجعةRoot وتأهيل تشغيله الجديد.'
detail=('HTTP/disable-http-actual2-integration-author-v1/checkpoint-001-final-source9/CHECKPOINT.json SHA'+cp_sha
        +'; ordinary no-ff52f into197 firstparent208085, source9 init0e1/app7af7409c/Core835f/Securityeb0d/fixtureafb2/Disabletestc5a/scope7fe/trip505/testapp12e. '
        'Exact9 Ruff/format/strictMypy PASS949b2263; proof'+checkpoint['proof_sha256']+' inverse'+checkpoint['inverse_sha256']+'. '
        'Automaticapp matches forecast; no manualproductedit/sourceconflict. Original6 files/modes/OIDs fixed, app oldfunctions byte+AST held except only2 ctorprefixcalls/newupstreamhelper; old52/Disable54/old19+13 data/oracles held. '
        'Only upstreaminit/app/testapp source delta; HF resolved from fresh canonicalRoot current board preservingotherP5/P6, ONLYmissingdatedAGENTSlesson/postfixdoc withbyteinverse/no same72credit. '
        'Old44fn139literal AST now bound actualsource9 as DATA/HOLD, not runtime scope authorization or pass; oldhealthy1fae bound666 and actualHTTP8/PG988/e521 bound72c unchanged, neither transferred. '
        'Root source9 integratedreview/input/selector/defaultPG then separate runtime dispatch next; NO pytest/Docker/native/router/mainPRmerge/gates. '
        'OriginalNORMAL66 f8 RED12608P2F/CLEAN/BSTOP retained; no wholeREDupgrade, no newdisable semantics/otherwrites/grants/authflags/nativeUIDcredit. '
        'RealaccountsBLOCKEDP7P8; defaultTLS/cohort/otherconsumers/VERSION/finalgates/IR/verifiedmerge/release/deploy/full6 OPEN. Source9HOLD aftermergecommit/pushverify; originalsync56810LOCKHELD1/no mirrorcredit.')
now='ANSWER '+datetime.now(timezone.utc).isoformat()+' TO ROOT / CODEX-P5: PORTALDISABLE7 HTTP_DEPENDENCY_SOURCE9_FROZEN_STATIC_PASS_RUNTIME_HOLD; SBox/win-naji ownDisableW integration Git/index/HF. '+detail
row='| P6 paired provider disable consumer | Root01a1d35d-6f16 / SBox dependency integration Git/index/HF / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | SOURCE9_FROZEN_STATIC_PASS_RUNTIME_HOLD; '+detail+' |'
hf_text=hf_text.replace(nows[0],now,1).replace(rows[0],row,1).replace(old_sentence,new_sentence,1)
old_http_clause='SBox nowclaim-only197upstreamintegration scope9/forecastHF-onlyconflict, no actualmerge/runtime yet.'
new_http_clause='SBox197 ordinary upstreamdependency source9/staticPASS nowfrozen; runtimeUNRUN and Rootsource9review/inputqualification next.'
assert hf_text.count(old_http_clause)==1
hf_text=hf_text.replace(old_http_clause,new_http_clause,1)
# Prove preservation of every other canonical byte, including all unrelated P5/Version owner updates.
reversed_hf=hf_text.replace(now,nows[0],1).replace(row,rows[0],1).replace(new_sentence,old_sentence,1).replace(new_http_clause,old_http_clause,1).encode('utf-8')
assert reversed_hf==canonical
assert canonical_path.read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==conflicted
assert {p:sha((W/p).read_bytes()) for p in pins}==pins
(E/'CANONICAL_HANDOFF_RESOLUTION_BASE.md').write_bytes(canonical)
(W/'docs/HANDOFF.md').write_bytes(hf_text.encode('utf-8'))
(N/'HANDOFF_RESOLUTION.json').write_text(json.dumps({'canonical_main':canonical_head,'canonical_HF_sha256':sha(canonical),'conflicted_HF_sha256':sha(conflicted),
     'resolved_HF_sha256':sha(hf_text.encode('utf-8')),'inverse_to_exact_canonical_except_own_current_state':True,
     'changes':['ownDisableNow','ownDisableRow','ownintegrationArabicSentence','RootHTTPline ONLYstaleDisableintegrationclause'],
     'otherP5_P6_owners_bytes_preserved':True,'canonical_code_merged':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'checkpoint_sha256':cp_sha,'proof_sha256':checkpoint['proof_sha256'],'inverse_sha256':checkpoint['inverse_sha256'],
                  'static_sha256':checkpoint['static_sha256'],'canonical_HF_base':canonical_head,'source9_HOLD':True,'runtime_gates':False},indent=2))

from pathlib import Path
import ast,hashlib,json,subprocess,traceback
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';E=Path(__file__).parent

def xp(p):
    s=str(p);prefix=chr(92)*2+'?'+chr(92);return p if s.startswith(prefix) else Path(prefix+s)
def pin(p):
    b=xp(p).read_bytes();return {'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}
def write(n,obj):
    b=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode();xp(E/n).write_bytes(b);return hashlib.sha256(b).hexdigest()

def main():
    files=['src/trader/marketdata/candle_store.py','src/trader/admin/ctl/market_source.py','tests/unit/marketdata/test_candle_store_stream.py','tests/unit/ctl/test_stage_a_wiring.py','tests/unit/service/test_native_paper_order_records.py']
    current={n:pin(E/'candidate'/n) for n in files};original={n:pin(E/'original'/n) for n in files};assert all(pin(W/n)==original[n] for n in files)
    statics={}
    for n,row in current.items():
        for p in ('STATIC8_RESULT.json','STATIC7_RESULT.json','STATIC6_RESULT.json'):
            checks=json.loads(xp(E/p).read_text(encoding='utf-8'))['rows'];match=[x for x in checks if x['source']==n and x['source_sha256']==row['sha256']]
            if len(match)==2 and all(x['exit']==0 for x in match):statics[n]={'receipt':p,'sha256':pin(E/p)['sha256'],'input_exact':True};break
        assert n in statics,n
        compile(xp(E/'candidate'/n).read_bytes(),str(W/n),'exec',dont_inherit=True)
    rows=[];names=set();existing=0;old_dynamic=[]
    for n in files[2:4]:
        old=ast.parse(xp(E/'original'/n).read_text(encoding='utf-8'));new=ast.parse(xp(E/'candidate'/n).read_text(encoding='utf-8'));oldnames={x.name for x in old.body if isinstance(x,ast.FunctionDef)}
        for f in new.body:
            if not isinstance(f,ast.FunctionDef) or not f.name.startswith('test_'):continue
            cases=1;parameters=[];literals=[];dynamic=False
            for d in f.decorator_list:
                if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                    ns=ast.literal_eval(d.args[0]);ns=[x.strip() for x in ns.split(',')] if isinstance(ns,str) else list(ns);assert 'request' not in ns;parameters.extend(ns);names.update(ns)
                    if isinstance(d.args[1],(ast.List,ast.Tuple)):cases*=len(d.args[1].elts)
                    else:dynamic=True
                    if f.name not in oldnames:literals.append(ast.literal_eval(d.args[1]))
            if f.name not in oldnames:
                assert not dynamic
                rows.append({'selector':n+'::'+f.name,'line':f.lineno,'cases':cases,'literal_parameter_names':parameters,'literal_values':literals,'sha256':current[n]['sha256']})
            elif dynamic:old_dynamic.append(n+'::'+f.name)
            else:existing+=cases
    total=sum(x['cases'] for x in rows);assert total==22,total
    selector={'status':'AST_LITERAL_QUALIFIED_RUNTIME_UNCOLLECTED','new_functions':rows,'new_case_count':total,'affected_existing_positive':'tests/unit/ctl/test_stage_a_wiring.py::test_native_stage_a_uses_same_bundle_originals_and_fresh_coverage_observation','affected_positive_cases':1,'new_plus_affected_positive':total+1,'request_reserved':0,'parameter_names':sorted(names),'whole_two_test_files':'AFFECTED_RECOMMENDED_REGRESSION_UNRUN','known_old_literal_container_count':existing,'old_dynamic_count_unqualified':old_dynamic,'whole_two_files_count':None if old_dynamic else existing+total,'optional_PAGE_adds_tests':0}
    sel=write('SELECTORS.json',selector)
    scope=json.loads(xp(E/'WHOLE_SCOPE_AND_INVERSE_PROOF.json').read_text(encoding='utf-8'));assert all(scope['files'][n]['candidate_sha256']==current[n]['sha256'] for n in files[:4])
    page=json.loads(xp(E/'PAGE_CODE_LITERAL_PROOF.json').read_text(encoding='utf-8'));assert page['source_sha256']==current[files[0]]['sha256'] and page['page_after_sha256']==current[files[4]]['sha256']
    lifecycle={'status':'SOURCE_ONLY_RUNTIME_AND_TYPES_UNRUN','producer':['Exact existing Store closed/history/REST verification boundary records one current body+genuine Clock bracket per existing Frame.','Getters never sample Clock or renew timestamp; duplicate SAME does not renew; true history/REST verification may observe same DATA again.','Existing canonical Source authenticates earlier bound OwnedClockController constructor-origin before the NEW observation callback; collector data cannot nominate callback authority. Standalone Store has DATA only.','Only actual controller PUBLISHED completion maps producer bracket through invocation.expected_root.clock.snapshot. Nonusable/missing mapping remains unknown. No heartbeat/extra GET/age rule.','Private Frame keeps (body,bracket,mapping): mapping has immutable publication snapshot, original UTC and actual original published OwnedSeries. No Root/Runtime/Task/intent/debt or global instance registry/history/GC callback retained.','Same immutable history identity survives actual scalar-copy wrapper and normal later Clock publication. Matching uses original native C descriptors/all history fields; producer time is not recomputed from later Clock.','StageA revalidates actual Store against governing original row and original mapping; future/reversed/wrong/cross-series/malformed remains unavailable. Existing original error normalizer handles NEW prefix failures with cause retained.'], 'completion':['Private construction-only factory return3->4; original exported stage/read/published3 and role3/terminal2 preserved.','USED one-shot seal runs AFTER actual late role bindings; seals method Fn7 and is deleted. No new surviving raw authority builder.','Fresh local DATA fences carry authenticated originals across actual Clock callbacks and controller publication; closure comparisons are not a nominated authority.','No old method moved, new suppression or limit change. Exact whole AST inverse and raw reverse proof cover all enumerated additions.','Two old StageA assumptions (None timestamp/getter-now as-of) are explicit affected oracles.'], 'cycles':'Latest body references existing Store/Sym/Frame/Clock, a bounded collectible owned DATA cycle; existing source sink/Hub already cycle. Metadata-only function/class cycles have no new global strong instance root or GC callback. Actual collection not qualified.', 'pending':'Factory R8 completeness remains None; consumer join is a required separate author integration on same published mapping. No full factory/default/phase readiness claim.'}
    life=write('PUBLISHER_CLOCK_LIFETIME_AND_PENDING_JOIN.json',lifecycle)
    actions={'status':'AUTHOR_CACHE_ONLY','checks':'Configured Ruff/format exact final5 with input reuse; stdlib hash/AST/compile-only; no product imports/code execution or Windows test','preserved_failures':['STATIC1_RESULT.json','STATIC3_RESULT.json','STATIC4_RESULT.json','STATIC6_RESULT.json','SCOPE_PROOF_PREFIX_FAILURE.json','SCOPE_PROOF_COUNT_FAILURE.txt','FREEZE_PREPARATION_FAILURE1.json','pre-static1/','pre-static3/','pre-static4/','pre-static6/','static2-source-snapshot/'],'source_prep_issues':'Undefined error local, bracket lookup metadata and coherent collector-origin gap were found by finite read-only audit before qualification; fixed in final source and explicitly controlled. No runtime was run or cure claimed.','orchestration_issues':'Duplicate extended prefix, wrong added-statement count, and literal_eval of old enum-valued decorator were corrected with original failures preserved; no source semantics changed to fit proofs.','outside_actions':'No W/main/Git/Mypy/pytest/Docker/router/SSH edits or jobs. Root owns actual checks and integration.'}
    act=write('ACTION_LEDGER_AND_PRESERVED_FAILURES.json',actions)
    delivery=E/'delivery-r1'
    for n in files:
        p=delivery/n;xp(p.parent).mkdir(parents=True,exist_ok=True);assert not xp(p).exists();xp(p).write_bytes(xp(E/'candidate'/n).read_bytes());assert pin(p)==current[n]
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip();tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=W,text=True).strip()
    freeze={'schema':'CANDLE_ORIGINAL_OBSERVATION_SOURCE_FREEZE_R1','status':'FROZEN_SOURCE_RUFF_FORMAT_AST_COMPILE_ONLY_PASS_TYPE_AND_RUNTIME_UNRUN','owner':'/root/postcommit_controls; Root physical/type/runtime/Git integrator','lease_sha256':'e69f42c0bf7a97d6c6a5172917bdadf016d2e638a2383cbd7aa60d4f6dc8074c','proposal_sha256':'fb1b59c12631a97e3d6230a5152ee54b5b62b2ebd406a2ec31445c533d0eb117','W_head':head,'W_tree':tree,'original':original,'delivery':str(delivery),'files':current,'configured_statics':statics,'compile_only_all5':True,'patch':{'path':str(E/'CANDLE_OBSERVATION_ONLY.patch'),'sha256':pin(E/'CANDLE_OBSERVATION_ONLY.patch')['sha256']},'scope_proof':{'path':str(E/'WHOLE_SCOPE_AND_INVERSE_PROOF.json'),'sha256':pin(E/'WHOLE_SCOPE_AND_INVERSE_PROOF.json')['sha256']},'selectors':{'path':str(E/'SELECTORS.json'),'sha256':sel,'new_cases':22,'old_positive':1,'request':0},'publisher_lifetime_sha256':life,'action_ledger_sha256':act,'PAGE_literal_proof':page,'remaining':'Consumer completeness join, focused types, actual Linux/native tests, affected architecture, integrated review/full phase gates, merge/deploy/HANDOFF/sync not qualified here.'}
    assert all(pin(W/n)==original[n] for n in files)
    sha=write('SOURCE_FREEZE_R1.json',freeze)
    print(json.dumps({'path':str(E/'SOURCE_FREEZE_R1.json'),'sha256':sha,'patch':freeze['patch'],'proof':freeze['scope_proof'],'files':current,'new_cases':total,'old_positive':1,'request':0,'physical_originals_fixed':True},indent=2))

if __name__=='__main__':
    try:main()
    except Exception:
        xp(E/'FREEZE_PREPARATION_FAILURE2.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise

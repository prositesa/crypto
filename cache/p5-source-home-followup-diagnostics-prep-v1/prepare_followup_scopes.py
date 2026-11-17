from pathlib import Path
import ast
import difflib
import hashlib
import itertools
import json

R=Path('C:/Users/NSDAA/CRYPTO')
D=R/'.cache/p5-source-home-followup-diagnostics-prep-v1'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
P=C/'candle-completeness-observation-producer-preflight-v1'
H=R/'.cache/p5-source-home-fix-healthy1/DIAG-P5-SOURCE-HOME-FIX-HEALTHY1-A'
F=R/'.claude/worktrees/p5-source-home-fix-healthy1-a'
OLD=R/'.claude/worktrees/p5-candle-r8-actual68-a'
FACTORY=R/'.claude/worktrees/p5-factory-real-hub-failed7-a'
E=P/'clock-callback-issuer-remedy-r4-v1/actual-r8-history-preparation-failure-v1/root-helper-defining-home-cause-r4-v1/source-remedy-home-r1-v1/runtime-healthy1-preparation-v1'
I=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/source-imported-helper-home1-integration-20261117-v1/SOURCE_INTEGRATION.json'
PROTECTED='deploy/router/bootstrap.toml'
OID='007735c8c2f6a76bc7e5788597dbf8b32228b47f'

def xp(path):
    value=str(path)
    return path if value.startswith('\\\\?\\') else Path('\\\\?\\'+value.replace('/','\\'))

def read(path):return xp(path).read_bytes()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,raw):
    path=xp(path);assert not path.exists(),str(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
def enc(value):return (json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
def dump(path,value):write(path,enc(value))

before_raw=read(H/'BEFORE.json');assert sha(before_raw)=='2ffdb7734588c200939f36cc1d373591ccd35f5208d525703f31c1a93544c8b1'
before=json.loads(before_raw)
assert before['metadata_count']==2593 and before['public_RAW_count']==2592
assert before['files'][PROTECTED]['git_blob']==OID
assert before['files'][PROTECTED]['physical']=='UNREAD_UNQUALIFIED_NO_HASH_CREDIT'
assert [n for n,row in before['files'].items() if row['git_blob']==OID]==[PROTECTED]
assert before['head']=='534be19bf5afc230cce3a7fd542447867efa020f'
assert before['tree']=='ed449c2b341b31f727bf4b7432680fbd3dd2f6c6'

def frozen(name):
    assert name!=PROTECTED and name in before['files'] and before['files'][name]['git_blob']!=OID
    raw=read(F/name);assert sha(raw)==before['files'][name]['sha256'];return raw

stage='tests/unit/ctl/test_stage_a_wiring.py'
stream='tests/unit/marketdata/test_candle_store_stream.py'
factory='tests/unit/service/test_native_paper_inputs.py'
stage_raw=frozen(stage);stream_raw=frozen(stream);factory_raw=frozen(factory)
assert sha(stage_raw)=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'
assert sha(factory_raw)=='f1bc7e7f88b2766a2a1fb499d16f14d8ffc6595b47ace8c1edeb0c280cc21194'
service=frozen('src/trader/sys/service/paper_service.py')
assert sha(service)=='b1971cd06b835ebc6e2ae3e011d4ce220aaf58e904f5b89004f45b02b3a0e6c9'
summary_raw=read(OLD/'.cache/linux-gate/DIAG-P5-CANDLE-R8-ACTUAL68-A/run-0001/summary.json')
assert sha(summary_raw)=='2be3ecc5be5d8b803b6cc41d1f275491d5cd03eeda60baf599b9621b6494c231'
old_log=read(OLD/'.cache/linux-gate/DIAG-P5-CANDLE-R8-ACTUAL68-A/run-0001/pytest-A.log')
assert sha(old_log)=='14c49b15252045d652c22f8b1720532a9c8124e06c499e91eede57a3286fc1c8'
report=json.loads(summary_raw)['steps']['pytest-A']['report']
assert report['outcomes']=={'failed':54,'passed':14}
failed=[row['id'] for row in report['failures']]
assert len(failed)==len(set(failed))==54
assert set(line.split(' - ',1)[0][7:] for line in old_log.decode('utf-8').splitlines() if line.startswith('FAILED '))==set(failed)
r6raw=read(P/'clock-callback-issuer-remedy-r4-v1/source-context-seal-r6-v1/SELECTORS_R6.json')
assert sha(r6raw)=='7860a7a71c37bbf3aa23873b3fb653f3ef4b17f567ffcc45a92a9f483630456b'
r6=json.loads(r6raw);assert r6['total_literal_cases']==68 and r6['request']==0
healthy=stage+'::test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication'
assert healthy in failed
old_stage=read(OLD/stage)
assert sha(old_stage)=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'

def definitions(raw):return {n.name:n for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
old_test=definitions(old_stage);current_test=definitions(stage_raw)
assert len([n for n in current_test if n.startswith('test_')])==47
for name,node in old_test.items():
    if name.startswith('test_'):assert ast.dump(node,include_attributes=False)==ast.dump(current_test[name],include_attributes=False)

def inspect_selector(selector,raw):
    file,name=selector.split('::');node=definitions(raw)[name];parameters=[];ids=[]
    for dec in node.decorator_list:
        assert isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize'
        names=ast.literal_eval(dec.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else names
        assert 'request' not in names
        values=ast.literal_eval(dec.args[1]);assert isinstance(values,(list,tuple))
        explicit=next((ast.literal_eval(k.value) for k in dec.keywords if k.arg=='ids'),None)
        choices=list(explicit) if explicit is not None else [str(x) if not isinstance(x,(tuple,list)) else '-'.join(map(str,x)) for x in values]
        assert all(type(x) is str for x in choices)
        parameters.append({'names':names,'values':values,'ids':choices});ids.append(choices)
    cases=[selector] if not ids else [selector+'['+'-'.join(parts)+']' for parts in itertools.product(*reversed(ids))]
    return {'selector':selector,'line':node.lineno,'file_sha256':sha(raw),'literal_parameters':parameters,'case_count':len(cases),'case_ids':cases,'request':0}

A_selectors=[r['selector'] for r in r6['selectors'] if r['selector'].startswith(stage+'::') and r['selector']!=healthy]
A_rows=[inspect_selector(s,stage_raw) for s in A_selectors]
A_ids=[cid for row in A_rows for cid in row['case_ids']]
assert len(A_ids)==len(set(A_ids))==53 and set(A_ids)==set(failed)-{healthy}
stream_rows=[inspect_selector(r['selector'],stream_raw) for r in r6['selectors'] if r['selector'].startswith(stream+'::')]
assert sum(row['case_count'] for row in stream_rows)==14
b_runner=read(R/'_wf/codex-01a187fc/run_factory_real_hub_failed7_actual_20261117.py')
assert sha(b_runner)=='7962fb65d5188df6b180c7630579353bfa8485ad2a5f5266bdba3577a89f217f'
B_selectors=list(ast.literal_eval(next(n.value for n in ast.parse(b_runner).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SELECTORS' for t in n.targets))))
B_rows=[inspect_selector(s,factory_raw) for s in B_selectors]
B_ids=[cid for row in B_rows for cid in row['case_ids']]
assert len(B_selectors)==5 and len(B_ids)==len(set(B_ids))==7
old_b_raw=read(FACTORY/factory);assert old_b_raw==factory_raw
B_N=R/'.cache/p5-factory-real-hub-failed7/DIAG-P5-FACTORY-REAL-HUB-FAILED7-A'
b_start_raw=read(B_N/'START.json');b_start=json.loads(b_start_raw)
assert set(b_start['selectors'])==set(B_selectors) and b_start['expected_cases']==7
b_summary_raw=read(B_N/'ORIGINAL_summary.json');assert sha(b_summary_raw)=='549cc75ceda797a6505a11266d4faf0ee31c9a2f843e1fcf7ea67486294b2016'
b_report=json.loads(b_summary_raw)['steps']['pytest-A']['report'];assert b_report['outcomes']=={'failed':1}
b_log=read(B_N/'ORIGINAL_pytest-A.log');assert sha(b_log)=='914602c1f0a814585d87cb0cdc128f6efcf6f9bb6924d95356967b722442f412'
assert b_report['failures'][0]['id']==B_ids[0]
assert [line.split(' - ',1)[0][7:] for line in b_log.decode('utf-8').splitlines() if line.startswith('FAILED ')]==[B_ids[0]]
gate=frozen('scripts/linux_gate.py');gate_ast=ast.parse(gate)
budgets={n.target.id:ast.literal_eval(n.value) for n in gate_ast.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'PYTEST_TIMEOUT_S','SLOT_WAIT_S','BUILD_TIMEOUT_S','QUICK_TIMEOUT_S'}}
assert budgets=={'PYTEST_TIMEOUT_S':21600,'BUILD_TIMEOUT_S':5400,'QUICK_TIMEOUT_S':120,'SLOT_WAIT_S':21600}
base_runner=read(E/'run_source_home_fix_healthy1.py');base_archive=read(E/'archive_source_home_fix_healthy1.py')
assert sha(base_runner)=='0982fcddd79743a3b4388b46c9448b501adcf1be54b3477c492a5cf7acf1fa12'
assert sha(base_archive)=='536a21f1d7f3fea3ef61731a9b6aa6288699ba92f810776a282917b38faaa311'


def replace_all(raw,edits):
    text=raw.decode('utf-8')
    for old,new in edits:
        assert old in text,old;text=text.replace(old,new)
    result=text.encode('utf-8');restored=text
    for old,new in reversed(edits):
        assert new in restored,new;restored=restored.replace(new,old)
    assert restored.encode('utf-8')==raw
    return result

packets={}
for key,selectors,rows,count,label,stem,scope in [
 ('A',A_selectors,A_rows,53,'DIAG-P5-CANDLE-FAILED53-HOME-A','candle_failed53_home','CANDLE_FAILED54_MINUS_CURRENT_HEALTHY1_NO_OLD14_REPLAY'),
 ('B',B_selectors,B_rows,7,'DIAG-P5-FACTORY-FAILED7-HOME-A','factory_failed7_home','FACTORY_ORIGINAL_FAILED1_UNRUN6_NO_OLD9_REPLAY')]:
    folder=D/key
    work='p5-'+stem.replace('_','-')+'-a'
    output='p5-'+stem.replace('_','-')+'/'+label
    common=[('p5-source-home-fix-healthy1-a',work),('p5-source-home-fix-healthy1/',output.rsplit('/',1)[0]+'/'),('DIAG-P5-SOURCE-HOME-FIX-HEALTHY1-A',label)]
    text=base_runner.decode('utf-8')
    old_select=next(line for line in text.splitlines() if line.startswith('SELECTORS='))
    edits=[*common,(old_select,'SELECTORS='+repr(tuple(selectors))),('assert len(literal_inputs)==1 and total_cases==1',f'assert len(literal_inputs)=={len(selectors)} and total_cases=={count}'),("'expected_cases':1",f"'expected_cases':{count},'maxfail':1"),("'--label',LABEL,'--',*SELECTORS","'--label',LABEL,'--','--maxfail=1',*SELECTORS"),('DIAGNOSTIC_ONE_ORIGINAL_HEALTHY_CANDLE_OBSERVER_NOT_ACCEPTANCE',scope)]
    if key=='B':
        anchor="bsha=dump('BEFORE.json',before)"
        edits.append((anchor,"assert before['files']['tests/unit/service/test_native_paper_inputs.py']['sha256']=='f1bc7e7f88b2766a2a1fb499d16f14d8ffc6595b47ace8c1edeb0c280cc21194'\nassert before['files']['src/trader/sys/service/paper_service.py']['sha256']=='b1971cd06b835ebc6e2ae3e011d4ce220aaf58e904f5b89004f45b02b3a0e6c9'\n"+anchor))
    runner=replace_all(base_runner,edits)
    archive_edits=[*common,("assert start['expected_cases']==outer['expected_cases']==1",f"assert start['expected_cases']==outer['expected_cases']=={count}"),("'outcomes':report['outcomes'],","'outcomes':report['outcomes'],'expected_cases':start['expected_cases'],'maxfail':start['maxfail'],'unreported_selected_case_count':max(0,start['expected_cases']-sum(report['outcomes'].values())),")]
    archive=replace_all(base_archive,archive_edits)
    runner_path=folder/('run_'+stem+'.py');archive_path=folder/('archive_'+stem+'.py')
    write(runner_path,runner);write(archive_path,archive)
    compile(runner,str(runner_path),'exec');compile(archive,str(archive_path),'exec')
    original_defs={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(base_runner).body if isinstance(n,ast.FunctionDef)}
    new_defs={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(runner).body if isinstance(n,ast.FunctionDef)}
    assert original_defs==new_defs
    old_archive_defs={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(base_archive).body if isinstance(n,ast.FunctionDef)}
    new_archive_defs={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(archive).body if isinstance(n,ast.FunctionDef)}
    assert old_archive_defs==new_archive_defs
    write(folder/'RUNNER.patch',''.join(difflib.unified_diff(base_runner.decode('utf-8').splitlines(True),runner.decode('utf-8').splitlines(True),fromfile='original_source_healthy1.py',tofile=runner_path.name)).encode('utf-8'))
    write(folder/'ARCHIVE.patch',''.join(difflib.unified_diff(base_archive.decode('utf-8').splitlines(True),archive.decode('utf-8').splitlines(True),fromfile='original_healthy1_archive.py',tofile=archive_path.name)).encode('utf-8'))
    selector_packet={'scope':scope,'functions':rows,'expected_cases':count,'request':0,'status':'AST_ONLY_PREPARED_NOT_EXECUTED','source_head':before['head'],'source_tree':before['tree'],'original_A_failed54_summary':sha(summary_raw),'original_A_full_log':sha(old_log),'R6_selector_manifest':sha(r6raw),'excluded_current_healthy1':healthy if key=='A' else None,'excluded_old14_stream_cases':14 if key=='A' else None,'original_B_start':sha(b_start_raw),'original_B_summary':sha(b_summary_raw),'original_B_full_log':sha(b_log),'original_B_actual_failed':B_ids[0] if key=='B' else None,'original_B_unrun':6 if key=='B' else None,'all_selected_original_test_function_AST_preserved':True,'maxfail':1,'original_gate_budgets_seconds':budgets}
    dump(folder/'SELECTORS_AST_PREFLIGHT.json',selector_packet)
    proof={'whole_runner_raw_inverse':True,'whole_archive_raw_inverse':True,'all_original_helper_function_AST_exact':True,'runner_edits':edits,'archive_edits':archive_edits,'protected_NAME_OID_first_public2592_meta2593_845_f108_guards_unchanged':True,'maxfail1_only_pytest_option_added':True,'no_deadline_or_oracle_change':True,'no_expected_failure_or_trace_marker_requirement':True,'runtime':'UNRUN','Mypy':'UNRUN'}
    dump(folder/'DERIVATION_PROOF.json',proof)
    packet={'status':'READINESS_ONLY_NOT_RUNNING','scope':scope,'runner':{'path':str(runner_path),'sha256':sha(runner)},'archive':{'path':str(archive_path),'sha256':sha(archive)},'selectors_sha256':sha(read(folder/'SELECTORS_AST_PREFLIGHT.json')),'proof_sha256':sha(read(folder/'DERIVATION_PROOF.json')),'source_head':before['head'],'source_tree':before['tree'],'integration_path':str(I),'integration_sha256':'7f451e69231e573fbb2f6b81bbc97fd5c62b7ecce5b717227dcfcf2076dd2405','worktree':str(R/'.claude/worktrees'/work),'output':str(R/'.cache'/output),'expected_cases':count,'maxfail':1,'original_deadline_seconds':budgets,'execute_argv':['C:/Python314/python.exe','-I',str(runner_path),'--root-execute-integrated',str(I),'7f451e69231e573fbb2f6b81bbc97fd5c62b7ecce5b717227dcfcf2076dd2405'],'archive_argv':['C:/Python314/python.exe','-I',str(archive_path),'--root-archive-terminal'],'authoritative_whole_acceptance':False}
    dump(folder/'READINESS.json',packet)
    packets[key]={'readiness_sha256':sha(read(folder/'READINESS.json')),**packet}

dump(D/'SOURCE_AND_SCOPE_PROOF.json',{'healthy_cut_before_sha256':sha(before_raw),'protected_NAME_OID_checked_before_source_reads':True,'stageA_original47_test_AST_unchanged':True,'stageA97493':sha(stage_raw),'factoryf1bc':sha(factory_raw),'serviceb197':sha(service),'A_failed54_minus_current1_exact_53_set':True,'A_old14_passes_excluded':True,'B_original5functions7cases_exact':True,'B_actual1fail6unrun_preserved':True,'full_logs_parsed_without_truncation':True,'all_original_rules_and_resource_budgets_unchanged':True,'runtime':'UNRUN'})
dump(D/'READINESS.json',{'status':'PREPARED_NOT_EXECUTED_WAIT_ROOT_RELEASE','packets':packets,'source_and_scope_proof_sha256':sha(read(D/'SOURCE_AND_SCOPE_PROOF.json')),'phase5':'OPEN'})
print(json.dumps({'directory':str(D),'readiness_sha256':sha(read(D/'READINESS.json')),'scope_proof_sha256':sha(read(D/'SOURCE_AND_SCOPE_PROOF.json')),'A':packets['A'],'B':packets['B']},indent=2))

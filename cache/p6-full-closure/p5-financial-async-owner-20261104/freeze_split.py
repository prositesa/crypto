from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/p6-full-closure/p5-financial-async-owner-20261104';split=base/'split-goals'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(path,value):
    assert not path.exists(),path
    path.write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
assert sha((base/'SOURCE_READY.json').read_bytes())=='ee170d29827dc57aa73aec77d9a762bf46dcf45dc9cc4d066a87b2eebf6c6fd0'
old_ready=json.loads((base/'SOURCE_READY.json').read_text(encoding='utf-8'))
for name,pin in old_ready['files'].items():assert sha((base/'files'/name).read_bytes())==pin['sha256']
initial=json.loads((base/'readonly-input-pins.json').read_text(encoding='utf-8'))
unchanged={}
for name,expected in initial['files'].items():
    actual=sha((root/name).read_bytes());assert actual==expected,(name,expected,actual)
    unchanged[name]=actual
checks=json.loads((split/'ruff-fourth.json').read_text(encoding='utf-8'));assert all(x['exit']==0 for x in checks)
assert json.loads((split/'mypy-fourth.json').read_text(encoding='utf-8'))['exit']==0
key=json.loads((base/'report-key-dependency.json').read_text(encoding='utf-8'))
for name,pin in key['files'].items():assert sha((base/'dependency-files'/name).read_bytes())==pin
old=ast.parse((base/'files/src/trader/sys/service/financial_owner.py').read_text(encoding='utf-8'))
new=ast.parse((split/'financial-facade-v1/files/src/trader/sys/service/financial_owner.py').read_text(encoding='utf-8'))
def method(tree,name):
    cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='FinancialOwner')
    return next(x for x in cls.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==name)
def dump(node):return ast.dump(node,include_attributes=False)
old_if=next(x for x in method(old,'_check').body if isinstance(x,ast.If));new_if=next(x for x in method(new,'_check').body if isinstance(x,ast.If))
assert isinstance(old_if.test,ast.BoolOp) and isinstance(new_if.test,ast.BoolOp)
new_values=[dump(x) for x in new_if.test.values]
assert all(dump(x) in new_values for x in old_if.test.values)
old_for=next(x for x in method(old,'_check').body if isinstance(x,ast.For));new_for=next(x for x in method(new,'_check').body if isinstance(x,ast.For));assert dump(old_for)==dump(new_for)
old_tests=ast.parse((base/'files/tests/unit/service/test_financial_owner.py').read_text(encoding='utf-8'))
a_test=ast.parse((split/'retained-job-v1/files/tests/unit/service/test_retained_job.py').read_text(encoding='utf-8'))
name='test_held_real_writer_keeps_one_original_job_after_caller_leaves_and_drains_before_release'
old_fn=next(x for x in old_tests.body if isinstance(x,ast.FunctionDef) and x.name==name);a_fn=next(x for x in a_test.body if isinstance(x,ast.FunctionDef) and x.name==name)
old_asserts=[dump(x) for x in ast.walk(old_fn) if isinstance(x,ast.Assert)];a_asserts=[dump(x) for x in ast.walk(a_fn) if isinstance(x,ast.Assert)];assert all(x in a_asserts for x in old_asserts)
selectors={}
for goal,name in [('retained-job-v1','test_retained_job.py'),('financial-facade-v1','test_financial_owner.py')]:
    path=split/goal/'files/tests/unit/service'/name;tree=ast.parse(path.read_text(encoding='utf-8'));rows=[]
    for node in tree.body:
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith('test_'):continue
        count=1;dimensions=[]
        for deco in node.decorator_list:
            if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
                names=ast.literal_eval(deco.args[0]);values=ast.literal_eval(deco.args[1]);columns=names.split(',') if isinstance(names,str) else names
                assert all(x.strip()!='request' for x in columns);count*=len(values);dimensions.append({'names':names,'values':values})
        rows.append({'selector':'tests/unit/service/'+name+'::'+node.name,'cases':count,'dimensions':dimensions})
    selectors[goal]=rows
assert sum(row['cases'] for row in selectors['retained-job-v1'])==8
assert sum(row['cases'] for row in selectors['financial-facade-v1'])==7
assert not any('financial_owner' in dump(node) for node in a_test.body if isinstance(node,(ast.Import,ast.ImportFrom)))
proof={'original_ee170_and_218_plus_328_bytes_held':True,'actual_original_native_input_bytes_held':unchanged,'all_old_financial_guard_conditions_retained':len(old_if.test.values),'added_job_owner_guards':len(new_if.test.values)-len(old_if.test.values),'original_operation_method_seal_for_AST_held':True,'all_original_held_writer_outer_assert_AST_held':len(old_asserts),'goal_A_does_not_import_new_financial_facade':True,'literal_selectors_parsed_without_import':selectors,'reserved_request_absent':True,'all_11_original_cases':'A eight unchanged param dimensions; B native_conflict/fill + expired_deadline/fill + queued-expiry. B also adds expired_deadline/outcome success and actual foreign Store/financial/publication 3 guards. Expired admission no-effect oracles occur before the additional successful facade fill/outcome.','counts_rule':'Only actual tracked product/source/test/support/required tracked metadata belong to final CORE Git diff. SOURCE_READY/proofs/GOAL_PLAN stay at authorized ignored cache paths; their physical counts are separately reported, not invented tracked metadata. ROOT measures final diff including actual HANDOFF lines.'}
save(split/'PROOFS.json',proof)
proof_sha=sha((split/'PROOFS.json').read_bytes());plan_sha=sha((split/'GOAL_PLAN.json').read_bytes())
ready_hashes={}
for goal,source_name,test_name,label in [('retained-job-v1','retained_job.py','test_retained_job.py','Independent Core retained native-job lifetime capability'),('financial-facade-v1','financial_owner.py','test_financial_owner.py','SAME actual financial/Store/publication facade dependent on RetainedJob')]:
    folder=split/goal;files={}
    for name in ['src/trader/sys/service/'+source_name,'tests/unit/service/'+test_name]:
        path=folder/'files'/name;raw=path.read_bytes();assert not (root/name).exists(),name
        files[name]={'sha256':sha(raw),'bytes':len(raw),'lines':len(raw.splitlines()),'original':'ABSENT; new file','module_AST_sha256':sha(dump(ast.parse(raw.decode('utf-8'))).encode('utf-8'))}
    total=sum(x['lines'] for x in files.values())
    ready={'status':'PROSPECTIVE_SOURCE_READY_STATIC; FINAL_SIZE_UNMEASURED','claim':'ROOT01a187fc / native_ej_existing / win-naji; canonical2a0c82566; both goals claimed before code, no child tracked edits/Git/native/gates','goal':label,'files':files,'dependencies':{'original_financial_inputs':'../PROOFS.json '+proof_sha,'original_packet':'../../SOURCE_READY.json ee170d29827dc57aa73aec77d9a762bf46dcf45dc9cc4d066a87b2eebf6c6fd0','key_registration':key,'retained_job':ready_hashes.get('retained-job-v1','SELF independent; no new financial facade dependency')},'counts':{'actual_new_source_tests_support_lines':total,'new_support_files':0,'prospective_required_tracked_metadata_filenames':['docs/HANDOFF.md'],'tracked_metadata_lines_by_child':0,'actual_ROOT_metadata_diff':'UNMEASURED; no mandatory new tracked metadata file identified. ROOT final actual Git diff is authoritative.','headroom_before_400':400-total,'cached_common_goal_plan_lines':len((split/'GOAL_PLAN.json').read_bytes().splitlines()),'cached_proof_lines':len((split/'PROOFS.json').read_bytes().splitlines()),'cache_is_not_automatically_tracked_PR_metadata':True},'plan':'../GOAL_PLAN.json '+plan_sha,'checks':{'Ruff_check_format':'8/8 GREEN over four combined files, ../ruff-fourth.json','strict_mypy':'4 files GREEN; exact real44ae keys/deferred --shadow-file overlay, ../mypy-fourth.json/log','old_static_failures_preserved':'original first/second; split ruff-first/mypy-first and ruff-third/mypy-third preserved','native':'NOT RUN','independent_review':'OPEN'},'selectors':selectors[goal],'oracles':'Original native financial publication callbacks, actual held FULL WriterThread, original SQL/RAM/outbox/endstate/fill oracles. All eleven prior cases mapped in PROOFS; no assertion cuts, no new external test support, no native fixture/seal/source edits.','lifetime':'Finite waits shield one retained actual native callback; timeout/cancel retains debt and refuses duplicate/inflight admission. quiesce stops admission and waits actual completion WITHOUT an inner timeout. Actual test pool join precedes borrowed Store fixture disposal. release_ready is callback quiescence plus shutdown requested, never physical reap, rollback or transaction success.','debt':['Final actual Git diff <=400 including ROOT required tracked coordination not yet measured; do not label final size accepted.','Actual absolute deadline input is trusted composition DATA in SAME Store Clock, not an authenticated shim lease or EX-03 runtime acceptance.','Root44ae actual report-key registration remains separate unmerged/unaccepted prerequisite at this packet. No new key/default/financial policy.','Actual Engine/OutcomePublisher/shim producer and retained Core before_disposal/AsyncExitStack adapter wiring OPEN. Pending/failed finite close cannot authorize Store disposal.','Loop close/process kill/recovery and physical pool reaping are separate integration obligations.','Native x86/ARM/gates/mutations/integrated independent review/merge/release/deploy/phase acceptance OPEN.'],'next':'ROOT adopts exact independent goal inputs in dependency order, measures actual whole Git diff including required metadata, validates selectors/source identity then runs native focused checks/review/gates. No whole-phase acceptance.'}
    save(folder/'SOURCE_READY.json',ready);ready_hashes[goal]=sha((folder/'SOURCE_READY.json').read_bytes())
    print(json.dumps({'goal':goal,'SOURCE_READY_sha256':ready_hashes[goal],'files':files,'actual_source_test_support_lines':total,'cached_SOURCE_READY_lines':len((folder/'SOURCE_READY.json').read_bytes().splitlines())},indent=2))
print('PROOFS_sha256='+proof_sha)

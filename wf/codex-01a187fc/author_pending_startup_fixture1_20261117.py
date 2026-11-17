from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';D=R/'.cache/p5-pending-startup-fixture1-remedy-v1';NAME='tests/unit/service/test_default_paper_execution.py';sha=lambda b:hashlib.sha256(b).hexdigest()
E=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\original-universe-producer-observer2-test1-v1\typing-r2-v1')
claim=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_PENDING_STARTUP_FIXTURE_TEST1_CACHE_LEASE_20261117.json';assert sha(claim.read_bytes())=='845152adfa407dd25b56b99ccc54fbda7bc1f299fe2e7df17684757566484784'
assert not D.exists();D.mkdir(parents=True)
before={'permanent':(W/NAME).read_bytes(),'composite':(E/'candidate'/NAME).read_bytes()}
assert sha(before['permanent'])=='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b';assert sha(before['composite'])=='8362a456b014b0d544c50f6ac7f5a95029b3f40717b39967fc01fa03441369eb'
import_anchor=b'from trader.sys.service.paper_service import NativePaperService, NativePaperServiceUnavailableError\n'
new_import=b'from trader.sys.service.paper_runtime import NativePaperRuntime\n'+import_anchor
old_block=b'                    assert await service.start() is service.runtime\n'
new_block=b'''                    runtime = await service.start()
                    if runtime is None:
                        startup = service._startup
                        assert type(startup) is asyncio.Task
                        runtime = await asyncio.shield(startup)
                        assert service._startup is startup
                    assert type(runtime) is NativePaperRuntime
                    assert service.runtime is runtime
'''
results={};proofs={};static={}
for flavor,original in before.items():
    assert original.count(import_anchor)==original.count(old_block)==1
    candidate=original.replace(import_anchor,new_import).replace(old_block,new_block)
    assert candidate.replace(new_block,old_block).replace(new_import,import_anchor)==original
    base=D/flavor;path=base/'candidate'/NAME;path.parent.mkdir(parents=True);path.write_bytes(candidate);(base/'original.py').write_bytes(original)
    compile(candidate.decode('utf-8'),NAME,'exec')
    old_tree=ast.parse(original.decode('utf-8'));new_tree=ast.parse(candidate.decode('utf-8'))
    old_tests={n.name:ast.dump(n,include_attributes=False) for n in old_tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')};new_tests={n.name:ast.dump(n,include_attributes=False) for n in new_tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')}
    assert len(old_tests)==27 and old_tests==new_tests
    count=0
    for n in new_tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_'):
            cases=1
            for d in n.decorator_list:
                if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                    names=ast.literal_eval(d.args[0]);assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names,str) else set(names));cases*=len(ast.literal_eval(d.args[1]))
            count+=cases
    assert count==43
    ruff=R/'.venv/Scripts/ruff.exe'
    check=subprocess.run([str(ruff),'check','--stdin-filename',NAME,'-'],cwd=W,input=candidate,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
    formatting=subprocess.run([str(ruff),'format','--stdin-filename',NAME,'-'],cwd=W,input=candidate,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
    static[flavor]={'ruff_exit':check.returncode,'ruff_stdout':check.stdout.decode('utf-8'),'ruff_stderr':check.stderr.decode('utf-8'),'format_exit':formatting.returncode,'format_bytes_exact':formatting.stdout==candidate,'format_stderr':formatting.stderr.decode('utf-8'),'source_sha256':sha(candidate),'product_imports':False,'mypy':'UNRUN','runtime':'UNRUN'}
    (base/'STATIC1.json').write_text(json.dumps(static[flavor],ensure_ascii=False,indent=2),encoding='utf-8')
    assert check.returncode==0 and formatting.returncode==0 and formatting.stdout==candidate
    results[flavor]={'logical_path':NAME,'path':str(path),'sha256':sha(candidate),'bytes':len(candidate),'before_sha256':sha(original)}
    proofs[flavor]={'full_RAW_inverse':True,'all27test_AST_exact':True,'literal_cases':count,'request_absent':True,'original_assert_exception':'One NoneISNone assertion replaced by stronger actualruntime kind/identity after same retainedTask completion. All other original helper body statements/order exact.','shared_fixture_delta_only':True}
import difflib
for flavor in before:
    path=D/flavor/'FIXTURE_ONLY.patch';path.write_text(''.join(difflib.unified_diff(before[flavor].decode('utf-8').splitlines(True),(D/flavor/'candidate'/NAME).read_text(encoding='utf-8').splitlines(True),fromfile='before/'+NAME,tofile='after/'+NAME)),encoding='utf-8')
shared={'import_before':import_anchor.decode(),'import_after':new_import.decode(),'fixture_before':old_block.decode(),'fixture_after':new_block.decode(),'source_product_unchanged':True,'same_Task_creator':'OriginalService.start681-683 create_task thenretainsbeforefirstawait; no preyielddonor; capture onlyiforiginalreturnNone, shieldexistingTaskwithoutnewTask/restart, holderIS afterward.','bounds':'No new clock read/timeout/deadline/limit. Originalfinallyalreadyawaitedphysicaltask; move observation to successfulfixture setup. No localhardfixturetimeout; faulthandler120onlydumps.','composite_retirement':'RemoveONLYqualifiedobserverdelta fromcomposite; output MUST equal permanent candidate exacthash, neveroriginal574 afterthisfix.'}
(D/'SHARED_FIXTURE_DELTA.json').write_text(json.dumps(shared,ensure_ascii=False,indent=2),encoding='utf-8')
(D/'SOURCE_SCOPE_PROOF.json').write_text(json.dumps(proofs,ensure_ascii=False,indent=2),encoding='utf-8')
manifest={'lease':{'path':str(claim),'sha256':sha(claim.read_bytes())},'deliveries':results,'source_scope_proof':sha((D/'SOURCE_SCOPE_PROOF.json').read_bytes()),'shared_fixture_delta':sha((D/'SHARED_FIXTURE_DELTA.json').read_bytes()),'static':static,'old_tests':27,'literal_cases':43,'retirement_target_sha256':results['permanent']['sha256'],'type':'UNRUN','runtime':'UNRUN','phase5':'OPEN'}
(D/'SOURCE_FREEZE.json').write_text(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')
print(json.dumps({'directory':str(D),'freeze_sha256':sha((D/'SOURCE_FREEZE.json').read_bytes()),'deliveries':results,'shared_delta_sha256':manifest['shared_fixture_delta'],'scope_proof_sha256':manifest['source_scope_proof']},ensure_ascii=False))

from pathlib import Path
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
E=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/governed-root-control-20261106'
W=R/'.claude/worktrees/p6-governed-root-control'
ready=E/'v2/SOURCE_READY.json'
paths=['scripts/linux_gate.py','scripts/linux_si9_root_control.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_si9_root_control.py']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
assert head=='992f61f2925de765d35cc1fadb7732f8ca79596a'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
pins={n:sha(W/n) for n in paths}
assert all((W/n).read_bytes()==(E/'v2/files'/n).read_bytes() for n in paths)
assert sha(ready)=='964311de9f81f58d2e78363ae4193487826b9f3791c431c54af783b6f48379a0'
out={
 'status':'CLOSED_0_SOURCE_DELTA_ONLY','reviewer':'Root01a187fc / win-naji; nonauthor',
 'source':head,'source_ready_sha256':sha(ready),'files':pins,
 'original_review':sha(E/'INDEPENDENT_CRITICAL_REVIEW_ROOT_20261106.json'),
 'dispositions':[
  {'id':'ROOT-FD3-CUSTODY-PYTHON-OBSERVATIONS','status':'CLOSED_SOURCE',
   'evidence':'Actual anonymous FIFO fchown1010:1010/fchmod0600 before fork; consumer fstat owner/gid/mode/nlink/FIFO, native Python3.14.8, boolean-only KAT argv/environment and vault-key environment absence; fixed sanitized child argv/environment held. Canonical JSON strict judge binds all measured fields and both shipped source hashes; new negative neighbours retained.'},
  {'id':'ROOT-FD3-CLEANUP-RETIREMENT','status':'CLOSED_SOURCE',
   'evidence':'Both pipe allocations inside protected try. _retire attempts every owned numeric FD once, independently waits/kills/reaps direct child only while parentage remains proven, then raises uncertainty. No retry of ambiguous numeric FD; no successful report after cleanup failure. Real same-UID FD/stopped-child fault fixture is explicitly DATA, never Root acceptance.'}
 ],
 'reporting_disposition':'Inherited outer pytest mode/leg/floor fields are routing metadata only. Closed case has separate exact native schema and no pytest/JUnit outcomes; no ordinary pytest leg/floor was run or waived. Public reporting must call it the closed Root control, never a passing pytest leg.',
 'preserved_boundaries':['One fixed no-argument si9-fd3 case, no arbitrary command/path/FD/payload API','Root-owned protected initial snapshot and system interpreter; cached venv never executes as Root','Original broker, ordinary UID1000 legs, lock, target .2 refusal, six-slot ceiling and outer cleanup held','Public KAT and actual UID1010/FIFO custody are mechanical-only; no role/vault/installation/active-slot/capture/credential authority'],
 'native_executed_by_reviewer':False,'first_native_pending':True,'phase_closed':False,'no_scope_or_budget_waiver':True
}
p=E/'v2/INDEPENDENT_CRITICAL_REVIEW_ROOT_R2_20261106.json'
assert not p.exists()
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'review':str(p),'sha256':sha(p),'status':out['status'],'source':head}))

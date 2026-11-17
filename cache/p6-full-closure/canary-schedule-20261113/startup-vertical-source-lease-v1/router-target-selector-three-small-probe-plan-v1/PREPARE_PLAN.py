from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/c85-targets-standalone'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';O=B/'router-target-selector-three-small-probe-plan-v1'
HEAD='8581406cd165e62e4089b0da31320182c0485a20'
names=['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/store/test_e4_journal.py','tests/unit/store/test_writer_lock.py','tests/unit/domain/test_clock.py','tests/unit/store/e4_support.py','tests/unit/store/conftest.py','tests/conftest.py','tests/support/journal_wait.py','src/trader/store/writer_lock.py','requirements.lock','requirements-dev.lock']
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(path):return {'path':str(path),'sha256':sha(path.read_bytes())}
def git(*args):return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
def put(name,obj):
    p=O/name;assert not p.exists(),name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,indent=2)+'\n',encoding='utf-8');return pin(p)
assert git('rev-parse','HEAD')==HEAD
metadata={}
for line in git('ls-files','--stage','--',*names).splitlines():
    record,name=line.split('\t',1);mode,oid,stage=record.split();assert stage=='0' and not oid.startswith('007735');metadata[name]={'mode':mode,'oid':oid}
assert set(names)==set(metadata)
meta=put('SOURCE_METADATA.json',{'HEAD':HEAD,'tree':git('rev-parse','HEAD^{tree}'),'selected_inputs':metadata,'status':git('status','--porcelain','--untracked-files=no'),'no_runtime':True})
pins={};trees={}
for name in names:
    raw=(W/name).read_bytes();p=O/'public-inputs'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);pins[name]=metadata[name]|{'sha256':sha(raw),'bytes':len(raw)}
    if name.endswith('.py'):trees[name]=ast.parse(raw.decode('utf-8'))
wrapper=R/'_wf/claude-85437152/run_with_receipt.py';raw=wrapper.read_bytes();(O/'run_with_receipt.py').write_bytes(raw);wrapperpin=pin(wrapper)
selectors=[
 'tests/unit/store/test_e4_journal.py::test_client_collision_has_no_fallback_and_cannot_leave_orphan_audit',
 'tests/unit/store/test_writer_lock.py::test_acquire_writes_the_holder_record_and_release_blanks_it',
 'tests/unit/domain/test_clock.py::test_system_clock_monotonic_never_decreases',
]
tests=[]
for selector in selectors:
    name,function=selector.split('::');node=next(n for n in trees[name].body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function)
    assert not node.decorator_list,'Selected test must have no parametrize/skip decorators'
    lines=(W/name).read_bytes().splitlines(keepends=True);body=b''.join(lines[node.lineno-1:node.end_lineno])
    tests.append({'selector':selector,'literal_cases':1,'lines':[node.lineno,node.end_lineno],'body_sha256':sha(body),'AST_sha256':sha(ast.dump(node,include_attributes=False).encode())})
for name,tree in trees.items():
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            try:value=ast.literal_eval(node.args[0])
            except (ValueError,TypeError):continue
            params=value.split(',') if isinstance(value,str) else value
            assert 'request' not in [x.strip() for x in params],(name,node.lineno)
assert git('rev-parse','HEAD')==HEAD
for name,row in pins.items():assert sha((W/name).read_bytes())==row['sha256']
key=sha(b''.join(hashlib.sha256((W/name).read_bytes()).digest() for name in ['requirements.lock','requirements-dev.lock']))
jobs=[]
for target,address,hostname,gib in [('test','172.31.0.3','trader-test',6),('test2','172.31.0.4','trader-test2',4),('test3','172.31.0.5','trader-test3',4)]:
    label='DIAG-P56-SMALL-858-'+target.upper()+'-A';work=R/'.claude/worktrees'/('run-p56-small-858-'+target)
    command=['C:/Python314/python.exe','-I',str(O/'run_with_receipt.py'),str(work),label,'--diagnostic','router-pytest','--leg','A','--label',label,'--target',target,'--',*selectors]
    jobs.append({'target':target,'literal_login':'root@'+address,'port':22,'expected_hostname':hostname,'architecture':'aarch64','cpus_expected':16,'python_expected':'3.14.8','memory_max_expected_bytes':gib*1024**3,'source_HEAD':HEAD,'source_workname':str(work),'source_state_required':'Existing or Root-created dedicated detached clean exactHEAD clone; no new source changes. Three separate worknames prevent local numbered-run/report collisions. Not created in this planning task.','label':label,'argv':command,'literal_test_count':3,'expected_step':'pytest-A','expected_run_base':'/data/test-runs','expected_private_base':'/data/s','expected_venv':'/data/test-venv/'+key,'receipt':str(work/'.cache/linux-gate'/label/'receipt.json'),'canonical_receipt':str(R/'.cache/integration/receipts'/(label+'.json'))})
metrics={
 'existing_runner':{'inner_result':'machine, python, started_utc, max_rss_kib (resource.getrusage RUSAGE_CHILDREN peak), steps.pytest-A.seconds and exit; do not relabel as whole-container RSS','host_receipt':'before/after UTC and exact source/index/status; overall command wall is host monotonic stop-start in coordinator evidence, no wrapper change','router_summary':'target{name,hostname,host,lock}, router{run,removed,stale_lock,swept}, full child stdout/JUnit/report in original artifact'},
 'read_only_metrics_requested_for_Root_dispatch':{'timing':'One baseline and one after on each selected test target; while the three original runner invocations are live, sample each once per second for at most120s; observe only, never alter files/processes/cgroups. Not executed by plan author.','allowed_observations':['uname -m; getconf _NPROCESSORS_ONLN; /usr/local/bin/python3.14 --version or exact original ROUTER_PYTHON from pinned runner','/proc/self/cgroup and /proc/self/mountinfo to resolve actual target cgroup/mount IDs; do not assume root cgroup represents container','Resolved native cgroup v2 memory.current, memory.peak, memory.max, memory.events{oom,oom_kill,max}, cpu.stat; cgroup v1 equivalent only if actually observed and explicitly recorded','/proc/meminfo MemAvailable and MemTotal; aggregate host availability is informational, not per-container entitlement','Exact test directories /data/test-runs, /data/test-venv, /data/s; stat device/inode and mount identity without reading productdata; no unrelated data content; exact lock record and liveness through original runner-owned checks'],'forbidden':'No resetting memory.peak, lock breaking, chmod/chown, cache purge, package install, RouterOS action, production .2, or general filesystem scan. No reading secret files.','missing':'Any unavailable metric is UNKNOWN, never zero/empty/PASS. Source runner proves removal of run; separate readonly baseline proves pre-existing residue/namespace isolation.'},
 'availability_baseline':'Parent reports all3 uname availability pass only. No actual three-test run, memory or physical mount-isolation measurement is credited.',
}
plan={
 'at':datetime.now(timezone.utc).isoformat(),'status':'PLAN_READY_FOR_ROOT_QUICK_REVIEW_DO_NOT_DISPATCH','purpose':'One tiny native capacity observation batch for P5/6 supporting PR206 selector; not a gate or phase acceptance.',
 'authority':'Root-P5 explicit three-small-probe exception only. FullP5 retains first heavy native slot. Phases7-20 remain paused. Parent must confirm dispatch after reviewing this plan; no job has started.',
 'source':{'PR':206,'worktree':str(W),'HEAD':HEAD,'tree':git('rev-parse','HEAD^{tree}'),'source_metadata':meta,'pins':pins,'claim':pin(B/'router-target-selector-current-claim-v1/CLAIM.json'),'current_claim_result':pin(B/'router-target-selector-current-claim-v1/RESULT.json'),'source3_unchanged_from_bbeffa':True,'whole_source_boundary':'Parent has metadata-screened current complete source for old7 absence; coordinator must retain full original snapshot/capture guard before pack. These finite selector pins alone do not replace full archive qualification.'},
 'official_wrapper':{'original':wrapperpin,'frozen_copy':pin(O/'run_with_receipt.py'),'required_prefix':'845','actual_prefix_matches':wrapperpin['sha256'].startswith('845'),'unchanged':True,'diagnostic_semantics':'Wrapper argv --diagnostic BEFORE router-pytest; linux_gate itself has no --diagnostic switch. Never add it after --. Receipt remains DIAGNOSTIC_NOT_QUALIFYING.'},
 'selectors':tests,'expected_cases_each':3,'expected_cases_total':9,'workload_rationale':'Identical tiny workload on each target: one genuine WriterThread/CoreSQLite FULL startup+committed DbJournal reserve and audit rollback witness; one original fsynced lock record/acquire/release; one real SystemClock monotonic check. No mock-only load, synthetic new test, Hypothesis expansion or repeat loop.',
 'jobs':jobs,'venv_key':key,'metrics':metrics,
 'preconditions':[
 'Root review/release received; P5 coordinator confirms this one tiny concurrent batch does not steal first ready heavy P5 slot. No other jobs on any of the3 targets. If heavy P5 is ready, it takes precedence and this batch stays pending.',
 'Dedicated detached clean exact858 workname for each wrapper; complete source qualification/archive identity and wrapper exactSHA before/after. Do not run from branch worktree, and do not modify shared current source/HF.',
 'All3 availability exacthostname/root0/aarch64/16/Python3.14.8 and memory.max6/4/4GiB independently measured; no product protectedpaths. Target mount namespaces and /data device+inode/mount identity corroborate separate storage. Same /data path string alone is not physical-isolation proof.',
 'Every own run directory is absent before launch; no unrelated active/stale live runner. Existing venv cache may legitimately exist and must match original marker/lock-key. Empty means no active run and fresh per-run DATA, not deleting the whole /data or its allowed venv cache.',
 'Warm exact venv available on all3 before concurrent phase; if any is cold/invalid, HOLD rather than concurrently install3 environments. Separately authorized original warmup can occur later and is not credited as tiny probe.'
 ],
 'dispatch_protocol':'After all preconditions, coordinator releases three original wrapper commands from one host start barrier, one target each. Save exact UTC+monotonic launch/terminal times, PIDs, log paths. No sequential wait between launch commands; then collect each original terminal result and source receipt. This plan is data only, not an executed script.',
 'acceptance_for_small_batch_only':[
 'Exactly3PASS0other per target, no skip/xfail/deselection/collection error; ordinary diagnostic receipt source identity PROVEN_CLEAN_AND_UNCHANGED; inner machine/python exact; targetname/host/port match and runremoved true.',
 'All3 execution intervals overlap positively using native inner started_utc/pytest step window plus host capture. Simultaneous process dispatch alone does not prove simultaneous actual test work. If no measured overlap, result is INCONCLUSIVE for 3-way capacity, not an automatic repeat.',
 'No increase in per-target OOM/oom_kill; observed memorycurrent/peak below actualcap and host available recorded. RSS is process-child peak only. Missing cgroup attribution or mount isolation is UNQUALIFIED, not PASS.',
 'Cleanup each same-target run directory/private directory and processgroup is confirmed absent; native lock released and no liveness debt; no foreign run removed. Retain allowed immutable venv cache/marker; confirm no test DB escapes own ephemeral run/tmp.'
 ],
 'failure_and_cleanup':'On precondition failure launch none. After release, each original runner remains responsible for its own finally cleanup; a failure in one does not kill another outside the official cleanup path. Stop any unsent command and preserve partial logs/RED. Use existing official cleanup for exact owned run only if needed, with coordinator approval already bounded to this batch; never break active lock or manually rm -rf. Do not retry same source without a concrete repair/new authorization. A hang/time budget triggers coordinator cancellation of that owned wrapper and original cleanup, then verify removal/lock/processgroup before capacity release.',
 'budgets':'No product or test timeout changed. Tiny test workload estimated <seconds, but import/pack/SSH can dominate and is measured separately. Warm-venv precondition prevents concurrent installation load. Coordinator observation window120s is not test timeout; original runner PYTEST/router budgets remain pinned. If >120s, stop calling the experiment tiny and ask coordinator for disposition without allowing an unbounded new helper.',
 'outputs':['batch-start.json','per-target readonly metrics JSON with raw source paths/units/timestamps','original wrapper stdout/stderr+receipt','original native result/JUnit/report+summary','batch-terminal.json with overlap, resource delta, cleanup and diagnostic-only conclusion'],
 'not_done':'No source edits, worktree creation, Git mutation, gates/pytest/imports, Docker, SSH, native metric reads or network performed. No paused phase awakened.',
}
result=put('RESULT.json',plan)
cp=put('CHECKPOINT.json',{'status':'PLAN_ONLY_AWAIT_ROOT_REVIEW_AND_DISPATCH_RELEASE','result':result,'wrapper':pin(O/'run_with_receipt.py'),'selectors':tests,'jobs':jobs,'source_HEAD':HEAD,'no_dispatch':True})
print(json.dumps({'result':result,'checkpoint':cp,'wrapper':wrapperpin,'venv_key':key,'cases':9},indent=2))

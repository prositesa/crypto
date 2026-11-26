from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='7c41af038675b6deab473c506bfe78a6580c4368'
ENTRY='tests/hardening/h2/test_real_child_kill_loop.py'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def write(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
names=sorted(str(p.relative_to(OUT/'candidate')).replace('\\','/') for p in (OUT/'candidate').rglob('*.py'))
assert len(names)==4 and ENTRY in names
before=git('show',BASE+':'+ENTRY)
old=OUT/'before'/ENTRY;old.parent.mkdir(parents=True,exist_ok=True);old.write_bytes(before)
assert git('show','HEAD:'+ENTRY)==before and (ROOT/ENTRY).read_bytes()==before
patch='';inverse='';files=[]
for name in names:
    raw=(OUT/'candidate'/name).read_bytes();ast.parse(raw)
    previous=before if name==ENTRY else b''
    if name!=ENTRY:assert not (ROOT/name).exists()
    patch+=''.join(difflib.unified_diff(previous.decode().splitlines(keepends=True),raw.decode().splitlines(keepends=True),fromfile='a/'+name if previous else '/dev/null',tofile='b/'+name))
    inverse+=''.join(difflib.unified_diff(raw.decode().splitlines(keepends=True),previous.decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name if previous else '/dev/null'))
    files.append({'path':name,'before_sha256':sha(previous) if previous else None,'new':not previous,'candidate_sha256':sha(raw),'candidate':str(OUT/'candidate'/name),'lines':len(raw.splitlines())})
(OUT/'candidate.patch').write_text(patch,encoding='utf-8',newline='\n')
(OUT/'inverse.patch').write_text(inverse,encoding='utf-8',newline='\n')
checks=[]
for extra,name in [([], 'candidate.patch'),(['--directory',str((OUT/'candidate').relative_to(ROOT)).replace('\\','/')],'inverse.patch')]:
    args=['git','apply','--check',*extra,str(OUT/name)];p=subprocess.run(args,cwd=ROOT,capture_output=True)
    assert p.returncode==0,p.stderr.decode()
    checks.append({'args':args,'exit':p.returncode,'read_only':True})
write('patch-check.json',checks)
held=[
 'tests/hardening/h2/test_kill_loop.py',
 'tests/hardening/h2/cp_pwr_child.py',
 'tests/integration/execution/test_crash_kill.py',
 'tests/integration/execution/child_core.py',
 'tests/integration/execution/parent_loopback.py',
 'tests/integration/execution/parent_fills.py',
 'tests/integration/execution/filled_core.py',
 'tests/integration/execution/test_filled_kill.py',
 'tests/unit/execution/e11_support.py',
 'tests/unit/store/support.py',
 'tests/support/journal_wait.py',
 'src/trader/execution/engine.py',
 'src/trader/store/journal_db.py',
 'src/trader/store/runtime.py',
 'src/trader/adapters/sim/exchange.py',
 'src/trader_domain/venue_ports.py',
 'src/trader_domain/venue_models.py',
 'src/trader_domain/exec_journal.py',
 'tests/contract/transport/fake_server.py',
]
contracts=[]
for name in held:
    raw=git('show',BASE+':'+name)
    assert git('show','HEAD:'+name)==raw and (ROOT/name).read_bytes()==raw
    contracts.append({'path':name,'base_sha256':sha(raw),'current_exact_base':True})
write('held-contract-files.json',contracts)
plan=Path('C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md');raw=plan.read_bytes();lines=raw.decode().splitlines()
write('original-contract.json',{
    'decision':'H2-REAL-ENGINE-ORIGINAL-SIMULATION-SCOPE-20261126',
    'claim':BASE,'plan':{'path':str(plan),'sha256':sha(raw),'line':1785,'excerpt':'\n'.join(lines[1783:1788])},
    'source':'Original test_kill_loop.check_kill_loop and _restart_checks: exact POINTS(None,CP1,CP2a,CP2b,CP3,CPC), CYCLES200, SEED20261105, SERIAL_BASE7000, deterministic1..15minute outage and same injected simulated-boot changes.',
    'original_e11_dependencies':['AnsweringGate','SimAdmission','SimPlans','RowOrders','CrashJournal','CrashWrites','Publisher','sim_entry','sim_venue','observe','TIMING','Uncertainty','Vacant'],
    'scope':'Actual SIMULATION ExecEngine / actual synchronous=FULL WAL DbJournal in independent owned interpreters, same parent-owned model/log/database across200. Controlled dependencies confer no LIVE/SafeBox/provider or nativeRisk admission/OMS-financial authority.',
    'withdrawn_extras':'No percycle financial zero/release or200 nativeRisk admissions. Existing genuine nativeRisk/OMS CP/pair20/filled tests remain exact.',
})
write('source-proof.json',{
    'files':4,'product_source_changes':0,'tracked_author_changes':0,
    'real_core':'Each killed process constructs ExecEngine with original controlled E11 risk/plans and actual FULL DbJournal; CrashJournal delegates actual TX1/CAS. Never imports/raises SimulatedCrash. Popen has close_fds and own session; existing Child/ProcessHandle provide pidfd SIGKILL, bounded wait, real exit-code/reap and disposal.',
    'physical_points':{
       'COMPLETE':'Original engine submit returns RECORDED, then holds with original FULL database still open for actual SIGKILL.',
       'CP-1':'CrashJournal hold after actual reserve FULL, before claim_sent TX2; recovered only via original LocalEvidence.NOT_SENT/apply_evidence and actual never_sent on SIMULATION CREATED.',
       'CP-2a':'CrashJournal hold after actual claim_sent FULL, before bridge/network.',
       'CP-2b':'Child reports ONLY TX2_BEFORE_NETWORK, not execution. Parent waits its model submit_order and fsynced request log, holds actual response unread, then pidfd-kills; held response thread retires with an explicit bounded event.',
       'CP-3':'After actual classified JSON reply, original E11 publisher hold before evidence application/commit.',
       'CP-C':'After original E11 reducer plus actual journal note and terminal close_pending in same FULL writer transaction, before report; nonterminal ACK note uses actual FULL journal.note.',
    },
    'shared_state':'One ParentSimulation outside loop, one SimExchange, one append-only fsynced JSONL inode and one core/core.db path/inode through all200. Children have no local exchange or request-log writer. Exact original simulated clock/outage/boot selector, with actual kernel boot separately recorded unchanged: no physical reboot/power-loss claim.',
    'restart_oracles':['Actual new process reacquires dead holder lock and identical record payload hashes/client ids','Every current+old SENT remains SENT/UNKNOWN_OUTCOME, regardless injected boot selector','Only CREATED settles NOT_SENT','Second original resume is idempotent (reports and actual snapshot/audit head)','Current and oldest repeated intents DUPLICATE/no added request; final restart repeats all200 original intents','Per-cycle parent log prefix/record parity, unchanged log+DB inode, global unique client ids and exact original reached-venue count'],
    'simulation_only':'Every stored record is SIMULATION; load_row verifies no LIVE OrderRow. No native financial/Risk publication or reservation ledger is manufactured; no amount is released for SENT or accepted requests. Publisher uses existing journal APIs, no SQL data mutation/reset.',
    'bridge':'Fixed loopback POST only, bounded original LoopbackServer/HTTPConnection, strict native token/request/deadline JSON copy and actual ClassifiedWriteOutcome/VenueOrder JSON copy; no reclassification, retry, caller permission or LIVE BinanceTradeFace change.',
    'unchanged_real_guards':'All product/OS/UID/secret policy sources and genuine existing native kill/power/filled tests byte-held; only new test-only fixture transport uses SIMULATION. No runtime/gate/SSH/RouterOS by author.',
    'not_claimed':['NativeRisk200 admissions','Native financial settlement/reconciliation of these unresolved simulation rows','Host power loss/page-cache durability','SafeBox/Guard/CP4/protection obligations','Any runtime PASS,phase closure or speed improvement'],
})
result=json.loads((OUT/'static05/result.json').read_text());assert result['exit']==0
ruff=json.loads((OUT/'static05/ruff.json').read_text());assert len(ruff)==4 and all(r['Ruff_exit']==0 for r in ruff)
assert {r['path']:r['sha256'] for r in ruff}=={r['path']:r['candidate_sha256'] for r in files}
(OUT/'lesson.txt').write_text('H2 real-child stress must preserve the original test subject: SIMULATION ExecEngine plus actual FULL dispatch journal and one surviving venue/log/database over200 real process deaths. Adding percycle money settlement or nativeRisk200 admissions changes the requirement. A child pre-wire marker is not CP2b execution proof; the surviving parent must execute and durably log the request while withholding its response before pidfd SIGKILL. Never settle a LIVE OrderRow through system-only never_sent; this isolated simulation has no LIVE order or financial ledger.\n',encoding='utf-8')
manifest={
 'status':'IMMUTABLE_EXECUTABLE_ORIGINAL_H2_SIMULATION_200_REAL_CHILD_CANDIDATE_STATIC_PASS_RUNTIME_UNRUN',
 'base':BASE,'head_at_freeze':git('rev-parse','HEAD').decode().strip(),
 'coordinator_disjoint_current_changes':git('diff','--name-only',BASE,'HEAD').decode().splitlines(),
 'files':files,'patch':{'path':str(OUT/'candidate.patch'),'sha256':sha((OUT/'candidate.patch').read_bytes())},
 'inverse':{'path':str(OUT/'inverse.patch'),'sha256':sha((OUT/'inverse.patch').read_bytes())},
 'static':{'AST':'PASS4','Ruff':'PASS4','strict_Mypy':'PASS4','raw':str(OUT/'static05'),'owned_source_mirror_and_mypy_cache_removed':True},
 'runtime':'UNRUN; Root owns same integrated review/adoption and original200 Linux runtime/gates. No child/process/SSH/product runtime executed by author.',
 'normal_sync':'One normal initial and one AGENTS2 final attempt only; preserve safe.directory refusal, no loops/config/lock changes.',
 'open_PR_check':'gh config ACL denied, not absence.','evidence':[],
}
for name in ['patch-check.json','held-contract-files.json','original-contract.json','source-proof.json','lesson.txt','static05/ruff.json','static05/result.json','static05/mypy-plan.json','static05/mypy.stdout','static05/mypy.stderr']:
    manifest['evidence'].append({'path':str(OUT/name),'sha256':sha((OUT/name).read_bytes())})
write('manifest.json',manifest)
archive=OUT/'ORIGINAL-H2-SIMULATION-200.zip'
members=['manifest.json','candidate.patch','inverse.patch',*[str(p.relative_to(OUT)).replace('\\','/') for p in (OUT/'candidate').rglob('*.py')],*[str(Path(row['path']).relative_to(OUT)).replace('\\','/') for row in manifest['evidence']]]
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for name in members:z.write(OUT/name,name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert all(z.read(name)==(OUT/name).read_bytes() for name in members)
delivery={'manifest':str(OUT/'manifest.json'),'manifest_sha256':sha((OUT/'manifest.json').read_bytes()),'zip':str(archive),'zip_sha256':sha(archive.read_bytes()),'members':len(members),'CRC_and_bytes_verified':True}
write('DELIVERY.json',delivery)
print(json.dumps(delivery,indent=2))

"""Freeze this SAME claimed Source checkpoint. Static only; no native imports/run."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
C = Path('C:/Users/NSDAA/CRYPTO')
Q = C / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
OUT = Q / 'algo-prepared-receiver-v1'
BASE = 'e1f2d6294299c6f07dcd190f69c14b34ab659463'
FILES = [
 'src/trader/execution/protection.py',
 'src/trader/store/repos/recon_runtime.py',
 'src/trader/sys/service/recon_runtime.py',
 'tests/unit/service/test_native_recon_algo_receiver.py',
]

def git(*args):
 return subprocess.check_output(['git', *args], cwd=R).decode('utf-8').strip()

def sha(raw):
 return hashlib.sha256(raw).hexdigest()

def nodes(raw):
 tree=ast.parse(raw); result={}
 for n in tree.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
   result[n.name]=n
  elif isinstance(n,ast.ClassDef):
   result[n.name]=n
   for m in n.body:
    if isinstance(m,(ast.FunctionDef,ast.AsyncFunctionDef)):
     result[n.name+'.'+m.name]=m
 return result

def dumped(n):
 return ast.dump(n,include_attributes=False)

assert git('rev-parse','HEAD') == BASE
assert git('branch','--show-current') == 'codex/p5-native-reconciliation-runtime'
assert set(git('diff','--name-only').splitlines()) == set(FILES)
assert not git('diff','--cached','--name-only')
assert sha((Q/'CHILD_CHAIN_DELTA_PROPOSAL.json').read_bytes()) == '32e6fdaf2ba80bb2628c33260167d382fa6ebdb66a4ee15f1323cefe7195130a'

proof={
 'recorded_utc':datetime.now(timezone.utc).isoformat(),
 'grade':'SOURCE_STATIC_ONLY / ALL_86_NATIVE_RECEIVER_CASES_UNRUN',
 'owner':'/root/recon_takeover', 'source_pr':156, 'parent_pr':134,
 'claim_before_source':'5ecdcd5e8', 'parent':BASE,
 'approved_proposal_sha256':'32e6fdaf2ba80bb2628c33260167d382fa6ebdb66a4ee15f1323cefe7195130a',
 'effective_plan_sha256':'9d693939be2729ccd5d99607ee832337e8c6e8579b9486c903aee517bb19aa62',
 'files':{}, 'checks':[],
 'native_dispatches':0, 'router_mutations':0,
 'status':'SOURCE_WIP; not ready, merge/review/native/phase acceptance',
 'remaining':[
  'Actual original Source full-positive/default/PAPER/fullRuntime proof remains open.',
  'STREAM missing first-reception boot remains UNKNOWN; no donated current boot or deadline renewal.',
  'Actual original SYSTEM startup/actor/report producer is pending Root/E11; all external effect debt stays held.',
  'Absent/duplicate/ambiguous captured child remains pending; no GET/CID/newest/timestamp fallback.',
  'Existing class replacement/QUERY earliest-reception/absence original-source causal controls remain UNRUN and their original product guards/fences remain unchanged.',
  'Latest pregate06c static GREEN is historical; exact current clean pregate and all-owner affected native receipt still required.',
 ],
 'design':[
  'Actual Source captures exact original parent tuple order and retains actual same-pass read/packet/row/task/registry. Original child engine reducer executes once per selected real child; codec/replay does not execute it.',
  'VenueResult original constructor copies closed facts. The issued Source child separately retains original packet/row identities and authenticates equal original evidence copies, not impossible copy identity.',
  'Unique original targets are separate from sequential same-slot parent/child steps. One real Cover lock and full beforeimage CAS produce one complete current+all-retired successor.',
  'ONE original _recon_bytes(prepared._data) hash-equal sameFULL source-read metadata retains original pass/ReadSet/boot/window; no new ReconPublicationData construction or comparator replay in child path.',
  'Distinct closed chain-v1 audit/cover/outbox links the actual source sequence and next matching original five-field FULL marker/financial roots. ReadSet only is decoded to authenticate exact unique packet reception/outcome/native code/opaque child.',
  'All stage validators run before noawait loop installation; actual postCOMMIT receipt can outlive observer/logical capture retirement. Partial unexpected RAM failure remains honest debt/restart, not cross-RAM atomicity.',
  'All parent and child effects remain retained. No old current _act routing for retired, external replay, effect clear, shadow actor, clock resample or SYSTEM authority is introduced.',
 ],
 'source_authoring_findings_not_native_failures':[
  'Initial new fixture VenueResult generic type and non-variadic targets annotation corrected before execution.',
  'Original VenueResult source copying traced; evidence equality plus original packet/row identity retained before execution.',
  'Logical capture lifetime check applies before actual physical receipt only; genuine postCOMMIT provenance is retained independently of observer.',
  'New receiver complexity/literal-regex/format diagnostics corrected before execution; no timeout subject/assertion changed.',
 ],
}
all_old={}; all_new={}
for relative in FILES:
 raw=(R/relative).read_bytes(); before=subprocess.check_output(['git','show',BASE+':'+relative],cwd=R)
 old,new=nodes(before.decode('utf-8')),nodes(raw.decode('utf-8'))
 all_old[relative],all_new[relative]=old,new
 removed=set(old)-set(new); assert not removed,(relative,removed)
 changed=[k for k in old if dumped(old[k])!=dumped(new[k])]
 added=[k for k in new if k not in old]
 proof['files'][relative]={
  'sha256':sha(raw),'old_sha256':sha(before),
  'changed_existing_nodes':changed,'added_nodes':added,
  'unchanged_old_nodes':len(old)-len(changed),
 }

exact={
 FILES[0]:['ProtectionDesk._prepare_native_recon_algo','ProtectionDesk._check_native_recon_algo','ProtectionDesk._abort_native_recon_algo','ProtectionDesk._install_native_recon_algo','ProtectionDesk._retire_native_recon_algo','ProtectionDesk._prepare_native_recon_algo_group','ProtectionDesk._check_native_recon_algo_group','ProtectionDesk._abort_native_recon_algo_group','ProtectionDesk._install_native_recon_algo_group','ProtectionDesk._retire_native_recon_algo_group','ProtectionDesk._act'],
 FILES[1]:['_native_algo_checkpoint_bytes','_native_algo_group_checkpoint_bytes','_native_algo_pending_data','_native_algo_group_pending_data','NativeReconRepository._algo_checkpoint_pending','NativeReconRepository._algo_group_checkpoint_pending','NativeReconRepository._publication_marker_pending'],
 FILES[2]:['NativeLocalStateSource._verify_full_owner','NativeLocalStateSource._validate_full_pass','NativeLocalStateSource._commit_full_owned','NativeLocalStateSource._collect_native_full_physical','NativeLocalStateSource._load_native_cover_census'],
}
proof['original_single_group_full5_custody_nodes_exact']={}
for relative,names in exact.items():
 for name in names:
  assert dumped(all_old[relative][name])==dumped(all_new[relative][name]),(relative,name)
 proof['original_single_group_full5_custody_nodes_exact'][relative]=names
test_old=all_old[FILES[3]]; test_new=all_new[FILES[3]]
test_changes=[k for k in test_old if k.startswith('test_') and dumped(test_old[k])!=dumped(test_new[k])]
assert test_changes==['test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion']
proof['old_tests_only_existing_sql_case_extended']=test_changes
selectors=[]
for name,node in test_new.items():
 if '.' in name or not name.startswith('test_'): continue
 count=1
 for d in node.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   names=ast.literal_eval(d.args[0]); assert 'request' not in [s.strip() for s in names.split(',')]
   count*=len(ast.literal_eval(d.args[1]))
 selectors.append({'selector':FILES[3]+'::'+name,'cases':count,'native':'UNRUN'})
assert sum(x['cases'] for x in selectors)==86
proof['selectors']=selectors
for relative,names in {
 FILES[0]:['_NativeReconAlgoPreparation','_NativeReconAlgoGroupPreparation'],
 FILES[1]:['NativeAlgoCheckpoint','NativeAlgoGroupCheckpoint'],
}.items():
 for name in names:
  before=all_old[relative][name]; after=all_new[relative][name]
  assert isinstance(before,ast.ClassDef) and isinstance(after,ast.ClassDef)
  assert [dumped(n) for n in before.body if isinstance(n,ast.AnnAssign)]==[dumped(n) for n in after.body if isinstance(n,ast.AnnAssign)]

env=os.environ.copy(); env['PYTHONPATH']=str(R/'src')
commands=[
 [str(C/'.venv/Scripts/ruff.exe'),'check',*FILES],
 [str(C/'.venv/Scripts/ruff.exe'),'format','--check',*FILES],
 [str(C/'.venv/Scripts/mypy.exe'),'--strict',*FILES],
 ['C:/Python314/python.exe','-I','-B','-X','utf8',str(C/'_wf/codex-01a187fc/check_async_fixture_loops.py'),str(R),FILES[3]],
 [str(C/'.venv/Scripts/lint-imports.exe'),'--no-cache'],
]
for i,command in enumerate(commands):
 result=subprocess.run(command,cwd=R,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 log=OUT/f'CHILD_CHAIN_STATIC_{i}.log'; log.write_bytes(result.stdout)
 proof['checks'].append({'command':command,'exit_code':result.returncode,'log':str(log),'sha256':sha(result.stdout)})
 if result.returncode:
  (OUT/'CHILD_CHAIN_SOURCE_PROOF.failed.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
  print(result.stdout.decode('utf-8')); raise SystemExit(result.returncode)
 # Stop if a formatter/check unexpectedly changed source.
 assert all(sha((R/p).read_bytes())==proof['files'][p]['sha256'] for p in FILES)

proof_path=OUT/'CHILD_CHAIN_SOURCE_PROOF.json'
proof_path.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'proof':str(proof_path),'sha256':sha(proof_path.read_bytes()),'receiver_cases':86,'native':'ALL_UNRUN','static_checks':'5GREEN'},indent=2))

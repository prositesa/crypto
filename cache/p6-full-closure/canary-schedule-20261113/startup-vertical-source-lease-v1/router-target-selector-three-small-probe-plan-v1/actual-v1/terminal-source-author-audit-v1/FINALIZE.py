from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,itertools
D=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-three-small-probe-plan-v1/actual-v1');O=D/'terminal-source-author-audit-v1'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def pin(p):return {'path':str(p),'sha256':sha(p.read_bytes())}
prior=read(O/'RESULT.json');out=dict(prior)
spans={}
for target in ('test','test2','test3'):
 observations={}
 for path in sorted((D/'samples').glob('*/'+target+'.json')):
  row=read(path)
  for process in row['owned_pytest_processes']:
   key=(process['pid'],process['process_start'],process['process_group'],process['leader_start'])
   observations.setdefault(key,[]).append(row['observed_utc_ns'])
 spans[target]=[{'identity':key,'first_ns':min(times),'last_ns':max(times),'sample_count':len(times)} for key,times in observations.items() if len(times)>1]
cross=[]
for combo in itertools.product(*(spans[n] for n in ('test','test2','test3'))):
 start=max(x['first_ns'] for x in combo);end=min(x['last_ns'] for x in combo)
 if end>start:cross.append({'start_ns':start,'end_ns':end,'seconds':(end-start)/1e9,'processes':combo})
out['at']=datetime.now(timezone.utc).isoformat()
out['overlap']={
 'actual_same_owned_run_process_lifetime_overlap':'OBSERVED' if cross else 'UNPROVEN',
 'overlap_intervals':cross,
 'source':'Repeated exactPID+process_start+PG+leader_start identities in originalread-onlysamples; eachcwd exactownedrun/A/work andmatchingowner. Intersections prove process-lifetime overlap, not simultaneousCPU/testbody activity.',
 'native_pytest_step_overlap_estimate_seconds':prior['overlap']['conservative_overlap_seconds'],
 'estimate_is_not_bound':'Original Stopwatch begins before preparation; cumulative untimed overhead is not bounded. Rounded install+pytest seconds support a plausible overlap estimate only; earlier preliminaryRESULT conservative label is withdrawn.',
 'actual_pytest_or_SQLite_body_overlap':'UNPROVEN. No newinstrumentation/replay; samples labelownedrunprocess, neverpytestidentity.',
 'capacity_conclusion':'All3 nativejobs passed andownedrunprocesses overlapped; boundedsmallnativeorchestration success. Strictsimultaneoustestbody/3heavyjobcapacity remainsUNQUALIFIED.'}
out['supersedes_preliminary_interpretation']=pin(O/'RESULT.json')
out['original_driver_result']=pin(D/'RESULT.json')
out['original_release']=pin(D/'RELEASE.json')
assert out['original_release']['sha256']=='50d54a1ba6f1d737c5710a4a9f21bd862edb4e943bb18d79b411cd1489b7502d'
out['tool_final_pins']={}
P=D.parent
for p,expected in [(P/'run_with_receipt.py','845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'),(P/'repair-v4/batch_driver.py','88ecd122aad41ab0a98bf201557227acc5f25905a9f70f87f0fa41d959115359'),(P/'repair-v4/REMOTE_METRICS.py','19e3e85d975e13c3619d584ac2a04146160ba4548d5af71f86066f490fc47d37')]:
 q=pin(p);assert q['sha256']==expected;out['tool_final_pins'][p.name]=q
final=O/'FINAL_RESULT.json';final.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
cp=O/'CHECKPOINT.json';cp.write_text(json.dumps({'status':'TERMINAL_SOURCE_AUDIT_NATIVE9PASS_CLEAN_WITH_OVERLAP_LIMIT','result':pin(final),'original_driver':pin(D/'RESULT.json'),'no_replay_or_runtime_actions':True,'queue':'RootmayreturnslotsP5, strictthreepytestbodyoverlapnotclaimed'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'final':pin(final),'checkpoint':pin(cp),'process_overlap':cross},indent=2))

from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,re
D=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-three-small-probe-plan-v1/actual-v1');O=D/'terminal-source-author-audit-v1'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(p):return {'path':str(p),'sha256':sha(p.read_bytes())}
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def scalar(data,key):return int(data['cgroup_ancestors']['/sys/fs/cgroup'][key]['value'])
def events(data):return {a:int(b) for a,b in (line.split() for line in data['cgroup_ancestors']['/sys/fs/cgroup']['memory.events']['value'].splitlines())}
root=read(D/'RESULT.json');assert root['errors']==[] and root['primary_error'] is None
assert root['source_raw_before_after']=={'test':True,'test2':True,'test3':True,'master':True}
rows=[];required=read(D.parent/'RESULT.json')['selectors'];select=[x['selector'] for x in required]
for name in ('test','test2','test3'):
 result=read(D/'batch'/name/'RESULT.json');summary=result['summary'];receipt=result['receipt']
 assert result['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
 assert receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
 assert receipt['before']['head']==receipt['after']['head']=='8581406cd165e62e4089b0da31320182c0485a20'
 assert receipt['before']['tracked_files']==receipt['after']['tracked_files']==2487
 assert summary['job']['args']==select
 report=summary['steps']['pytest-A']['report'];assert report['outcomes']=={'passed':3} and report['deselected']==0 and report['exit_status']==0
 assert summary['router']['removed'] is True and summary['router']['stale_lock']=='' and summary['router']['swept']==[]
 assert summary['target']['name']==name and summary['machine']=='aarch64' and summary['python']=='3.14.8'
 before=read(D/'baseline'/(name+'.json'));after=read(D/'after'/(name+'.json'))
 assert after['runs']['names']==['.runner.lock'] and after['lock_record']['value']==''
 assert after['private'].get('error_type')=='FileNotFoundError' or after['private'].get('names')==[]
 assert after['owned_pytest_processes']==[] and after['protected_present']==[]
 assert before['venv_marker']['matches_expected'] and after['venv_marker']['matches_expected']
 ev0,ev1=events(before),events(after);delta={k:ev1[k]-ev0[k] for k in ev1};assert delta['oom']==delta['oom_kill']==0
 samples=[read(p) for p in sorted((D/'samples').glob('*/'+name+'.json'))]
 memory=[scalar(x,'memory.current') for x in [before,*samples,after]]
 limit=scalar(after,'memory.max');assert limit==(6 if name=='test' else 4)*1024**3
 assert max(memory)<limit
 start=datetime.fromisoformat(summary['started_utc']).timestamp()
 install=summary['steps']['install-A']['seconds'];duration=summary['steps']['pytest-A']['seconds']
 # Existing timer rounds each duration to nearest0.1s. This brackets the
 # pytest step after installation without turning dispatch into execution.
 rows.append({'target':name,'original_result':pin(D/'batch'/name/'RESULT.json'),'summary':summary,'pass':3,'other':0,'host_wall_seconds':result['wall_seconds'],'native_pytest_step_seconds':duration,'native_pytest_reported_seconds':re.findall(r'3 passed in ([0-9.]+)s',(D/'batch'/name/'original-artifacts/run-0001/router-pytest-A.log').read_text(encoding='utf-8')),'max_rss_kib':summary['max_rss_kib'],'container_cap_bytes':limit,'container_sampled_memory_max_bytes':max(memory),'memory_peak':'UNKNOWN: kernel file absent; sampled max is lower bound','memory_events_delta':delta,'start_utc':summary['started_utc'],'pytest_step_start_upper':start+install+0.05,'pytest_step_end_lower':start+install+duration-0.1,'before':pin(D/'baseline'/(name+'.json')),'after':pin(D/'after'/(name+'.json')),'physical_cleanup':'Original removed=true, after runs only blank lock, private absent, no ownedrunprocess, same warmvenv retained','readonly_owned_process_samples':sum(bool(s['owned_pytest_processes']) for s in samples)})
lower=min(r['pytest_step_end_lower'] for r in rows)-max(r['pytest_step_start_upper'] for r in rows)
assert lower>0
hashes=[]
for name in ('test','test2','test3'):
 before=read(D/(name+'-before.hashes.json'));after=read(D/(name+'-after.hashes.json'));assert before==after and len(before)==2487;hashes.append(before)
assert hashes[0]==hashes[1]==hashes[2]==read(D/'master-after.hashes.json')
for name in ('test','test2','test3'):
 label='DIAG-P56-SMALL-858-'+name.upper()+'-A';p=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts')/(label+'.json');assert sha(p.read_bytes())==next(r for r in root['results'] if r['target']==name)['canonical_receipt_sha256']
out={'at':datetime.now(timezone.utc).isoformat(),'status':'ALL3_NATIVE_SMALL_DIAGNOSTICS_PASS_SOURCE_AND_CLEANUP_VERIFIED','source_HEAD':'8581406cd165e62e4089b0da31320182c0485a20','original_driver_result':pin(D/'RESULT.json'),'original_release':pin(D/'RELEASE.json'),'targets':rows,'test_total':9,'other_total':0,'source2487_RAW_hashes_before_after_all3_equal':True,'overlap':{'result':'POSITIVE_NATIVE_PYTEST_STEP_INTERVAL_OVERLAP','conservative_overlap_seconds':lower,'derivation':'Each inner started_utc anchors its stopwatch; install-A precedes pytest-A without another blocking step. Bound uses +0.05s at start and -0.10s at end for nearest0.1s rounding of two original durations. Host scheduling overhead is not measured by this interval derivation, so native step overlap is strong timing evidence, not a new exact syscall-trace oracle.','owned_run_processes':'Read-only samples confirm simultaneous owned run processes in phases004/005/006, but they are deliberately not labeled pytest identity.','actual_test_body_overlap':'UNPROVEN: three tiny test bodies may have different execution instants; no further instrumentation/replay authorized.'},'meaning':'Allthreecontainers successfully executed exactsame realSQLite/fsync/SystemClock diagnostics fromsame858snapshot usingownlocks/data/cache. This supports small concurrent native runner capacity only; not unrestricted3heavyjobs, fullgate orphase acceptance.','memory_limits':'6/4/4GiB observed in actual parentcgroup; maxRSS perchild separate fromsampledcontainermemory. NoOOMdelta.','release_recommendation':'Original job locks/private/run directories andownedprocesses retired; Root can return native queue toP5. Do not replay tiny probes toinflate results.','scope':'Read-only existing source/artifact audit only; no SSH/processquery/static/test invocation or livefilechanges.'}
p=O/'RESULT.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(p),'sha256':sha(p.read_bytes()),'rows':[{k:r[k] for k in ('target','host_wall_seconds','native_pytest_step_seconds','max_rss_kib','container_sampled_memory_max_bytes')} for r in rows],'conservative_overlap':lower},indent=2))

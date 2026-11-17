"""Archive original native.3 result, refusal or cleanup debt without another SSH request."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
F=R/'.claude/worktrees/p5-birth8-positive3-native-a'
N=R/'.cache/p5-birth8-positive3-native/DIAG-P5-BIRTH8-POSITIVE3-NATIVE-A'
LABEL='DIAG-P5-BIRTH8-POSITIVE3-NATIVE-A'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
assert sys.argv[1:]==['--root-archive-terminal']
start_raw=(N/'START.json').read_bytes();start=json.loads(start_raw)
outer_raw=(N/'OUTER_RESULT.json').read_bytes();outer=json.loads(outer_raw)
before=json.loads((N/'BEFORE.json').read_bytes());after=json.loads((N/'AFTER.json').read_bytes())
assert before==after and outer['all2596metadata2595public_RAW_before_after_exact'] is True
assert before['metadata_count']==2596 and before['public_RAW_count']==2595
assert before['files']['deploy/router/bootstrap.toml']['physical']=='UNREAD_UNQUALIFIED_NO_HASH_CREDIT'
assert start['label']==outer['label']==LABEL and start['expected_cases']==3
assert start['head']==outer['head']==before['head']
assert start['tree']==outer['tree']==before['tree']
receipt_raw=(F/'.cache/linux-gate'/LABEL/'receipt.json').read_bytes()
assert receipt_raw==(R/'.cache/integration/receipts'/(LABEL+'.json')).read_bytes()
receipt=json.loads(receipt_raw)
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
assert receipt['before']['head']==receipt['after']['head']==start['head']
assert receipt['before']['tree']==receipt['after']['tree']==start['tree']
assert receipt['before']['tracked_files']==receipt['after']['tracked_files']==2596
assert receipt['before']['status_porcelain']==receipt['after']['status_porcelain']==[]
assert receipt['before']['tracked_index_sha256']==receipt['after']['tracked_index_sha256']
assert receipt['exit']==outer['process_exit']
run=F/'.cache/linux-gate'/LABEL/'run-0001'
pins={}
def save(name,raw):
    path=N/('ARCHIVED_'+name)
    if path.exists():
        assert path.read_bytes()==raw
    else:
        with path.open('xb') as file:file.write(raw)
    pins[name]={'sha256':sha(raw),'bytes':len(raw)}
save('receipt.json',receipt_raw)
for name in ('OUTER.stdout.log','OUTER.stderr.log'):
    save(name,(N/name).read_bytes())
for name in ('summary.json','router-result.json','router-pytest-A.log','observed-results.json','failures.json'):
    path=run/name
    if path.exists():save(name,path.read_bytes())
summary=json.loads((N/'ARCHIVED_summary.json').read_bytes()) if 'summary.json' in pins else None
if summary is not None:
    assert summary['label']==LABEL and summary.get('head') in (start['head'],'unknown')
    assert summary.get('machine')=='aarch64'
    router=summary.get('router',{})
    if 'host' in router:assert router['host'].rsplit('@',1)[-1]=='172.31.0.3'
else:
    router={}
step={} if summary is None else summary.get('steps',{}).get('pytest-A',{})
report=step.get('report') or {}
outcomes=report.get('outcomes',{})
nonpassing_ids=sorted({row['id'] for row in report.get('failures',[])})
if not outcomes.get('passed',0) and not outcomes.get('skipped',0):
    unreported=max(0,3-len(nonpassing_ids))
elif outcomes=={'passed':3}:
    unreported=0
else:
    unreported=None
cleanup_proven=router.get('removed') is True
result={'at':datetime.now(timezone.utc).isoformat(),'label':LABEL,'head':start['head'],'tree':start['tree'],'source2596meta2595RAWexact':True,'wrapper_exit':receipt['exit'],'pytest_step_exit':step.get('exit'),'pytest_report_exit_status':report.get('exit_status'),'outcomes':outcomes,'expected_cases':3,'unreported_selected_case_count':unreported,'unique_failed_or_errored_ids':nonpassing_ids,'native_reported_head':None if summary is None else summary.get('head'),'source_identity_basis':'original outer receipt and full before/after public source; native inner reported head retained separately','pins':pins,'original_summary_present':summary is not None,'native_complete':None if summary is None else summary.get('complete'),'original_router_host':router.get('host'),'original_router_run':router.get('run'),'original_cleanup_removed':router.get('removed'),'cleanup_proven':cleanup_proven,'cleanup_status':'ORIGINAL_RUNNER_CONFIRMED_REMOVED' if cleanup_proven else 'NOT_PROVEN_NO_ADDITIONAL_SSH_OR_CLEANUP_ATTEMPT','original_failures':report.get('failures',[]),'summary_findings':None if summary is None else summary.get('findings'),'scope':'DIAGNOSTIC_NOT_QUALIFYING','phase5':'OPEN','limits':'Original native runner only. Early target/transport refusal may have no summary or test report; retain full outer logs and unknown counts. No RouterOS, retry, emulation, manual SSH or product .2 actions.'}
p=N/'ROOT_ACTUAL_RESULT.json'
with p.open('x',encoding='utf-8') as file:json.dump(result,file,ensure_ascii=False,indent=2);file.write('\n')
print(json.dumps({'path':str(p),'sha256':sha(p.read_bytes()),'wrapper_exit':receipt['exit'],'outcomes':outcomes,'cleanup_proven':cleanup_proven}))

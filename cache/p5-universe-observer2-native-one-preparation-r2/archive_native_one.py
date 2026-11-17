"""Archive original native.3 result, refusal or cleanup debt without another SSH request."""
from pathlib import Path
import ast
from datetime import datetime, timezone
import hashlib
import json
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
F=R/'.claude/worktrees/p5-native-universe-producer-one-a'
N=R/'.cache/p5-native-universe-producer-one/DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A'
LABEL='DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
assert sys.argv[1:]==['--root-archive-terminal']
start_raw=(N/'START.json').read_bytes();start=json.loads(start_raw)
outer_raw=(N/'OUTER_RESULT.json').read_bytes();outer=json.loads(outer_raw)
before=json.loads((N/'BEFORE.json').read_bytes());after=json.loads((N/'AFTER.json').read_bytes())
assert before==after and outer['all2596metadata2595public_RAW_before_after_exact'] is True
assert before['metadata_count']==2596 and before['public_RAW_count']==2595
assert before['files']['deploy/router/bootstrap.toml']['physical']=='UNREAD_UNQUALIFIED_NO_HASH_CREDIT'
assert start['label']==outer['label']==LABEL and start['expected_cases']==1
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
    unreported=max(0,1-len(nonpassing_ids))
elif outcomes=={'passed':1}:
    unreported=0
else:
    unreported=None
cleanup_proven=router.get('removed') is True
def parse_producer_line(line):
    prefix = "NATIVE_UNIVERSE_PRODUCERS "
    assert line.startswith(prefix) and len(line) <= 32768
    value = ast.literal_eval(line[len(prefix):])
    assert type(value) is tuple and len(value) == 10
    waits, snapshot, callback_errors, seen, overflow, invalid, restore_errors, restored, unattributed, rows = value
    assert all(type(x) is int and x >= 0 for x in (waits, callback_errors, restore_errors, unattributed))
    assert snapshot in ("NOT_CAPTURED", "MULTIPLE_WAITS", "INVALID_OWNER_OR_LOOKUP", "INVALID_CHILDREN", "INVALID_TASK_KIND", "CAPTURE_FAILED", "CAPTURED_ORIGINAL_CHILDREN")
    assert type(snapshot) is str and type(restored) is bool
    assert all(type(values) is tuple and len(values) == 4 and all(type(x) is int and x >= 0 for x in values) for values in (seen, overflow, invalid))
    assert type(rows) is tuple and len(rows) <= 32
    roles = ("READ_ONCE", "REST_FAILURE", "UPDATE", "JOB_HANDLED")
    exceptions = ("MarketRestError", "ValueError", "TypeError", "RuntimeError", "AssertionError", "CancelledError", "OTHER_EXCEPTION")
    faults = ("THROTTLED", "BANNED", "BUDGET_REFUSED", "TIMEOUT", "UNREACHABLE", "REJECTED", "SERVER_ERROR", "UNREADABLE", "UNKNOWN_FAULT")
    counts = [0, 0, 0, 0]
    for row in rows:
        assert type(row) is tuple and len(row) == 4
        role, event, owner, data = row
        assert type(role) is str and role in roles and type(event) is str and type(owner) is str and owner in ("PAPER", "UNATTRIBUTED")
        assert type(data) is tuple
        index = roles.index(role)
        counts[index] += 1
        if event != "RETURN":
            assert (role in ("READ_ONCE", "UPDATE") and event == "UNWIND") or (role == "JOB_HANDLED" and event == "HANDLED")
            assert len(data) == 1 and type(data[0]) is str and data[0] in exceptions
        elif role == "READ_ONCE":
            assert len(data) == 1 and (type(data[0]) is bool or data[0] == "INVALID_RETURN")
        elif role == "REST_FAILURE":
            assert (len(data) == 1 and data[0] in ("INVALID_ERROR", "INVALID_ERROR_DATA", "INVALID_ERROR_FIELDS", "OTHER_OPERATION")) or (len(data) == 6 and data[0] in ("USD_M", "COIN_M") and data[1] in faults and all(x is None or type(x) is int for x in data[2:]))
        else:
            assert role == "UPDATE" and ((len(data) == 1 and data[0] == "INVALID_UPDATE") or (len(data) == 2 and data[0] in ("USD_M", "COIN_M", "UNKNOWN_VENUE") and type(data[1]) is bool))
    assert all(counts[i] <= 8 and seen[i] - overflow[i] == counts[i] and invalid[i] <= seen[i] for i in range(4))
    assert unattributed == sum(row[2] == "UNATTRIBUTED" for row in rows)
    return {"wait_seen": waits, "snapshot": snapshot, "callback_errors": callback_errors, "seen": seen, "overflow": overflow, "invalid": invalid, "restoration_errors": restore_errors, "tool_restored": restored, "unattributed": unattributed, "rows": rows}

producer_packets = []
producer_errors = []
producer_marker_count = 0
native_log = (N/'ARCHIVED_router-pytest-A.log').read_text(encoding='utf-8') if 'router-pytest-A.log' in pins else ''
for line_number, line in enumerate(native_log.splitlines(), 1):
    if not line.startswith('NATIVE_UNIVERSE_PRODUCERS '):
        continue
    producer_marker_count += 1
    if len(producer_packets) >= 4:
        continue
    try:
        producer_packets.append({'log_line': line_number, **parse_producer_line(line)})
    except (SyntaxError, ValueError, TypeError, AssertionError) as error:
        if len(producer_errors) < 4:
            producer_errors.append({'log_line': line_number, 'type': type(error).__name__})

result={'at':datetime.now(timezone.utc).isoformat(),'label':LABEL,'head':start['head'],'tree':start['tree'],'source2596meta2595RAWexact':True,'wrapper_exit':receipt['exit'],'pytest_step_exit':step.get('exit'),'pytest_report_exit_status':report.get('exit_status'),'outcomes':outcomes,'expected_cases':1,'producer_packets':producer_packets,'producer_parse_errors':producer_errors,'producer_marker_count':producer_marker_count,'producer_extra_markers':max(0,producer_marker_count-4),'unreported_selected_case_count':unreported,'unique_failed_or_errored_ids':nonpassing_ids,'native_reported_head':None if summary is None else summary.get('head'),'source_identity_basis':'original outer receipt and full before/after public source; native inner reported head retained separately','pins':pins,'original_summary_present':summary is not None,'native_complete':None if summary is None else summary.get('complete'),'original_router_host':router.get('host'),'original_router_run':router.get('run'),'original_cleanup_removed':router.get('removed'),'cleanup_proven':cleanup_proven,'cleanup_status':'ORIGINAL_RUNNER_CONFIRMED_REMOVED' if cleanup_proven else 'NOT_PROVEN_NO_ADDITIONAL_SSH_OR_CLEANUP_ATTEMPT','original_failures':report.get('failures',[]),'summary_findings':None if summary is None else summary.get('findings'),'scope':'DIAGNOSTIC_NOT_QUALIFYING','phase5':'OPEN','limits':'Original native runner only. Early target/transport refusal may have no summary or test report; retain full outer logs and unknown counts. No RouterOS, retry, emulation, manual SSH or product .2 actions.'}
p=N/'ROOT_ACTUAL_RESULT.json'
with p.open('x',encoding='utf-8') as file:json.dump(result,file,ensure_ascii=False,indent=2);file.write('\n')
print(json.dumps({'path':str(p),'sha256':sha(p.read_bytes()),'wrapper_exit':receipt['exit'],'outcomes':outcomes,'cleanup_proven':cleanup_proven}))

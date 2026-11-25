"""Extract measured terminal observations without importing the product."""
from pathlib import Path
import json
import re
import sys

CANON = Path('C:/Users/NSDAA/CRYPTO')
label = sys.argv[1]
receipt = json.loads((CANON / '.cache/integration/receipts' / (label + '.json')).read_text(encoding='utf-8'))
assert receipt['state'] == 'TERMINAL' and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
area = CANON / '.cache/integration/p5-continuity-20261124/writer-cost-baseline' / label
assert json.loads((area / 'cleanup.json').read_text())['removed']
lines = (CANON / '.cache/integration/receipts' / (label + '.stdout.txt')).read_text(encoding='utf-8').splitlines()
prefix = 'FILL-PROTECTION-FIRST-CAUSE '
payloads = []
for line in lines:
    if prefix in line:
        progress, marker, body = line.partition(prefix)
        assert marker == prefix and re.fullmatch(r'[.FsxXE ]*', progress)
        payloads.append(json.loads(body))
assert len(payloads) == 1
payload = payloads[0]
(area / 'complete-first-cause.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
jobs, errors = [], []
for event in payload['events']:
    if event.get('exception'):
        error = event['exception']
        errors.append({'kind':event['kind'], 'type':error['type'], 'message':error['message'], 'trace':error.get('trace')})
    for job in event.get('retained_budget_jobs', []):
        spans = job['performance']['spans']
        costs = {}
        for name, span in spans.items():
            cpu = span['thread_cpu_ns_inclusive']
            costs[name] = {'wall_ms':span['wall_ns_inclusive'] / 1e6, 'cpu_ms':None if cpu is None else cpu / 1e6, 'completed':span['completed']}
        jobs.append({'kind':event['kind'], 'phase':job['system_phase'], 'work_kind':job['work_kind'], 'calls':job['calls'], 'spans':costs})
value = {'label':label, 'head':receipt['before']['head'], 'receipt_exit':receipt['exit'], 'qualification':False, 'hierarchical_inclusive_nonadditive':True, 'observer_overhead':'NOT_ISOLATED', 'jobs':jobs, 'errors':errors, 'event_kinds':[e['kind'] for e in payload['events']], 'overflow':payload['overflow']}
if 'plan_return_probe' in payload:
    value['plan_return_probe'] = payload['plan_return_probe']
if 'protection_prelude' in payload:
    value['protection_prelude'] = payload['protection_prelude']
    prelude = payload['protection_prelude']
    value['observed_counts'] = {'physical_calls': len(prelude['physical_calls']), 'physical_drops': prelude['physical_drops'], 'retained_jobs': len(prelude['retained_jobs']), 'budget_job_overflow': prelude['budget_job_overflow']}
if 'step_reconstruction' in payload:
    value['step_reconstruction'] = payload['step_reconstruction']
if 'finite_cpu_profiles' in payload:
    value['finite_cpu_profiles'] = payload['finite_cpu_profiles']
if 'primary_query_whole_result' in payload:
    value['primary_query_whole_result'] = payload['primary_query_whole_result']
if 'economic_guard_first_refusal' in payload:
    value['economic_guard_first_refusal'] = payload['economic_guard_first_refusal']
(area / 'after-measured.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
if 'plan_return_probe' in payload:
    print(json.dumps({'label':label, 'jobs':[{'kind':j['kind'], 'phase':j['phase'], 'remaining_s':j['calls']['start']['remaining_s'], 'spans':{name:span for name,span in j['spans'].items() if name in ('writer_operation', 'repository_consume', 'journal_capture_source') or name.startswith('journal_verify')}} for j in jobs], 'plan_return_probe':payload['plan_return_probe'], 'errors':[{k:e[k] for k in ('kind','type','message')} for e in errors]}))
else:
    print(json.dumps(value))

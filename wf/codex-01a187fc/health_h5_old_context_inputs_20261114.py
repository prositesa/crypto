from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-public-core-healthz'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-healthz-author-v1/h5-actual-arch2-repair-v1'
O=E/'checkpoint-001-final-h5-source10';p='tests/unit/dash/test_http_healthz.py'
source=(W/p).read_bytes();tree=ast.parse(source.decode('utf-8'))
names={'test_drift_at_actual_response_start_stops_without_second_start_or_foreign_body','test_health_send_primary_survives_current_security_failure_after_cleanup'}
rows=[]
for n in tree.body:
    if not isinstance(n,ast.FunctionDef) or n.name not in names:continue
    cases=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            assert isinstance(d.args[1],(ast.List,ast.Tuple));cases*=len(d.args[1].elts)
    rows.append({'selector':p+'::'+n.name,'cases':cases})
assert len(rows)==2 and sum(r['cases'] for r in rows)==3
selectors=O/'AFFECTED_OLD_CONTEXT3_SELECTORS.json';assert not selectors.exists()
selectors.write_text(json.dumps([r['selector'] for r in rows],indent=2)+'\n',encoding='utf-8')
data={'status':'PREPARED_NOT_RELEASED_NOT_EXECUTED','rows':rows,'literal_cases':3,'source_sha256':hashlib.sha256(source).hexdigest(),'source_function_bodies_unchanged':True,
 'concrete_cause':'Oldresponse-start drift reaches the changed healthz post-yield current/source-held refusal role (including legacy _health_current drift); oldprimary case reaches the changed protected-send BaseException->ExpectedSource->heldnote path. These specifically validate old accepted exception/note behavior under new localdelegate/fallback inputs.',
 'history':'These3 were priorPASS within originalsource9d remaining197; do not replay original195 or first2 as blanket. Root alone may release this causal addition after currentPG/sourceIR.',
 'selectors_sha256':hashlib.sha256(selectors.read_bytes()).hexdigest()}
(O/'AFFECTED_OLD_CONTEXT_INPUTS.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps(data,indent=2))

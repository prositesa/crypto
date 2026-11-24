from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
SOURCE = '984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'
AREA = CANON / '.cache/integration/p5-continuity-20261124'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('live_prelude_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('live_prelude_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(ROOT,'rev-parse','HEAD')
assert head=='314d2c58079a85c9f1271f32facfc2d9f5dbc136' and not g.git(ROOT,'status','--porcelain')
assert not g.git(ROOT,'diff','--name-only',SOURCE,head,'--','.',':(exclude)docs/**')
review=ROOT/'.cache/p5-closure-20261123/review/p5-financial-8314.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='84f629694e05c697fbf5edb1f458e63614c65334234fac5852f2431ef01a0296'
assert json.loads(review.read_text())['head']==SOURCE
receipts={}
for suffix in ('B','NB'):
    label='DIAG-P5-PRELUDE-984f1fa5-'+suffix
    receipt=json.loads((CANON/'.cache/integration/receipts'/(label+'.json')).read_text())
    assert receipt['before']['head']==SOURCE and receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
    receipts[suffix]={'label':label,'observed_state':receipt['state'],'exit':receipt['exit']}
note=('Current Root non-doc code equals released984f observer exactly after ordinary merge314d; '
    'only documentation conflicts were resolved first and both complete ledger appends retained. '
    'Actual full delta staticGREEN0/B1/Aempty/e0dba240 plus SAME integrated sourceC084f62969 '
    'verified; prior ca81 fullstatic74B66A/e508 and real reuse/race3PASS/errorGREEN1 retained. '
    'Both changed original-consumer diagnostics DIAG-P5-PRELUDE-984f1fa5-B/NB are now RUNNING '
    'on own clean detached source984f snapshots, x86 and ONLY P5test3 with readonly actual '
    'router load sampled before launch. Root sole runtime/source owner; no author/reviewer '
    'jobs remain. Predeclared x86 host180s observation stop applies ONLY own diagnostic '
    'and yields INFRA/no pass if needed. Original5s6s/all permanent assertions/Task/FULL/'
    'money/freshness remain; observer costs inclusive/nonadditive/overheadNOT_ISOLATED, '
    'decode cap32 TOTAL/directWriter cap4/originalRuntime cap4. Prior A66 is terminalINFRA/'
    '76c49c6f/ownedcleanup, no summary or individual acceptance. The verified workflow guard '
    'requires terminal directed consumer before same-product broad retry, never drops scope. '
    'All18/whole Linux/native/container/hardening/mutations/final review/merge/release/deploy OPEN.')
path=ROOT/'docs/HANDOFF.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
for prefix,value in (
    ('- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-','- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** Separate-action fixture deadline fixed; nativeca81 passes plan/PRIMARY ACK/TRADE then checkpoint read expires (cfb89c68/20load), x86 priorINFRA4ed8ff67. '+note+'\n'),
    ('- **Current P5 source:**','- **Current P5 source:** Product0959/final e9 fixture/separate-submit functional budget unchanged. '+note+'\n'),
    ('| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216 WIP. '+note+' |\n'),
    ('| P5-FILL-PROTECTION-20261124 |','| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | '+note+' |\n'),
):
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[index]=value
assert path.read_bytes()==raw
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
path=ROOT/'docs/evidence/phase-5/report.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
index,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index]='Current checkpoint (2026-11-24): Phase5 OPEN/all18 unaccepted. Product0959 real reuse/foreigncommit/rollback3PASS and final e9 error custody/cleanupGREEN1 retained. '+note+'\n'
assert path.read_bytes()==raw
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
c.pipeline(ROOT,'docs: record current closed source review and live protection-prelude measurements',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(ROOT,'rev-parse','HEAD')
path=AREA/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=new,p5_live_runtime_jobs=2,p5_prelude_current_runs={'head':SOURCE,'source_review_sha256':'84f629694e05c697fbf5edb1f458e63614c65334234fac5852f2431ef01a0296','static_archive':'e0dba240060c3c8b4d4e2c59fbc210b64900925689893c6edaf5d97d607654d6','receipts':receipts,'sessions':{'B':24773,'NB':98391,'host_monitor':5498,'router_load':60323},'phase_acceptance':False},next='Join actual984f directed consumers/owned monitors, archive terminal evidence and repair measured cause; no broad retry until terminal consumer. All18/full acceptance unchanged.',updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_carrier_pr']['head']=new
value['p5_prelude_observer'].update(status='INTEGRATED_SOURCE_REVIEW_CLOSED_DIAGNOSTICS_RUNNING',owner='Root',actual_source=SOURCE,author_runtime=False)
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
for name in ('record_prelude_running_20261125.py','publish_current_p5_state_20261125.py'):
    (CANON/'.cache/p5-closure-20261123'/name).write_bytes((ROOT/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'head':new,'source':SOURCE,'runtime':'TWO_DIRECTED_DIAGNOSTICS_RUNNING','source_review':'CLOSED0','phase_acceptance':False}))

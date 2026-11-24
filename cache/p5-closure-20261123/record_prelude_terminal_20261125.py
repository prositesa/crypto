"""Record measured causes and disjoint concrete repair proposals, not phase acceptance."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
AREA=CANON/'.cache/integration/p5-continuity-20261124'
SOURCE='984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('terminal_prelude_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('terminal_prelude_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(ROOT,'rev-parse','HEAD')
assert head=='6cb462357fd8ccfd64699b21a01981f53e34b404' and not g.git(ROOT,'status','--porcelain')
assert not g.git(ROOT,'diff','--name-only',SOURCE,head,'--','.',':(exclude)docs/**')
for suffix,digest in (('B','aaca84063ae286691e06ab20cce0bec4e8d7e652a5e3aa4b60bddba59452cf8f'),('NB','830ecb860a39a9e4c7e4dc3eef11553e97ce6a23eb1601f9a0011e9e8356d448')):
    path=AREA/'writer-cost-baseline'/('DIAG-P5-PRELUDE-984f1fa5-'+suffix)
    assert json.loads((path/'cleanup.json').read_text())['removed']
    assert json.loads((path/'archive.json').read_text())['sha256']==digest
nb=AREA/'writer-cost-baseline/DIAG-P5-PRELUDE-984f1fa5-NB'
p=json.loads((nb/'complete-first-cause.json').read_text())['protection_prelude']
assert p['async_spans']['commit_primary_observed']['wall_ns_inclusive']==4946789858
assert p['async_spans']['read_origin']['wall_ns_inclusive']==1768567396
assert p['decode_samples']['accepted_total']==0
load=json.loads((AREA/'native-load-observations/DIAG-P5-PRELUDE-984f1fa5-NB/terminal.json').read_text())
assert load['samples']==21 and load['observed_terminal_receipt']
note=('Exact984f directed diagnostics are TERMINAL/ownedcleanup complete. Native RED1/'
    '109.35s pytest/runner113.6/archive830ecb86, same checkpoint deadline fingerprint6d4e: '
    'actual TRADE commit4.946789858s then read_origin1.768567396s exceed unchanged5s '
    'before Guard. Origin physical read1.765835270s wall/1.398063487s WriterCPU; JOURNAL '
    'Writer ops3.139417010s/2.536003085s CPU, consume2=1.118031028s (one1.027342993s), '
    'capture_source2=.689636415s, verify=.836565573s nested/nonadditive/overheadNOT_ISOLATED. '
    'Three whitelisted context-decode functions captured0; this does NOT prove zero JSON/'
    'replay cost or absent aliases. Twenty-one actual readonly routerload samples retained, '
    'not causal host-load attribution. X86 INFRA receipt3/process137 after predeclared '
    'own180s observed window/archiveaaca8406, no Gate/final summary; existing30s watchdog '
    'has runtime retirement→Protection.close waiting pending and retained protection '
    'Task inside Guard/protect; deeper chain capped. Actual _observe awaits full retirement '
    'before propagating terminal worker error, while retirement joins that protection '
    'caller: concrete cycle direction for repair, not a waived join. Both freezes removed. '
    'SourceC084f62969/statice0dba240 held; broadA66 remains INFRA76c49c6f/unqualified. '
    'All18/whole gates/mutations/final review/merge/release/deploy OPEN.')
decisions=('ROOT COORDINATOR DECISIONS P5-PHYSICAL-JOIN-BEFORE-FULL-LIFETIME-20261125: '
    'Core writes CACHE-only concrete Runtime/protection physical-join versus full-lifetime '
    'repair and causal regression; keep one actual physical owner, original error custody '
    'and external full close/child/loan/Store join, no cancel-to-pass or fake retired flags. '
    'P5-JOURNAL-OWN-FULL-MEASURED-REUSE-20261125: SourceReuse writes CACHE-only concrete '
    'Store paper/paper_risk own-FULL JOURNAL reconstruction-reuse/incremental proposal with '
    'real foreigncommit/rollback/current/FULL controls. No cross-job/publish cache, '
    'guard removal or source write before concrete ACK; original5s6s stay. Paths disjoint, '
    'no duplicate author runtime or mapping agents. Root owns all tracked source until ACK.')
path=ROOT/'docs/HANDOFF.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
for prefix,value in (
    ('- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-','- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** Separate-submit functional budget fixed; plan/PRIMARY ACK/TRADE now reached. '+note+' '+decisions+'\n'),
    ('- **Current P5 source:**','- **Current P5 source:** Root non-doc code equals984f after ordinary merge314d, permanent tests/real5s6s/FULL/Task/money intact. '+note+' '+decisions+'\n'),
    ('| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216/code984f. '+note+' Next two disjoint concrete CACHE repair proposals, Root source ACK/gates required. |\n'),
    ('| P5-FILL-PROTECTION-20261124 |','| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Native TRADE commit4.947s+origin1.769s before5s checkpoint expiry, x86 retirement cycle evidence/no final summary; exact984f diagnostics archivedclean830ecb86/aaca8406. '+decisions+' Full protection/all18 OPEN. |\n'),
):
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[index]=value
anchor,=[i for i,row in enumerate(rows) if row.startswith('| P5-FILL-PROTECTION-20261124 |')]
newrows=[
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Core p5_waveb_core under Root01a20925 / win-naji | CACHE-only substantial physical publisher/full lifecycle join patch and causal regression from actual x86 retained Task+source dependency cycle. No source/runtime until finite ACK; paper_runtime/protection intended paths, Store reserved separately. |\n',
    '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | SourceReuse under Root01a20925 / win-naji | CACHE-only substantial own-FULL JOURNAL/source reconstruction reduction + real foreigncommit/rollback controls from measured native4.947s+1.769s prelude. No source/runtime until finite ACK; Store paper/paper_risk intended paths, Runtime/protection reserved Core. |\n',
]
assert all(not any(row.startswith(value.split(' | ')[0]+' |') for row in rows) for value in newrows)
rows[anchor+1:anchor+1]=newrows
assert path.read_bytes()==raw
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
path=ROOT/'docs/evidence/phase-5/report.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
index,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index]='Current checkpoint (2026-11-24): Phase5 OPEN/all18 unaccepted. Product0959/e9/separate-submit functional budget held, original real reuse/race3PASS and changed errorGREEN1 retained. '+note+' '+decisions+'\n'
assert path.read_bytes()==raw
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
c.pipeline(ROOT,'docs: record measured traded-fill latency and disjoint retirement/source repair decisions',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(ROOT,'rev-parse','HEAD')
path=AREA/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=new,p5_runtime_source=SOURCE,p5_live_runtime_jobs=0,
    p5_current_diagnostics={'native':{'label':'DIAG-P5-PRELUDE-984f1fa5-NB','exit':1,'pytest_seconds':109.35,'runner_seconds':113.6,'failure':'PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED','trade_commit_wall_ns':4946789858,'origin_wall_ns':1768567396,'origin_writer_cpu_ns':1398063487,'decode_samples':0,'decode_empty_is_not_zero_json_cost':True,'load_samples':21,'archive':'830ecb860a39a9e4c7e4dc3eef11553e97ce6a23eb1601f9a0011e9e8356d448'},'x86':{'label':'DIAG-P5-PRELUDE-984f1fa5-B','receipt_exit':3,'process_exit':137,'verdict':'INFRA_NO_GATE_SUMMARY','owned_stop_window_s':180,'retirement_cycle_evidence':True,'archive':'aaca84063ae286691e06ab20cce0bec4e8d7e652a5e3aa4b60bddba59452cf8f'},'all_terminal':True,'all_owned_cleanup':True,'qualifying':False},
    p5_next_repairs={'core_retirement':'CACHE_ONLY_CONCRETE_PRODUCT_PATCH','source_reuse_journal_latency':'CACHE_ONLY_CONCRETE_PRODUCT_PATCH','source_owner_until_ACK':'Root','deadlines_unchanged':True},next='Review two disjoint concrete CACHE product patches and causal controls; source ACK/claims/sync before tracked repairs. No broad gate until actual directed consumer terminates. All18/full scope unchanged.',updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_prelude_current_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',qualifying=False)
value['p5_latest_runtime']['observer_x86']=value['p5_current_diagnostics']['x86']
value['p5_latest_runtime']['observer_native']=value['p5_current_diagnostics']['native']
value['p5_carrier_pr']['head']=new
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
for name in ('record_prelude_terminal_20261125.py','extract_source_reuse_after.py','archive_diagnostic_without_summary.py'):
    (CANON/'.cache/p5-closure-20261123'/name).write_bytes((ROOT/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'head':new,'source':SOURCE,'diagnostics':'ALL_TERMINAL_RED_AND_INFRA','jobs_alive':0,'next':'TWO_DISJOINT_CACHE_PRODUCT_REPAIR_PROPOSALS','phase_acceptance':False}))

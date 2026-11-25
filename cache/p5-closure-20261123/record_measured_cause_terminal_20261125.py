from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
BEFORE='b9a752b98ea4d3c8223cdd9cdbd7992ca9c97931'
H='22efb1970c3c6df26115e9d6c6c47eb36cdd56b4'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('measured_terminal_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('measured_terminal_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
records={}
for suffix in ('NEW4','B','NB'):
    label='DIAG-P5-FIX-22efb1-'+suffix
    area=A/'writer-cost-baseline'/label
    receipt=json.loads((C/'.cache/integration/receipts'/(label+'.json')).read_text())
    assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area/'cleanup.json').read_text())['removed']
    archive=json.loads((area/'archive.json').read_text())
    records[suffix]={'label':label,'exit':receipt['exit'],'archive_sha256':archive['sha256'],'owned_frozen_removed':True}
    if suffix=='NB':
        proof=json.loads((area/'busy-refusal-proof.json').read_text())
        assert not proof['pytest_started'] and receipt['exit']==3
        records[suffix].update(pytest_started=False,busy_proof=proof)
    else:
        summary=json.loads((area/'terminal-summary.json').read_text())['steps']['pytest-B']
        records[suffix].update(outcomes=summary['report']['outcomes'],runner_seconds=summary['seconds'],failures=summary['report']['failures'])
        assert (area/'host-monitor-terminal.json').exists()
        if suffix=='B':
            measured=json.loads((area/'after-measured.json').read_text())
            records[suffix].update(async_spans=measured['protection_prelude']['async_spans'],errors=measured['errors'])
load_area=A/'native-load-observations/DIAG-P5-FIX-22efb1-NB'
paths=sorted(p for p in load_area.iterdir() if p.suffix=='.json' and p.name[:3].isdigit())
assert len(paths)==2 and not (load_area/'terminal.json').exists()
load={'observer_session':34834,'exit':1,'complete':False,'successful_sample_files':[str(p) for p in paths],'samples':[json.loads(p.read_text()) for p in paths],'failure':'subprocess.TimeoutExpired on next production read, original25s unchanged','terminal_receipt_observed':False,'outcome_or_load_attribution':'UNKNOWN','new_guard':'Source-reviewed persistence of partial stdout/stderr and TIMEOUT_INCOMPLETE metadata then re-raise original timeout; no retries/timeout lift','new_guard_sha256':hashlib.sha256((R/'.cache/p5-closure-20261123/observe_router_load_for_measurement.py').read_bytes()).hexdigest(),'new_guard_intentional_timeout_test':False}
holder=json.loads((C/'.cache/integration/receipts/QUAL-MARGIN-FCAC753-NATIVE-B.json').read_text())
out=A/'measured-cause-terminal-20261125'
out.mkdir(exist_ok=False)
(out/'results.json').write_text(json.dumps({'head':H,'records':records,'load_observer_failure':load,'holder_observed_state':holder['state'],'all_root_receipts_terminal_archived_owned_cleanup':True,'phase_acceptance':False},indent=2)+'\n')
message=('Current22ef actual fullstatic42B/Aempty GREEN/f3ceaf0a and sourceC0 2240d371 held. Changed diagnostics all TERMINAL/archived/owned cleanup: NEW4RED4/archive5759b9de now passes prior STALE boundary but fails totalledger-item oracle1vs2; SourceReuse reads complete actual two-item repr +L0 revoke/recheck contracts: old zero-held EXPIRED tombstone +new positively-held PRIMARY dispatch, exact conservation/lineage proof pending instead of deleting history or changing product. Originalx86Fill RED1/28.89s pytest/31.2s runner/archive6efe980a/topa33b: commit .443831373+origin .281496350=.725327723s beforeGuard, begin_stage succeeds, protect4.714901254s then STAGE_HORIZON_EXPIRED in post-accepted positionverification. No causal speedup claim. Core next CACHE measured guard-stage repetition/cost repair, real5s6s/FULL/currentness/parent/money checks held; no new profiler. NativeNB INFRA_BUSY/no pytest/archive76895cd8, holderQUAL-MARGIN-FCAC753-NATIVE-B untouched; only fresh retry after actual holder terminal. Readonly load observer ended TimeoutExpired25s after2successful before-receipt samples; incomplete/no native cost claim/no fabricated terminal summary. Source-reviewed tool now persists partial timeout evidence and reraises original exception without retry/lift. No live Root runtime/monitor/load jobs. All18/42B/earlierA/B/fullLinux/native/hardening/mutations/finalreview/verifiedmerge/release/deploy OPEN.')
replacements={
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 actual22ef; static42B/Aempty/sourceC0 GREEN. Current changed diagnostics terminal RED/BUSY with archives/owned cleanup; all final integration/acceptance/merge/release/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Prior bounded SYSTEM evidence held. Current NEW4 cleared original STALE refusal, now reaches actual ledger total-row oracle1vs2; zero-held historical tombstone +positive dispatch contract proof is next. No control pass or phase credit.\n',
 '- **Current P5 source:**':'- **Current P5 source:** '+message+'\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Actual22ef static/source C0 GREEN; all current runtime receipts terminal RED/BUSY/archived/owned cleanup. All18 OPEN. Core CACHE protection cost, SourceReuse CACHE actual reservation lineage oracle; native waits actual holder terminal. |\n',
 '| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current x86 preGuard .725327723s; protection still expires after accepted stop in positionverification. Native no tests/BUSY. Core measured guard-path cause repair next; original5s6s held. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Existing Retained scope adopted22ef; original CPU profiler retired after archived evidence. Core CACHE P5-GUARD-STAGE-COST-20261125: reuse current stage/SYSTEM/Writer/step metrics for minimal actual-cause repair, no new profiler/safety removal; Root owns source/runs. |\n',
 '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / NAJI | Live-peer fix cleared prior STALE boundary. SourceReuse CACHE P5-LEDGER-ITEM-COUNT-20261125: actual old EXPIRED zero-held row+new primary-bound live row; prove committed revoke/replacement lineage and conservation instead of stale total-row count, keep history/product/material assertions. Root ACK/current gate pending. |\n',
}
path=R/'docs/HANDOFF.md'
lines=path.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    lines[index]=replacement
path.write_text(''.join(lines),newline='\n')
path=R/'docs/evidence/phase-5/report.md'
lines=path.read_text().splitlines(keepends=True)
index,=[i for i,line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index]='Current checkpoint (2026-11-24): '+message+'\n'
path.write_text(''.join(lines),newline='\n')
path=R/'docs/spec/mistakes-ledger.md'
path.write_text(path.read_text()+'\n\n### 2026-11-25 — Preserve an interrupted load observation as incomplete\n\nA read-only production SSH load observer raised its original25s TimeoutExpired after two successful samples; it never produced a terminal observation. Preserve that failure and those two samples without inferring native cost or writing a synthetic terminal receipt. The workflow helper now writes partial stdout/stderr and a typed TIMEOUT_INCOMPLETE sample before reraising the original exception. It adds no retry, timeout extension or production action; source reviewed, no intentional runtime timeout replay.\n',newline='\n')
c.pipeline(R,'docs: record current protection and ledger causes with native busy refusal',['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD')
path=A/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_live_runtime_jobs=0,p5_measured_cause_terminal={'head':H,'results':str(out/'results.json'),'all_terminal_archived_owned_cleanup':True,'native_pytest_started':False,'native_load_complete':False},updated_utc=datetime.now(timezone.utc).isoformat(),next='Core actual protection-stage cost repair +SourceReuse actual expired/active reservation lineage oracle CACHE; native retry only after QUAL-MARGIN-FCAC753 terminal and current source gates valid. All18/full acceptance OPEN.')
value['p5_measured_cause_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',sessions={},receipts=records)
value['p5_next_code_proposals']={'source_owner':'Root','reservation_lineage_oracle':'p5_system_source_reuse CACHE_ONLY','guard_stage_cost':'p5_waveb_core CACHE_ONLY','new_profiler_framework':False,'source_or_runtime_permission':False}
path.write_text(json.dumps(value,indent=2)+'\n')
for name in ('record_measured_cause_terminal_20261125.py','observe_router_load_for_measurement.py'):
    (C/'.cache/p5-closure-20261123'/name).write_bytes((R/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'head':head,'source':H,'all_root_jobs_terminal':True,'holder_state':holder['state'],'phase_acceptance':False}))

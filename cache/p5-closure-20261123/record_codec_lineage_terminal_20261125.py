from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
BEFORE='a5e0f7ae2f910de0eefb25e91dc6d9620994a0c2'
H='16306fc69b19a43222b1784994d81c602e12b785'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('codec_terminal_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('codec_terminal_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
records={}
for suffix in ('NEW4','B','NB'):
    label='DIAG-P5-CODEC-16306f-'+suffix
    area=A/'writer-cost-baseline'/label
    receipt=json.loads((C/'.cache/integration/receipts'/(label+'.json')).read_text())
    assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area/'cleanup.json').read_text())['removed']
    summary=json.loads((area/'terminal-summary.json').read_text())['steps']['pytest-B']
    records[suffix]={'label':label,'exit':receipt['exit'],'archive_sha256':json.loads((area/'archive.json').read_text())['sha256'],'outcomes':summary['report']['outcomes'],'runner_seconds':summary['seconds'],'failures':summary['report']['failures'],'owned_frozen_removed':True}
    if suffix!='NEW4':
        value=json.loads((area/'after-measured.json').read_text())
        records[suffix].update(async_spans=value['protection_prelude']['async_spans'],errors=value['errors'])
assert records['NEW4']['exit']==0 and records['NEW4']['outcomes']=={'passed':4}
load_area=A/'native-load-observations/DIAG-P5-CODEC-16306f-NB'
samples=[json.loads(p.read_text()) for p in sorted(load_area.iterdir()) if p.suffix=='.json' and p.name[:3].isdigit()]
assert any(p.get('status')=='TIMEOUT_INCOMPLETE' for p in samples) and not (load_area/'terminal.json').exists()
watch=A/'sync-lock-auto-continue-20261125/progress.json'
sync_state=json.loads(watch.read_text())
out=A/'codec-lineage-terminal-20261125'
out.mkdir(exist_ok=False)
(out/'results.json').write_text(json.dumps({'head':H,'records':records,'all_current_runtime_receipts_terminal_archived_owned_cleanup':True,'native_load':{'complete':False,'session':30349,'exit':1,'samples':samples,'terminal_receipt_observed':False,'load_or_speedup_attribution':'UNKNOWN'},'sync_auto_continue_snapshot':sync_state,'phase_acceptance':False},indent=2)+'\n')
message=('Current16306fc6 actual static10B/Aempty GREEN5611eea3/sourceC0 23e041cd held. All changed runtime receipts TERMINAL/archived/owned cleanup. NEW4 GREEN4/117.11s pytest/119.8runner/archive30e9c295: genuine ownFull +two real foreign-write interventions +own rollback allpassed with committed reservation-lineage/canonical money proof; original repeat/DUPLICATE_INTENT and byte/control oracles held. Bounded diagnostic only, not phase acceptance; retain unchanged-input evidence. OriginalFill x86 RED1/33.73s pytest/36.4runner/archive4a2ac5d3/topa33b: commit .500479855+origin .316624417=.817104272s preGuard, stage succeeds, postaccepted position verification STAGE_HORIZON_EXPIRED. Native test3 RED1/99.82s pytest/104.1runner/archive03cab2a4/topa33b: commit2.565631778+origin1.470216809=4.035848587s preGuard, stage succeeds, initialcheckpoint physicalreaddeadline at protection_origin/read_items. No native protection pass or causal speedup attributed; production load observerSSH255/Timeout25 saved/incomplete, no fabricated observations. Core CACHE next actual-cause task: source-prove SAME PaperRiskEvent payload duplicate within one existing real job and output immutability before any pure decode reuse;19 origin calls alone are NOT duplicate proof. If source cannotprove it, extend EXISTING bounded byte-group observer only, no profiler/framework/authoritycache/guard or deadline lift. Root owns source/runs; NEW4 unchanged GREEN not replayed without changed relevant input. Automatic normal sync continuation is ACTIVE, actual lock-only retries saved in sync-lock-auto-continue-20261125; no force/deletion override, not deployment. Userdecision is on main f8c6db5d. All18/old42B/earlierA/B/fullLinux/native/hardening/mutations/finalreview/verifiedmerge/release/deploy OPEN.')
replacements={
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 current16306f static10B/Aempty/sourceC0 GREEN. NEW4 boundedGREEN4; protection RED on x86/native. All final integration/acceptance/merge/release/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Current163 genuine primary-source NEW4 GREEN4/30e9c295, owned cleanup; all original four interventions/byte oracles and corrected actual financial lineage pass. Reuse unchanged input. Broader10B/old42B/native/whole-phase acceptance OPEN.\n',
 '- **Current P5 source:**':'- **Current P5 source:** '+message+'\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Current163 NEW4 boundedGREEN4, protection x86/native RED, all runtime receipts archived/owned cleanup. Core next pure-decode duplicate proof/repair; all18/broader/final acceptance OPEN. Sync lock continuation remains active. |\n',
 '| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current163 x86 preGuard .817104272s then postaccepted position horizon; native preGuard4.035848587s then initialcheckpoint physical deadline. No savings/load attribution or currentprotectionpass; exact cause work next, real5s6s held. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Core CACHE next: actual same-payload PaperRiskEvent decode duplication within existing job, deep ordinary value immutability/full strict boundary before reuse; otherwise tiny existing byte-group observer.19call count notduplicationproof, no new profiler/authoritycache/guard removal. Root source/runtime. |\n',
 '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / NAJI | SourceReuse lineage236e +livepeerb49 nowactualNEW4 GREEN4/30e9c295, source163. All four interventions/byte controls/real conservation pass; unchanged evidence retained. Author leases returned; required broader/native qualification stillOPEN. |\n',
 '| P5-SYNC-AUTO-CONTINUE-20261125 |':'| P5-SYNC-AUTO-CONTINUE-20261125 | Root Codex01a20925 / NAJI | ACTIVE session53374, original normal sync only; actual LOCK_HELD retries automatically, progress/attempt outputs canonical sync-lock-auto-continue-20261125. One watcher, no lock/deletion override, not deployment; phase work continues. |\n',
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
c.pipeline(R,'docs: retain genuine primary passes and current protection causes',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD')
path=A/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_live_runtime_jobs=0,p5_codec_lineage_terminal={'head':H,'results':str(out/'results.json'),'all_terminal_archived_owned_cleanup':True,'primary_green':4,'protection_x86_native':'RED','load_complete':False},updated_utc=datetime.now(timezone.utc).isoformat(),next='Core source-proven within-job PaperRiskEvent duplicate decode repair or existing finite body-group measurement; preserve NEW4GREEN4 unchanged. Automatic sync session53374 continues actual lock refusals; no phase acceptance.')
value['p5_guard_codec_reservation_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',sessions={},receipts=records)
value['p5_sync_auto_continue'].update(state=sync_state['state'],session=53374,progress_path=str(watch))
value['p5_next_code_proposals']={'source_owner':'Root','pure_risk_decode_or_minimal_existing_probe':'p5_waveb_core CACHE_ONLY','source_or_runtime_permission':False,'new_profiler_framework':False}
path.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/record_codec_lineage_terminal_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'source':H,'primary_green':4,'runtime_jobs':0,'sync_state':sync_state['state'],'phase_acceptance':False}))

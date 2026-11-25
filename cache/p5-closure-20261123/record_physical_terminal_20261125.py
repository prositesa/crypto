from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
BEFORE='c235bffa1a74e06dc320d69ee1254400b7ebe500';H='ccbbcf527bf7faf95067929e08065534214b885a'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
g=module('physical_terminal_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=module('physical_terminal_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
records={}
for suffix in ('B','NB'):
    label='DIAG-P5-PHYSICAL-ccbbcf-'+suffix;area=A/'writer-cost-baseline'/label
    receipt=json.loads((C/'.cache/integration/receipts'/(label+'.json')).read_text());assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert json.loads((area/'cleanup.json').read_text())['removed']
    summary=json.loads((area/'terminal-summary.json').read_text());assert summary['head']==H;step=summary['steps']['pytest-B']
    measured=json.loads((area/'after-measured.json').read_text());prelude=measured['protection_prelude'];assert prelude['physical_drops']==0
    publications=[row for row in prelude['physical_calls'] if row.get('physical_read_method')=='_publish_native_protection_checkpoint']
    records[suffix]=dict(label=label,exit=receipt['exit'],archive_sha256=json.loads((area/'archive.json').read_text())['sha256'],outcomes=step['report']['outcomes'],runner_seconds=step['seconds'],failures=step['report']['failures'],owned_frozen_removed=True,async_spans=prelude['async_spans'],physical_calls=prelude['physical_calls'],physical_drops=0,publish_calls=len(publications),errors=measured['errors'])
assert records['B']['publish_calls']==5 and len(records['B']['physical_calls'])==30
assert records['NB']['publish_calls']==1 and len(records['NB']['physical_calls'])==7
assert records['B']['errors'][0]['message']=='PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE'
assert records['NB']['errors'][0]['message']=='PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED'
load_area=A/'native-load-observations/DIAG-P5-PHYSICAL-ccbbcf-NB';samples=[json.loads(p.read_text()) for p in sorted(load_area.iterdir()) if p.suffix=='.json' and p.name[:3].isdigit()]
assert sum(row['exit']==0 for row in samples)==2 and any(row.get('status')=='TIMEOUT_INCOMPLETE' for row in samples)
out=A/'physical-observer-terminal-20261125';out.mkdir(exist_ok=False);(out/'results.json').write_text(json.dumps(dict(head=H,records=records,all_terminal_archived_owned_cleanup=True,native_load=dict(complete=False,successful_samples=2,samples=samples,attribution='UNKNOWN'),phase_acceptance=False),indent=2)+'\n')
msg=('Current ccbb observer measurement over unchanged product526: all B/NB original runs TERMINAL/archived/owned frozen+remote cleanup, both RED/topa33b. X8627.22s pytest/29.5runner/archive301611c9:30 physicalcalls/drops0,5 checkpoint publications (first4 succeed,5th raises). Actual first guard cause PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE at paper_risk1718: VERIFY_ORDER/FREEZE_ENTRY branch finds no causal query; checkpoint producer1249 calls derive_primary_effect_completion_v2 with queries=(). This is a concrete completion-evidence defect, not proof PROTECT_FILL unsupported (that kind uses its existing separate proof branch). Native98.78s pytest/103.1runner/archive42941488:7 calls/drops0, first checkpoint publish1.274718427s wall/1.0555764CPU, sync .135098599wall/.08540713CPU; physical deadline at checkpoint_image619 after origin verification, original origin1.208770288s and commit2.309709693s. No isolated savings or protection pass. Current workload body repeated history/verification remains performance debt. Root next Core CACHE claim two Store files paper_risk.py/paper_protection.py plus tests/unit/store/test_paper_protection_checkpoint.py: join original durable causal QUERY evidence for completion, preserve real all-effects discharge/chronology/parent/same-FULL checks; if no causal query exists keep debt and complete required original lifecycle, never fake/skip/accept empty evidence. Root coordinates performance design using current complete timings; no more speculative decoder caches/deadline lift. Primary526 NEW4 boundedGREEN4 retained unchanged, no replay. Load2success thenTimeout25 incomplete, originals retained. All18/required27B25A/broader gates/final independent review/merge/release/deploy OPEN.')
replacements={
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current physical measurement complete with30/7 calls/drops0. X86 exposes missing causal QUERY evidence at completion; native firstpublish stilldeadline. All acceptance/final independent review/merge/release/deploy OPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Existing observer measurement complete: x86 causal QUERY completion defect, native verification cost/deadline; both archived/cleaned. Core causal QUERY repair claimed, all18OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Actual30/7 physical calls/drops0. X865th checkpoint missing QUERY discharge evidence; native first checkpoint1.2747s expires after origin. Real5s6s unchanged; bounded primaryGREEN4 held. |\n',
'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI; Core CACHE author | Claim Store paper_risk.py/paper_protection.py and test_paper_protection_checkpoint.py causal QUERY evidence join at checkpoint completion. Preserve all-effects/same-FULL/chronology/real execution; no fake/skip/deadline/DB authority cache. Root source/runs. |\n',
}
p=R/'docs/HANDOFF.md';lines=p.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)];lines[index]=replacement
p.write_text(''.join(lines),newline='\n');p=R/'docs/evidence/phase-5/report.md';lines=p.read_text().splitlines(keepends=True);index,=[i for i,line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')];lines[index]='Current checkpoint (2026-11-24): '+msg+'\n';p.write_text(''.join(lines),newline='\n')
c.pipeline(R,'docs: retain full checkpoint timing and claim causal query completion',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD');p=A/'current-v7.json';value=json.loads(p.read_text());value.update(p5_root_head=head,p5_live_runtime_jobs=0,p5_physical_observer_terminal=dict(head=H,results=str(out/'results.json'),all_terminal_archived_owned_cleanup=True,protection_x86_native='RED',physical_coverage_complete_for_run=True),updated_utc=datetime.now(timezone.utc).isoformat(),next='Core CACHE original causal QUERY completion evidence repair in two Store files plus checkpoint test; Root performance design from full measured checkpoint timings. No speculative cache/deadline change; all18OPEN.');value['p5_physical_observer_runs'].update(state='ALL_TERMINAL_ARCHIVED_OWNED_CLEANUP',sessions={},observed_receipt_states={s:'TERMINAL' for s in records},receipts=records);p.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/record_physical_terminal_20261125.py').write_bytes(Path(__file__).read_bytes());print(json.dumps(dict(head=head,source=H,runtime_jobs=0,phase_acceptance=False)))

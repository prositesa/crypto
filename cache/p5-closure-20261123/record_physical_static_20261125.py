from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
H='ccbbcf527bf7faf95067929e08065534214b885a'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
g=module('physical_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=module('physical_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-PHYSICAL-ccbbcf';pg=json.loads((area/'result.json').read_text());archive=json.loads((area/'archive.json').read_text())
assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text();assert 'leg B on the 1 affected paths:' in stdout and 'PREGATE-LEG-A []' in stdout
proof=json.loads((A/'physical-observer-coverage-20261125/source-proof.json').read_text());raw=Path(proof['direct_review_path']).read_bytes();review=json.loads(raw);digest=hashlib.sha256(raw).hexdigest()
assert review['head']==H and review['status']=='ROOT_DIRECT_SMALL_TEST_REVIEW' and not review['findings']
assert review['independent_final_batch_review']=='OPEN_REQUIRED_BEFORE_MERGE'
msg=('Current ccbbcf52 existing physical observer coverage32/publication label: actual full frozen static GREEN0/B1/Aempty/archive'+archive['sha256']+', owned freeze removed. Root direct small-test review/'+digest+'; product526c unchanged and prior independent C0 8a01be58 held, final independent integrated batch review remains OPEN. Original whole test AST inverse held, no original assertion/clock/budget/product call changed. ROOT RUN CLAIM original B/NB DIAG-P5-PHYSICAL-ccbbcf diagnostics only, exact frozen source/receipt-before-monitor/native test3 only; no NEW4 replay because unchanged scenario/product retains526 GREEN4/88162c0b. Existing cap4 dropped23/3 original async Writer.run calls; new32 is bounded, future overflow/overhead UNKNOWN, no new profiler. No current runtime pass or savings. Prior x86/native protectionRED retained; all18/required27B25A/broaderLinux/native/hardening/mutations/final review/merge/release/deploy OPEN.')
replacements={
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current ccbb observer-only staticB1/Aempty GREEN, Root direct review/prior independent product526 C0 held; original B/NB measurement next. Final independent review/all acceptance OPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Observer-only ccbb full static/direct review GREEN; original B/NB measurement claimed. Product526/NEW4GREEN4 retained, all18/final independent review/acceptance OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Existing physical observer coverage32/publish label full static GREEN; actual B/NB timings next. Real5s6s/product unchanged, no performance/pass claimed. |\n',
}
p=R/'docs/HANDOFF.md';lines=p.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)];lines[index]=replacement
p.write_text(''.join(lines),newline='\n');p=R/'docs/evidence/phase-5/report.md';lines=p.read_text().splitlines(keepends=True);index,=[i for i,line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')];lines[index]='Current checkpoint (2026-11-24): '+msg+'\n';p.write_text(''.join(lines),newline='\n')
c.pipeline(R,'docs: bind finite physical observer check and measurement claim',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD');p=A/'current-v7.json';value=json.loads(p.read_text());value.update(p5_root_head=head,p5_physical_observer_static=dict(head=H,exit=0,B=1,A=[],archive_sha256=archive['sha256'],frozen_removed=True),p5_physical_observer_runs=dict(head=H,state='CLAIMED_NOT_STARTED',labels=['DIAG-P5-PHYSICAL-ccbbcf-'+s for s in ('B','NB')]),updated_utc=datetime.now(timezone.utc).isoformat());p.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/record_physical_static_20261125.py').write_bytes(Path(__file__).read_bytes());print(json.dumps(dict(head=head,source=H,phase_acceptance=False)))

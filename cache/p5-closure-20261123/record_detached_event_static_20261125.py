from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';H='a3b670eee484d97024a89e825953a0ad656b950a'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
g=module('event_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=module('event_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-DETACHED-EVENT-a3b670';pg=json.loads((area/'result.json').read_text());archive=json.loads((area/'archive.json').read_text())
assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text();assert 'PREGATE-LEG-A []' in stdout and 'leg B on the 23 affected paths:' in stdout
rp=R/'.cache/p5-closure-20261123/review/p5-financial-8314.json';raw=rp.read_bytes();review=json.loads(raw);digest=hashlib.sha256(raw).hexdigest();assert review['head']==H and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings'] and review['combined_source_review_complete']
msg=('Current actuala3b670ee exact detached risk-event decoder e10e/1a677b. ONE actual frozen full static delta GREEN0/23B/Aempty/fence0/archive'+archive['sha256']+', owned frozen removed; SAME exact source C0 CLOSED0/'+digest+'. Strict full parser/canonical/error/subclass-Self behavior held; existing per-job exact-byte memo returns deep-independent valid models every scoped call, never authority/current/parent/IO cache. Source-proven repeated observation body on reached default-head origin path, not19equal or savings. ROOT RUN CLAIM fresh DIAG-P5-EVENT-a3b670-NEW4/B/NB; original Fill2cd/current primary236e; actual x86 Root4/global6 capacity, P5 native ONLYtest3, readonly load attempted and gaps explicit, receipt-before-monitor. No current runtime result/pass/savings. Prior163NEW4GREEN4/archive30e9c295 retained source-bound, current relevant code changed so freshcontrols justified. Priorprotectionx86/nativeRED and loadincomplete held. Automatic normal sync command exited0 onattempt10; original code-merge-busy/refused-deletion/skip/router-drift report retained, complete sync cleanliness remains OPEN and is being inspected. No deployment claim. All18/23B/old42B/10B/earlierA/fullLinux/native/hardening/mutations/finalreview/merge/release/deploy OPEN.')
replacements={
 '- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Exact layered42f4/d209/b2/d62/22ef/163/a3b source equations in canonical continuity; current detached event decoder changes only paper_risk.py. Latest actualgates/results below.\n',
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 currenta3b670; static23B/Aempty/source C0 GREEN, changed original diagnostics next. Broader/final acceptance/merge/release/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Actual163 NEW4 boundedGREEN4 retained. Current a3b PaperRisk decoder changed a relevant input, so freshfourcontrols next; no newer control/phase credit yet.\n',
 '- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Currenta3b670 static23B/Aempty/source C0 GREEN, original changed x86/test3+NEW4 claimed; all18/broader/final acceptance OPEN. Auto sync completed attempt10. |\n',
 '| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current a3b detached exact-body decode; all real IO/parent/FULL/currentness/5s6s checks held. Actual static/source C0 GREEN, current original x86/test3 result pending. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Coree10e adopteda3b, strict parser/source/C0 static GREEN, fresh independent effects/fields-set by existing detach helper; no authoritycache. Author lease returned; runtime/savings pendingRoot. |\n',
}
path=R/'docs/HANDOFF.md';lines=path.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)];lines[index]=replacement
path.write_text(''.join(lines),newline='\n');path=R/'docs/evidence/phase-5/report.md';lines=path.read_text().splitlines(keepends=True);index,=[i for i,line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')];lines[index]='Current checkpoint (2026-11-24): '+msg+'\n';path.write_text(''.join(lines),newline='\n')
c.pipeline(R,'docs: bind detached event source gates and original run claim',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD');path=A/'current-v7.json';value=json.loads(path.read_text());value.update(p5_root_head=head,p5_detached_event_static={'head':H,'exit':0,'B':23,'A':[],'archive_sha256':archive['sha256'],'frozen_removed':True},p5_detached_event_review={'head':H,'sha256':digest,'status':'CLOSED0_SOURCE_REVIEW_ONLY'},p5_detached_event_runs={'head':H,'state':'CLAIMED_NOT_STARTED','labels':['DIAG-P5-EVENT-a3b670-'+s for s in ('NEW4','B','NB')]},updated_utc=datetime.now(timezone.utc).isoformat());path.write_text(json.dumps(value,indent=2)+'\n');(C/'.cache/p5-closure-20261123/record_detached_event_static_20261125.py').write_bytes(Path(__file__).read_bytes());print(json.dumps({'head':head,'source':H,'review_sha256':digest,'phase_acceptance':False}))

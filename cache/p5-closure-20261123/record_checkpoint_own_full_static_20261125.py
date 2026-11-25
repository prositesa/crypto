from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'; H='76bcee2c7f081e849f8bc66247e1505c9fa92fee'
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path); v=importlib.util.module_from_spec(s); s.loader.exec_module(v); return v
g=module('own_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('own_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-OWN-76bcee'; pg=json.loads((area/'result.json').read_text()); archive=json.loads((area/'archive.json').read_text()); assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text(); count=int(re.search(r'leg B on the (\d+) affected paths:',stdout)[1]); paths_a=json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])',stdout)[1]); assert count==35 and not paths_a
raw=(R/'.cache/p5-closure-20261123/review/p5-financial-8314.json').read_bytes(); review=json.loads(raw); digest=hashlib.sha256(raw).hexdigest(); assert review['head']==H and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and review['combined_source_review_complete'] and not review['findings']
sync_path=A/'sync-query-capture-terminal-20261125/progress.json'; sync=json.loads(sync_path.read_text()); assert sync['state']=='COMPLETE' and sync['attempt']==3
load_path=A/'router-load-cat/own-full-before-20261125/result.json'; load=json.loads(load_path.read_text()); assert load['exit']==0 and load['status']=='COMPLETE_RAW'
msg=('Current76bcee2 exact guarded own-FULL historical checkpoint-origin v2: actual full frozen static GREEN0/35B/Aempty/archive'+archive['sha256']+', owned freeze removed; SAME actual source review CLOSED0/'+digest+'. New35B and prior38B/A6/broader runtime debt remain OPEN, not waived by this smaller delta. Real autocommit race handled by same Writer/fresh fingerprint at actual reuse read, fallback full scan; all remaining checkpoint/physical/budget predicates held. ROOT RUN CLAIM original Fill DIAG-P5-OWN-76bcee-B/NB x86/test3 only, exact frozen code/review/receipts/capacity and original5s6s. No NEW4 replay: current code adds optional _Known DATA and checkpoint-only methods/calls; shared primary algorithms/_Trust/_sync/_reset/_trusted/_fingerprint byte-held, prior59aGREEN4 remains source-bound and is not a checkpoint-branch proof. Load cat before read successful07:31:25–33UTC: hostload2.23/2.23/2.13, production cgroup memory12884418560B/cumulativeCPU recorded; no whole-router CPU percentage, peak or performance attribution. Previous Python observerTimeout remains preserved, smaller read changed measured input. Normal sync62373 COMPLETE attempt3; original skip/refused-deletion/drift reports retained, no full alignment/deploy claim. Immutable three-doc merge resolution preview preserves all nonmarker lines and removes3identical P5 copies; not applied/qualified, refresh before final merged-tree train. All18/final review/merge/release/deploy OPEN.')
replacements={
'- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Current76 own-FULL v2 exact frozen static35B/Aempty and SAME source C0 GREEN. Actual changed Fill x86/test3 next; prior bounded controls retained source-bound.\n',
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current76 static35B/Aempty/source C0 GREEN, actual changed Fill diagnostics claimed. Three-doc merge preview prepared only; all final acceptance/merge/release/deploy OPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Current76 static35B/Aempty/SAME source C0 GREEN; original Fill x86/test3 claimed. Prior59aGREEN4/FillRED and all18/full qualification OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Guarded same-job own-FULL origin reuse static/source C0 GREEN; original x86/P5test3 diagnostics next. Real5s6s and full fallback retained; current protection not passed. |\n',
}
p=R/'docs/HANDOFF.md'; raw_h=p.read_bytes(); rows=raw_h.decode().splitlines(keepends=True)
for prefix,text in replacements.items():
    i,=[i for i,line in enumerate(rows) if line.startswith(prefix)]; rows[i]=text
assert p.read_bytes()==raw_h; p.write_text(''.join(rows),newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); i,=[i for i,line in enumerate(rows) if line.startswith('Current checkpoint (2026-11-24):')]; rows[i]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
c.pipeline(R,'docs: bind checkpoint own full source gates and measured load',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD'); p=A/'current-v7.json'; v=json.loads(p.read_text()); assert v['p5_root_head']==H
v.update(p5_root_head=head,p5_checkpoint_own_full_static=dict(head=H,exit=0,B=count,A=paths_a,archive_sha256=archive['sha256'],frozen_removed=True),p5_checkpoint_own_full_review=dict(head=H,sha256=digest,status='CLOSED0_SOURCE_REVIEW_ONLY'),p5_checkpoint_own_full_runs=dict(head=H,state='CLAIMED_NOT_STARTED',labels=['DIAG-P5-OWN-76bcee-'+s for s in ('B','NB')]),p5_result_sync=dict(session=62373,progress_path=str(sync_path),snapshot=sync,full_alignment_or_deployment=False),p5_router_cat_before=dict(path=str(load_path),result=load),updated_utc=datetime.now(timezone.utc).isoformat()); v['p5_checkpoint_own_full_union']['independent_review']='CLOSED0_SOURCE_REVIEW_ONLY'; p.write_text(json.dumps(v,indent=2)+'\n')
for name in (Path(__file__).name,'configure_causal_observer_runs_20261125.py','prepare_causal_observer_runs_20261125.py','publish_current_p5_state_20261125.py','outline_merge_conflicts_20261125.py'):
    (C/'.cache/p5-closure-20261123'/name).write_bytes((R/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps(dict(head=head,source=H,B=count,A=0,review_sha256=digest,phase_acceptance=False)))

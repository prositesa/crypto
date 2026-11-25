from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'; H='cf152a666254f2d51489c06dfbedaf1c640097a9'
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path); v=importlib.util.module_from_spec(s); s.loader.exec_module(v); return v
g=module('hd_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('hd_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-HD-cf152a'; pg=json.loads((area/'result.json').read_text()); archive=json.loads((area/'archive.json').read_text()); assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text(); count=int(re.search(r'leg B on the (\d+) affected paths:',stdout)[1]); paths_a=json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])',stdout)[1]); assert count==40 and len(paths_a)==39
raw=(R/'.cache/p5-closure-20261123/review/p5-financial-8314.json').read_bytes(); review=json.loads(raw); digest=hashlib.sha256(raw).hexdigest(); assert review['head']==H and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and review['combined_source_review_complete'] and not review['findings']
msg=('Currentcf152a66 combined historical lookup + operational PAPER QUERY: actual full frozen static GREEN0/40B/A39/archive'+archive['sha256']+', owned freeze removed; SAME actual integrated three-source review CLOSED0/'+digest+'. All40B/39A and prior broader/full-phase scopes remain runtime debt. Historical projection repeats already-accepted facts after original verifier/effect scope; whole old scan fallback/error/limit/currentness kept. Operational query uses actual original read/FULL/readback before cursor ACK, separate startup/operational custody, fresh whole debt census, all original5s cover/original outer observation limits and two-role retirement preserved. Author prototypes and earlier failures retained, no test/assertion changes. ROOT RUN CLAIM fresh original NEW4/B/NB DIAG-P5-HD-cf152a: _sync/_reset/index and source selectors/lifecycle changed reached inputs, so actual four shared own/foreign/rollback controls and genuine Fill x86/P5test3 are required. Frozen original source/review/receipts, native targettest3 only, actual Docker capacity and receipt-before-monitor. During-run read-only cat/proc load observer is bounded and source-bound; observations do not qualify product or prove isolated speedup/peak/whole CPU percent. No current runtime or normal-cover pass. All18/mutations/broaderLinux/native/final merged-tree qualification/review/merge/release/deploy OPEN.')
replacements={
'- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Currentcf15 combined historical DATA/operational QUERY full frozen static40B/A39 and SAME source C0 GREEN. Actual changed NEW4/Fill x86/test3 next.\n',
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Currentcf15 static40B/A39/SAME combined source C0 GREEN; actual changed original diagnostics claimed. Final merged-source train/all18/merge/release/deploy OPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Currentcf15 combined static40B/A39/source C0 GREEN. Actual changed NEW4/Fill x86/test3 next; all18/final train OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Currentcf15 historical lookup+actual operational QUERY full static/source C0 GREEN; original x86/test3 diagnostics next. Intrinsic first-fill5s and original outer query horizon held; no current protection pass. |\n',
}
p=R/'docs/HANDOFF.md'; raw_h=p.read_bytes(); rows=raw_h.decode().splitlines(keepends=True)
for prefix,text in replacements.items():
    i,=[i for i,x in enumerate(rows) if x.startswith(prefix)]; rows[i]=text
assert p.read_bytes()==raw_h; p.write_text(''.join(rows),newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); i,=[i for i,x in enumerate(rows) if x.startswith('Current checkpoint (2026-11-24):')]; rows[i]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
c.pipeline(R,'docs: bind integrated history and query gates to real regression scope',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD'); p=A/'current-v7.json'; v=json.loads(p.read_text()); assert v['p5_root_head']==H
v.update(p5_root_head=head,p5_history_delivery_static=dict(head=H,exit=0,B=count,A=paths_a,archive_sha256=archive['sha256'],frozen_removed=True),p5_history_delivery_review=dict(head=H,sha256=digest,status='CLOSED0_SOURCE_REVIEW_ONLY'),p5_history_delivery_runs=dict(head=H,state='CLAIMED_NOT_STARTED',labels=['DIAG-P5-HD-cf152a-'+s for s in ('NEW4','B','NB')]),updated_utc=datetime.now(timezone.utc).isoformat()); v['p5_history_delivery_union']['independent_review']='CLOSED0_SOURCE_REVIEW_ONLY'; p.write_text(json.dumps(v,indent=2)+'\n')
for name in (Path(__file__).name,'configure_causal_observer_runs_20261125.py','prepare_causal_observer_runs_20261125.py','publish_current_p5_state_20261125.py'):
    (C/'.cache/p5-closure-20261123'/name).write_bytes((R/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps(dict(head=head,source=H,B=count,A=len(paths_a),review_sha256=digest,phase_acceptance=False)))

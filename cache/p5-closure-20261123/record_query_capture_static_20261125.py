from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
H='59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99'

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path); value=importlib.util.module_from_spec(spec); spec.loader.exec_module(value); return value

g=module('pair_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('pair_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-PAIR-59a039'; pg=json.loads((area/'result.json').read_text()); archive=json.loads((area/'archive.json').read_text())
assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text(); count=int(re.search(r'leg B on the (\d+) affected paths:',stdout)[1]); paths_a=json.loads(re.search(r'PREGATE-LEG-A (\[[^\n]*\])',stdout)[1]); assert count==38 and len(paths_a)==6
raw=(R/'.cache/p5-closure-20261123/review/p5-financial-8314.json').read_bytes(); review=json.loads(raw); digest=hashlib.sha256(raw).hexdigest()
assert review['head']==H and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and review['combined_source_review_complete'] and not review['findings']
preview=json.loads((A/'merge-preview-59a039/result.json').read_text()); assert preview['head']==H and preview['exit']==1 and len(preview['paths'])==3 and len(preview['non_docs_changes'])==7
sync_path=A/'sync-observed-capture-claim-20261125/progress.json'; sync=json.loads(sync_path.read_text())
msg=('Current59a039a5 combined causal QUERY/checkpoint join and canceled own-DATA recapture removal: actual full frozen static GREEN0/38B/A6/archive'+archive['sha256']+', owned frozen removed; SAME independent combined source review CLOSED0/'+digest+'. Actual source review includes observerccbb and three-source repair, with genuine changed producer/runtime and final phase acceptance still OPEN. No test rewrite, donor fence, authority cache, deadline lift or runtime pass. ROOT RUN CLAIM DIAG-P5-PAIR-59a039-NEW4/B/NB: PFS changed a reached primary-observation input, so fresh four original controls plus actual original Fill x86/test3 are justified. Frozen original source/receipts and measured Docker capacity; native P5test3 only. Required broader prior/current scopes and all18 remain OPEN. Read-only merge preview against maine783 found three documentation conflicts (HANDOFF/ledger/answers), plus seven unconflicted public-recorder/history files from main; source not merged. Resolve/preserve those before final qualifying merged-tree train; current directed debugging is not phase certification. Root sync watcher91159 continues actual normal lock-only retries, no override/deployment. Original CRLF author patch refusal preserved; exact pinned LF diff and Git apply-check passed before adoption.')
replacements={
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current59a full frozen static38B/A6 and SAME combined source C0 GREEN; actual changed diagnostics claimed. Three doc conflicts/seven main public-data updates must integrate before final qualifying train. All18OPEN.\n',
'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Prior526 NEW4 boundedGREEN4 retained source-bound. Current PFS recapture change reaches original primary controls, so fresh NEW4 claimed; no current runtime credit.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Current59a static38B/A6/SAME combined source C0 GREEN; actual changed NEW4/Fill x86/test3 claimed. Prior failures retained; main-doc/public-data integration and all18/final train OPEN. |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Combined causal QUERY/evidence join and canceled PFS DATA recapture static/source C0 GREEN. Actual original Fill x86/native test3 next, real5s6s held. |\n',
}
p=R/'docs/HANDOFF.md'; raw_handoff=p.read_bytes(); rows=raw_handoff.decode('utf-8').splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]; rows[index]=replacement
assert p.read_bytes()==raw_handoff; p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); index,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]; rows[index]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
c.pipeline(R,'docs: bind causal join source gates and genuine regression claim',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD'); p=A/'current-v7.json'; value=json.loads(p.read_text()); assert value['p5_root_head']==H
value.update(p5_root_head=head,p5_query_capture_static=dict(head=H,exit=0,B=count,A=paths_a,archive_sha256=archive['sha256'],frozen_removed=True),p5_query_capture_review=dict(head=H,sha256=digest,status='CLOSED0_SOURCE_REVIEW_ONLY'),p5_query_capture_runs=dict(head=H,state='CLAIMED_NOT_STARTED',labels=['DIAG-P5-PAIR-59a039-'+s for s in ('NEW4','B','NB')]),p5_result_sync=dict(session=91159,progress_path=str(sync_path),snapshot=sync,full_alignment_or_deployment=False),p5_merge_preview=preview,updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_query_capture_union']['independent_review']='CLOSED0_SOURCE_REVIEW_ONLY'; p.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123'/Path(__file__).name).write_bytes(Path(__file__).read_bytes()); print(json.dumps(dict(head=head,source=H,B=count,A=len(paths_a),review_sha256=digest,phase_acceptance=False)))

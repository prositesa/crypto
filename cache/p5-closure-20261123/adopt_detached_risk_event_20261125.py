from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
BASE='16306fc69b19a43222b1784994d81c602e12b785';BEFORE='f2039da7d7b0a8cea72fb5381145f390d9c497d2'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
def sha(raw):return hashlib.sha256(raw).hexdigest()
g=module('detached_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=module('detached_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',BASE,BEFORE,'--','.',':(exclude)docs/**')
core=R/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/risk-event-body-job-20261125';target='src/trader/store/repos/paper_risk.py'
assert sha((core/'final-delivery.json').read_bytes())=='61a2d2178c16b0895633bfed8f55c84ff594f1e5dd5254cf742a039bda2a384e'
old=(R/target).read_bytes();raw=(core/'paper_risk.candidate.py').read_bytes();patch=core/'event-body.patch'
assert sha(old)=='e1f222703e078552c7ad8d79cf71cbd02be60f24d60096beeec0052a4c833335'
assert sha(raw)=='e10e0285b9122282260996b523e88968f11de28bfdb7e1f8a58291a823ede930' and sha(patch.read_bytes())=='1a677be3e81d0d5d2212d2d048b6c56bb325806552ac47946f2e064017064ba2'
assert old==g.runner(['git','-C',str(R),'show',BASE+':'+target]).stdout
def defs(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
a,b=defs(ast.parse(old)),defs(ast.parse(raw));assert [name for name in a if ast.dump(a[name])!=ast.dump(b[name])]==['PaperRiskEvent']
ma,mb=defs(a['PaperRiskEvent']),defs(b['PaperRiskEvent']);assert [name for name in ma if ast.dump(ma[name])!=ast.dump(mb[name])]==['from_bytes']
assert [ast.dump(n) for n in ma['from_bytes'].body]==[ast.dump(n) for n in b['_paper_risk_event_from_bytes_full'].body]
g.runner(['git','-C',str(R),'apply','--check',str(patch)])
out=A/'detached-risk-event-20261125';out.mkdir(exist_ok=False)
packet=json.loads((core/'final-delivery.json').read_text())
for name,row in packet['files'].items():
    source=Path(row['path']).resolve(strict=True);relative=source.relative_to(core.resolve());data=source.read_bytes();assert sha(data)==row['sha256']
    dest=out/'supporting-packet'/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
(out/'supporting-packet/final-delivery.json').write_bytes((core/'final-delivery.json').read_bytes())
sync=json.loads((A/'sync-lock-auto-continue-20261125/progress.json').read_text());assert sync['state']=='COMPLETE' and sync['exit']==0 and sync['attempt']==10
row={'path':target,'base_sha256':sha(old),'sha256':sha(raw),'patch_sha256':sha(patch.read_bytes())}
ack={'base':BASE,'before':BEFORE,'paths':[row],'source_ACK':'P5-DETACHED-RISK-EVENT-20261125','root_claim':'Root01a20925/NAJI','phase_acceptance':False,'runtime_after_actual_static_and_source_review_only':True,'independent_review':'PENDING_ACTUAL_SOURCE'}
(out/'source-ack-before-write.json').write_text(json.dumps(ack,indent=2)+'\n');(out/'before.py').write_bytes(old);(out/'candidate.py').write_bytes(raw);(out/'event-body.patch').write_bytes(patch.read_bytes())
(R/target).write_bytes(raw);g.runner(['git','-C',str(R),'apply','--reverse','--check',str(patch)])
message=('ROOT SOURCE ACK P5-DETACHED-RISK-EVENT-20261125: exact Coree10e/patch1a677b adopted over163, only paper_risk.py changes. Existing once_by_bytes_detached validates each distinct exact body once per real owned job and returns model_copy(deep=True) EVERY scoped return; mutable effects/fields-set remain independent. Original strict/canonical full parser body unchanged in generic helper; normal subclass calls use original full parser, never refusal/class authentication. All real DB reads/current/parent/FULL/foreign-write/rollback/clock/money/5s6s/budget checks remain outside memo. Source proves at least one actual default-head origin duplicate (initial observation then same no-break scan), NOT19all-same or exact savings; all validators/callees are supplied DATA only. Author strict shadow statics preparation only. ONE actual full frozen PG +SAME actual source C0 pending before changed x86/native and relevant NEW4. Prior163 NEW4GREEN4/archive30e9c295 retained source-bound; prior protection x86/native RED and incomplete load remain. Automatic normal sync SUCCESS attempt10 at03:46:03UTC; original report/refused deletions/drift preserved, no broad cleanliness/deployment claim. All18/broader42B/10B/earlierA/fullLinux/native/hardening/mutations/finalreview/merge/release/deploy OPEN.')
for file,prefixes in (('docs/HANDOFF.md',('- **Current P5 source:**','| Phase5 full closure |','| P5-FILL-PROTECTION-20261124 |','| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |')),('docs/evidence/phase-5/report.md',('Current checkpoint (2026-11-24):',))):
    path=R/file;lines=path.read_text().splitlines(keepends=True)
    for prefix in prefixes:
        index,=[i for i,line in enumerate(lines) if line.startswith(prefix)];lines[index]=prefix+(' Root Codex01a20925 / NAJI | '+message+' |\n' if prefix.startswith('|') else ' '+message+'\n')
    lines=[line for line in lines if not line.startswith('| P5-SYNC-AUTO-CONTINUE-20261125 |')]
    path.write_text(''.join(lines),newline='\n')
path=R/'docs/spec/mistakes-ledger.md';path.write_text(path.read_text()+'\n\n### 2026-11-25 — Detach parsed values with ordinary mutable fields\n\nThe default-head protection origin reads and strictly parses its observation event, then scans the same included row again within the owned job. Reuse only exact supplied bytes, preserving the original strict full parser and every real outside check. PaperRiskEvent is frozen but its declared empty effects dict and fields-set are mutable: use the existing detached helper with model_copy(deep=True) on every scoped return, not a shared model. Preserve ordinary cls/Self full decoding for subclasses without authentication/refusal or donor tests. One source-proven duplicate does not mean19identical inputs or a measured speedup.\n',newline='\n')
files=[target,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'];assert set(g.git(R,'diff','--name-only').splitlines())==set(files)
c.pipeline(R,'fix: reuse strictly parsed event data with detached returns',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD');ack.update(head=head,clean=not bool(g.git(R,'status','--porcelain')));(out/'source-proof.json').write_text(json.dumps(ack,indent=2)+'\n')
path=A/'current-v7.json';value=json.loads(path.read_text());value.update(p5_root_head=head,p5_current_root_code_head=head,p5_detached_risk_event_union=ack,p5_live_runtime_jobs=0,updated_utc=datetime.now(timezone.utc).isoformat(),next='Actual full frozen PG +SAME actual source C0 for detached event parse; changed original diagnostics. Auto normal sync completed attempt10, no duplicate watcher. All18open.');value['p5_sync_auto_continue'].update(state='COMPLETE',exit=0,attempts=10);path.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/adopt_detached_risk_event_20261125.py').write_bytes(Path(__file__).read_bytes());print(json.dumps({'head':head,'base':BASE,'sync_complete_attempt':10,'phase_acceptance':False}))

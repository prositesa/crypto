from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
BASE='23badcc74eb361c8c6d1c1d0af2a662e5a44bc01'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path)
    o=importlib.util.module_from_spec(s)
    s.loader.exec_module(o)
    return o
g=mod('local_green_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=mod('local_green_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
D=A/'writer-cost-baseline/DIAG-P5-PAPER-LOCAL-23badc-B'
assert json.loads((D/'cleanup.json').read_text())['removed']
archive=json.loads((D/'archive.json').read_text())
assert archive['sha256']=='c4bf1a3d46743b21a0f16f34201a7945d4f720285e0e4b405e1049a89a90772d'
review=C/'.cache/p5-closure-20261123/review/p5-financial-23badc.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='f284a2cf2cafe44dd288b93eaf74d1ea4fb6cf69a95d71db169dae9486ae0fd5'
assert json.loads(review.read_text())['findings']==[]
P=A/'integrated-p5-current/PG-P5-PAPER-LOCAL-23badc'
assert json.loads((P/'result.json').read_text())['exit']==0
timing=json.loads((D/'terminal-timing.json').read_text())
assert timing['receipt_exit']==0 and timing['pytest_reported_seconds']==19.95
status='Actual PAPER-local code23 fullPG GREEN B9/A0/archivee95f56ae and SAME integrated source C0/f284a2cf are complete. The new genuine service/Store/evaluate causal control passed1 on Linux x86 in19.95s (runner22.2), clean23/archivec4bf1a3d/owned Docker+freeze cleanup; it proves local facts are derived, missing AI still rejects approval and LIVE lock remains unknown, then actual close refuses the original port. This diagnostic is not tool-selected B9 or whole-phase acceptance. Original five positive assertions stay byte-held while Core implements actual Runtime/canary/account/journal health through explicit deterministic policy-only external seams; existing kernel/install/vendor/SafeBox/whole-native obligations stay. Qualifying invalidation B33 continues on clean frozen c1af (no terminal result yet). Latest native guard-innerc577(productc1af) remains RED97.19/ae64e0e; SYSTEM RECORDED is not adapter success, first economic revoked/stageexpiry is unresolved and zero complete SSH-load samples mean load UNKNOWN. Root assigns Static CACHE-only same Fill diagnostic fixture to measure actual outcome enums/first caller frames, native fixed /proc metadata and bounded Guard/worker CPU profiles before any further latency repair; original product/test subjects/5s/6s stay unchanged, NOT_ISOLATED and no qualifying credit. All18 phase exits/hardening/mutations/whole V/final source train/verifiedmerge/release/officialdeploy OPEN.'
def replace(path,prefix,text):
    raw=path.read_text(encoding='utf-8')
    rows=raw.splitlines(keepends=True)
    i,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[i]=text+'\n'
    assert path.read_text(encoding='utf-8')==raw
    path.write_text(''.join(rows),encoding='utf-8',newline='\n')
replace(R/'docs/HANDOFF.md','- **Current P5 source:**','- **Current P5 source:** '+status)
replace(R/'docs/evidence/phase-5/report.md','Current checkpoint (','Current checkpoint (2026-11-25): '+status)
replace(R/'docs/HANDOFF.md','| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | Actual PAPER-local current fullPG and source C0 GREEN; genuine local/AI_UNKNOWN/LIVE refusal control PASS1/19.95s/c4bf1a3d. Core positive-brain fixture and Static cost diagnostic authoring; invalidation B33 running. Original native5s and all18 full phase exits OPEN. |')
replace(R/'docs/HANDOFF.md','| P5-FILL-PROTECTION-20261124 |','| P5-FILL-PROTECTION-20261124 | Root coordinator; p5_static_closure_current diagnostic CACHE / Codex01a20925 / win-naji | Native guard-inner c577/productc1af RED97.19/ae64e0e; no adapter-success or load claim. Sole CACHE Fill instrumentation lease at .cache/p5-guard-cost-current-20261125: bounded real outcome/caller/Guard+worker CPU/proc metadata; no product/subject/deadline changes. Root owns official tests/integration. |')
replace(R/'docs/HANDOFF.md','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root coordinator; p5_waveb_core / Codex01a20925 / win-naji | Local source2/newtest current23 fullPG/C0 GREEN and genuine AI_UNKNOWN/LIVE refusal causal PASS1/c4bf1a3d. Actual Runtime/account/canary/journal policy fixture authoring in leased execution/fullpath2 +optional new support only; original positives/OS/install gates remain. Full tool-selected B9/runtime acceptance still pending. |')
c.pipeline(R,'docs: record actual PAPER-local refusal control and current review',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD')
p=A/'current-v7.json'
v=json.loads(p.read_text())
assert v['p5_current_root_code_head']==BASE
v.update(p5_root_head=head,updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_current_source_review']={'status':'CLOSED0_SOURCE_REVIEW_ONLY','current_head':BASE,'path':str(review),'sha256':hashlib.sha256(review.read_bytes()).hexdigest(),'combined_source_review_complete':True,'phase_acceptance':False}
v['p5_current_paper_local_static']={'head':BASE,'scope':'FULL_STATIC_B9_A0_RUNTIME_PENDING','path':str(P),'archive_sha256':'e95f56ae047196c85d5dd727463e502650fe964b09fea39a354f57310ae444e0'}
v['p5_current_diagnostics'].update(all_terminal=True,paper_local_control={'head':BASE,'state':'TERMINAL_GREEN_DIAGNOSTIC','archive':archive,'pytest_seconds':19.95,'passed':1,'qualified':False,'owned_cleanup':True})
v['p5_carrier_pr'].update(head=head)
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
raw=memory.read_text(encoding='utf-8')
marker='P5-PAPER-LOCAL-OPERATING-VERIFIED-20261125'
assert marker not in raw
memory.write_text(raw+'\n\n- '+marker+': user PAPER-LOCAL-OPERATING-EVIDENCE-20261125 is in readme/RULES and main. Actual local engine/Store/reconciliation evidence does not assert real exchange permissions. Current23badc fullPG B9/A0 and SAME source C0/f284a2cf GREEN; genuine service local-facts +AI_UNKNOWN/noapproval +LIVE_lockNone +closedport control PASS1/19.95s/c4bf1a3d (diagnostic only). Actual external-brain Runtime/canary/account/journal service-policy fixture may use explicitly modeled external seams but proves no kernel/install/vendor availability; all real OS/fullphase gates stay. Original five positives, native5s protection and all18 phase exits remain OPEN. HANDOFF/current-v7 own exact source/evidence/next; no repeated GREEN or deadline extension.\n',encoding='utf-8',newline='\n')
print(json.dumps({'head':head,'code':BASE,'local_control_passed':1,'archive':archive['sha256'],'phase_acceptance':False}))

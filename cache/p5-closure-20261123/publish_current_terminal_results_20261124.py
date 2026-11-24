"""Publish exact terminal component evidence, never phase acceptance."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon=Path('C:/Users/NSDAA/CRYPTO')
coord=root/'.cache/market-data-recorder-20261124'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
guard=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py')
commit=module('c',canon/'_wf/codex-01a20b61/checked_commit.py')
assert guard.git(root,'rev-parse','HEAD')=='905abcc568d3c453d246d533acc8bfc4e333bc2e'
assert not guard.git(root,'status','--porcelain')
assert not guard.git(coord,'status','--porcelain')
guard.git(coord,'fetch','origin','main')
guard.git(coord,'merge','--ff-only','origin/main')
base=guard.git(coord,'rev-parse','HEAD')
source=(root/'docs/HANDOFF.md').read_text(encoding='utf-8')
prefix='- **P5-CURRENT-TERMINAL-RESULTS-AND-OBSERVER-REPAIR-20261124:'
note,=[line for line in source.splitlines() if line.startswith(prefix)]
path=coord/'docs/HANDOFF.md'
original=path.read_bytes()
text=original.decode('utf-8')
assert prefix not in text
text=text.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+note+' Source successor905abcc568d3c453d246d533acc8bfc4e333bc2e is clean/pushed; official delta static and SAME review are in progress, no runtime dispatched.\n\n',1)
keys=['P5-H3-NONCONSTRUCTOR-SCANNER-20261124','P5-FILL-PROTECTION-20261124','P5-BOUNDED-P6-PREREQUISITES-19-20261124','P5-PUBLIC-CLOSURE-V3-20261124']
replacements={key:next(line for line in source.splitlines() if line.startswith('| '+key+' |')) for key in keys}
replacements['Phase5 full closure']='| Phase5 full closure | Root Codex01a20925 / win-naji | Assembled2a44/f3ce fullstaticGREEN66B65A/3ca0, testdeltaGREEN/1eef, SAME source reviewC0f3/4b07; publicF3/F4 closed. H3 bounded current-context B180+A180 GREEN/b6f9+f96e/ownedcleanup. Currentprotection diagnostic RED/b332: actualwrite INDETERMINATE committed_reply_lost then cover-or-flat debt; separate observerJSONhandle bug repaired905a/static+reviewpending. No activeRootruntime. Normalstop/emergency/FULLmoney/fullaffected/native/container/hardening/mutations/all18/merge/release/deploy OPEN. |'
lines=text.splitlines(keepends=True)
for key,value in replacements.items():
    ids=[i for i,line in enumerate(lines) if line.startswith('| '+key+' |')]
    assert len(ids)==1,(key,ids)
    lines[ids[0]]=value+'\n'
current,=[line for line in source.splitlines() if line.startswith('- **Current P5 source:**')]
ids=[i for i,line in enumerate(lines) if line.startswith('- **Current P5 source:**')]
assert len(ids)==1
lines[ids[0]]=current+'\n'
assert path.read_bytes()==original
path.write_text(''.join(lines),encoding='utf-8',newline='\n')
report=coord/'docs/evidence/phase-5/report.md'
new_checkpoint,=[line for line in (root/'docs/evidence/phase-5/report.md').read_text(encoding='utf-8').splitlines() if line.startswith('Current checkpoint (2026-11-24):')]
report_text=report.read_text(encoding='utf-8').splitlines(keepends=True)
ids=[i for i,line in enumerate(report_text) if line.startswith('Current checkpoint (2026-11-24):')]
assert len(ids)==1
report_text[ids[0]]=new_checkpoint+'\n'
report.write_text(''.join(report_text),encoding='utf-8',newline='\n')
commit.pipeline(coord,'docs: share current H3 passes and actual protection failure',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:main',guard.runner,expected_head=base)
head=guard.git(coord,'rev-parse','HEAD')
assert guard.git(coord,'rev-parse','origin/main')==head
state_path=canon/'.cache/integration/p5-continuity-20261124/current-v7.json'
state=json.loads(state_path.read_text(encoding='utf-8'))
state.update(p5_root_head='905abcc568d3c453d246d533acc8bfc4e333bc2e',main_pointer_head=head,
    p5_financial_review='SAME integrated f3ce CLOSED0/SHA4b07e8ee;905a observer-only extension pending',
    p5_bounded_prerequisites='18exact590+publicR3f501/private950+public17 closure; actual integrated fullstatic0/C0 closes source F3F4; fullruntime stillOPEN',
    p5_public_closure='Ordinaryunion4a92/source0ae; full integrated2a44 staticGREEN66B65A and SAMEf3ceC0; runtime/native/phaseOPEN',
    p5_h3_scanner='COMPONENT_GREEN_B180_A180 on5cec/current-product-equivalent; archivesb6f98f7e/f96e79bb; unchanged/ownedcleanup; no wholeH3native/mutation/phasecredit',
    p5_last_actual_diagnostic='f3ce original consumer RED31.7s, realPROTECT_STOPwrite INDETERMINATE committed_reply_lost/verifiedcover-or-flatowed; finalobserverJSONRetainedJoberror; archiveb33221f3/clean/ownedcleanup',
    p5_current_block='Measured original cover-or-flat debt after indeterminate write; Workassociation/cause/CPU/WritercostUNKNOWN. Observeronly905a repair/static+reviewpending, ONEchangedboundeddiagnosticnext. All18/fullgatesOPEN',
    p5_next_source='905a test-only observer repair, no product edit/timeout/TTL change',
    p5_integrated_full_static='2a44 fullstaticGREEN0/66B65A/archive3ca0;f3ce deltaGREEN0/B1/Aempty/1eef;905a changedtestdelta pending',
    root_active_diagnostic={'label':'DIAG-P5-TX2-CURRENT-f3ce3f-B','head':'f3ce3f5745ca217412a2c58c6e9a9eb92570ee2e','terminal':True,'exit':1,'archive':'b33221f3d687dd234f0bb3ccd16c82f3eaf2e71502ec05e96ad23965825830cc','owned_frozen_removed':True,'owned_containers_absent':True},
    last_normal_sync='70501 TERMINAL LOCK_HELD; no bypass',
    next='905a official static+SAME review then one bounded current consumer; fix only measured real cause; full current gates/review/merge/release/deploy/all18 remainOPEN',
    updated_utc=datetime.now(timezone.utc).isoformat(),phase_acceptance=False)
state_path.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
text=memory.read_text(encoding='utf-8')
marker='- Strict typed projections and partial-file leases (2026-11-24):'
assert marker not in text
text+='\n\n'+marker+' Pydantic model_dump recursively converts nested dataclass values; strict Python reconstruction must keep actual typed DATA with dict(model), while JSON wire output remains JSON mode. A whole-file SHA manifest does not authorize private unrelated suffixes: apply the actual owner-released public region and byte-hold private Brain source before writes. A terminal native diagnostic can have no Gate summary when Gate._single returns INFRA/no-result; preserve the original receipt/raw logs and archive via official cleanup without fabricating a qualifying summary. Callback-only live job handles must be removed from the final diagnostic JSON; default=str would conceal missing evidence. Current outcomes and phase status belong in HANDOFF.\n'
memory.write_text(text,encoding='utf-8',newline='\n')
for name in ('record_current_results_and_observer_fix_20261124.py','publish_current_terminal_results_20261124.py','pregate_observer_905abc_20261124.py'):
    (canon/'.cache/p5-closure-20261123'/name).write_bytes((root/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'main_pointer':head,'base':base,'phase_acceptance':False}))

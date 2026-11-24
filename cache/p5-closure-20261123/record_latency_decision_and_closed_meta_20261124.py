"""Record the user's latency decision and verify an existing owner-closed tool."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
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
assert guard.git(root,'rev-parse','HEAD')=='24c78a38a6f2486b51ac916f05a9d39ad2fb6ff4'
assert not guard.git(root,'status','--porcelain')
pins={'_wf/claude-85437152/pregate.py':'15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc',
      '_wf/claude-85437152/strict_projection_guard.py':'88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210',
      '.cache/integration/p6-pregate-hook-installation-01a20b61/v2-header-fix/independent-review.json':'0ab4cb0faa9d2c6c44dd859f9efd08ce573e5f67af71c615541e56c3370e6681',
      '.cache/integration/p6-pregate-hook-installation-01a20b61/v2-header-fix/TOOL-DELIVERY.json':'f298104b689c6e4f48c276d85d3f326e0af1ecfde05cad8e772eba638a35ceb0'}
for name,digest in pins.items():
    assert hashlib.sha256((canon/name).read_bytes()).hexdigest()==digest,name
delivery=json.loads((canon/'.cache/integration/p6-pregate-hook-installation-01a20b61/v2-header-fix/TOOL-DELIVERY.json').read_text(encoding='utf-8'))
assert delivery['status']=='ACTUAL_TOOL_SOURCE_CLOSED0_READY_FOR_EXISTING_QUALIFYING_WORKFLOW'
decision=('> Decision PROTECTION-CAUSE-BEFORE-DEADLINE-20261124. User asked whether increasing the protection deadline would solve the current Phase5 failure. Codex recommended measuring and fixing the latency first while retaining the current five-second protection horizon, since a longer horizon permits a position to remain without verified protection longer and does not prove the cause fixed. User approved: «اوك اللي تشوفه صح سويه». Continue the measured Writer/body investigation and repair, then prove protection within the current horizon. No deadline extension was selected; this is not a waiver of money, durable-write, race, freshness, native, mutation or phase acceptance gates.')
note=('- **P5-PROTECTION-CAUSE-BEFORE-DEADLINE-20261124 / USER DECISION:** User approved Codex recommendation to measure/fix the latency first and prove protection under current5s; decision recorded in readme-answers. No productdeadline changed. Core sole boundedtestcostspan writer; Rootdocs only until release.\n\n'
      '- **P5-STRICT-PROJECTION-META-GUARD-ACTUAL-CLOSED-20261124:** Root read existing P6 owner return and byte-verified actual sharedpregate15fdb433/module88a439 plus SAME installedreviewC00ab4 and TOOL-DELIVERYf298. Actual integration27+historicalpolicy13+realGit headercausal1 GREEN; exactmodule63/P5review5fe reused, no repeats. Original installedec2/269RED remains preserved; owner fixed actual diff-header/content collision. Workflow archive27fe83391809a7d2663ca462c06dbb76ae4a48dfcf6dce5c786ecfc709e064cd. Repeated strict-Python projection META guard is SOURCE-CLOSED/actualhook ready; obsolete awaiting-hook task removed. Sharedtool stays P6-owned/Rootunedited. This supplies no product runtime/native/phase acceptance.\n\n')

def update(repo):
    path=repo/'docs/spec/readme-answers.md'
    raw=path.read_bytes()
    text=raw.decode('utf-8')
    assert 'Decision PROTECTION-CAUSE-BEFORE-DEADLINE-20261124.' not in text
    assert path.read_bytes()==raw
    path.write_text(text+'\n\n'+decision+'\n',encoding='utf-8',newline='\n')
    path=repo/'docs/HANDOFF.md'
    raw=path.read_bytes()
    text=raw.decode('utf-8')
    assert '**P5-PROTECTION-CAUSE-BEFORE-DEADLINE-20261124 /' not in text
    text=text.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+note,1)
    text=text.replace('Sharedpregate remains P6-owned and unedited byRoot; actual hook/control/toolreview remainsOPEN.','Sharedpregate remains P6-owned and unedited byRoot; actual installed15fdb/88a hook/control/SAMEtoolreview C00ab4 is now SOURCE-CLOSED (deliveryf298/archive27fe).',1)
    lines=text.splitlines(keepends=True)
    ids=[i for i,line in enumerate(lines) if line.startswith('| STRICT-PYTHON-PROJECTION-META-GUARD-20261124 |')]
    assert len(ids)==1
    del lines[ids[0]]
    assert path.read_bytes()==raw
    path.write_text(''.join(lines),encoding='utf-8',newline='\n')

update(root)
commit.pipeline(root,'docs: record latency decision and actual projection guard closure',['docs/HANDOFF.md','docs/spec/readme-answers.md'],'HEAD:claude/p5-path-merge',guard.runner,expected_head='24c78a38a6f2486b51ac916f05a9d39ad2fb6ff4')
root_head=guard.git(root,'rev-parse','HEAD')
assert not guard.git(coord,'status','--porcelain')
guard.git(coord,'fetch','origin','main')
guard.git(coord,'merge','--ff-only','origin/main')
base=guard.git(coord,'rev-parse','HEAD')
update(coord)
commit.pipeline(coord,'docs: share approved protection latency approach and closed META guard',['docs/HANDOFF.md','docs/spec/readme-answers.md'],'HEAD:main',guard.runner,expected_head=base)
main_head=guard.git(coord,'rev-parse','HEAD')
p=canon/'.cache/integration/p5-continuity-20261124/current-v7.json'
state=json.loads(p.read_text(encoding='utf-8'))
state.update(p5_root_head=root_head,main_pointer_head=main_head,
    p5_projection_guard='ACTUAL_SOURCE_CLOSED:15fdb/88a/C00ab4/deliveryf298/archive27fe; integration27+policy13+Githeadercausal1GREEN+module63reused. SharedP6owner/Rootunedited, no phasecredit.',
    user_protection_deadline_decision='PROTECTION-CAUSE-BEFORE-DEADLINE-20261124: approved measured latency repair first/current5s; no extension selected',
    updated_utc=datetime.now(timezone.utc).isoformat(),phase_acceptance=False)
p.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
(canon/'.cache/p5-closure-20261123/record_latency_decision_and_closed_meta_20261124.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'root_head':root_head,'main_pointer':main_head,'projection_meta':'ACTUAL_SOURCE_CLOSED','phase_acceptance':False}))

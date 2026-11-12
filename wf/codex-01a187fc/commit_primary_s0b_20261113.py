from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
T=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/s0b-replay-index-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b):return hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()=='82e4e452c0fcd334b435843b284f22134931ba31'
assert not git('diff','--cached','--name-only')
packet=json.loads((T/'FROZEN_CACHE_CANDIDATE_R2.json').read_text(encoding='utf-8'))
assert sha((T/'FROZEN_CACHE_CANDIDATE_R2.json').read_bytes())=='b5e541ab9ec5124501e3d501e2e28043dbdae75ddd156b11bcc8be43e5b4872b'
for source in packet['source']:assert sha((W/source['path']).read_bytes())==source['sha256'],source['path']
lesson=json.loads((T/'TEST_ORACLE_SAME_FIX_LESSON.json').read_text(encoding='utf-8'))
paths=[W/'docs/HANDOFF.md',W/'AGENTS.md',W/'docs/spec/mistakes-ledger.md']
raw={p:p.read_bytes() for p in paths};txt={p:raw[p].decode('utf-8').replace('\r\n','\n') for p in paths}
h,a,l=paths;stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT/CLAUDE: S0b SOURCE integrated into SAME PRIMARY82e under Root ownership: exact reviewed R2 packetb5e541ab, patch6dcd, productbf38/ef61 and testea7. Physical inverse2a77e922 proves exact reviewed3. Original COMPLETE scan and replay bodies remain; atomic prefix index covers strictly earlier replay rows with UNTRUSTED/reset on failure. No original function moved/renamed/split, so structural-move H prerequisite does not block this additive patch; existing baseline H is reused (H-A4237 now RED/CLEAN, H-B pending). Reviewse7a/3e9 and static evidence retained; all5 runtime UNRUN, no full acceptance. Same-fix oracle pagination rule/ledger added. NEXT current default staticPG, first changed/new/affected Linux checks; Q2 historical extraction still waits H disposition; R6 completion/query/boot/lending remain OPEN.'
anchor='## Now (current entries only)\n';assert txt[h].count(anchor)==1;txt[h]=txt[h].replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| Phase 5 full closure |';row=next(x for x in txt[h].splitlines() if x.startswith(prefix))
txt[h]=txt[h].replace(row,'| Phase 5 full closure | Root01a187fc / win-naji | OPEN. PRIMARY source now includes reviewed atomic S0b replay prefix index3files after82e, original COMPLETE rules held. Runtime5 UNRUN; prior native5/39/20 reused. H-A4237 RED/CLEAN; H-B pending. | Current affected qualification and measured cold-import repair; real R6 completion/query/preS9/default flow/additions, integrated review/merges/deploy/final acceptance. |',1)
rule='- '+lesson['agents_text'];assert rule not in txt[a]
marker='## 5. Before you stop (or when a usage limit is near)';assert txt[a].count(marker)==1
txt[a]=txt[a].replace(marker,rule+'\n\n'+marker,1)
sep='|---|---|---|---|---|---|---|';assert sep in txt[l]
row='| 2026-11-12 | Root/S9 source review | S0b test oracle exceeded original read batch cap; first repair incorrectly assumed contiguous sequence IDs | Source review before any runtime | Existing API cursor/exhaustion semantics were not retained | '+lesson['ledger_text']+' | s0b-replay-index-v1/FROZEN_CACHE_CANDIDATE_R2.json b5e541ab; review3e9e4b65 |'
txt[l]=txt[l].replace(sep,sep+'\n'+row,1)
for p in paths:
    assert p.read_bytes()==raw[p];p.write_bytes(txt[p].encode('utf-8'))
names=[s['path'] for s in packet['source']]+['docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md']
git('diff','--check','--',*names);git('add','--',*names)
assert set(git('diff','--cached','--name-only').decode().splitlines())==set(names)
git('commit','-m','Index native primary effects atomically during replay')
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
git('push','origin','claude/p5-primary-receiver');assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
result={'utc':stamp,'head':head,'tree':tree,'parent':'82e4e452c0fcd334b435843b284f22134931ba31','source_packet_sha256':'b5e541ab9ec5124501e3d501e2e28043dbdae75ddd156b11bcc8be43e5b4872b','qualification':'REVIEWED_SOURCE_ONLY; 5_CASES_UNRUN; CURRENT_PG_PENDING'}
(T/'ACTUAL_SOURCE_COMMIT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))

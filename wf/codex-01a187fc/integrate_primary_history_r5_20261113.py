from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/q2-checkpoint-completion-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b):return hashlib.sha256(b).hexdigest()
base=git('rev-parse','HEAD').decode().strip();assert base=='2fc0bfe05a221327ea49d705657b144997c86464'
assert not git('diff','--name-only','--','.',':(exclude)deploy/router/bootstrap.toml')
assert not git('diff','--cached','--name-only')
f=Q/'FROZEN_HISTORICAL_R5.json';assert sha(f.read_bytes())=='03893b7ee6642af7ecb31d96f4a0ef8cc7cebcc6dc465a7ca05501da9c8f10f0'
v=json.loads(f.read_text(encoding='utf-8'));patch=Path(v['patch_path']);assert sha(patch.read_bytes())==v['patch_sha256']
git('apply','--check',str(patch));git('apply',str(patch))
pins={'src/trader/store/repos/paper_protection.py':v['source_sha256'],'tests/unit/store/test_paper_protection_history.py':v['test_sha256']}
for name,pin in pins.items():assert sha((W/name).read_bytes())==pin,name
paths=[W/'docs/HANDOFF.md',W/'AGENTS.md',W/'docs/spec/mistakes-ledger.md'];raw={p:p.read_bytes() for p in paths};txt={p:raw[p].decode('utf-8').replace('\r\n','\n') for p in paths};h,a,l=paths
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT/CLAUDE: HistoricalR5 actual source applied on SAME PRIMARY2fc AFTER original H-A/B both completed RED/CLEAN (4237c5c6/b7f16006), not rerun. Exact reviewed patch388060c9/source0048efd0/test7717300a, independentfd2369de and static2 reused. Historical original publication/Saved/plan/fill provenance separated from pending-only acquisition; continued checkpoint/SYSTEM checks survive genuine future completion without removing current debt nomination or later-head coverage requirements. All7 new controls UNRUN, genuine completed-debt/later-head V2/callback positives OPEN. Existing H3scope/H5CF02/SI5 failures are explicit SAME-PRIMARY remediation debt, not accepted. Same-fix rule/ledger included. NEXT exact current qualification plus actual callback/query/runtime implementation, full5/6 OPEN.'
anchor='## Now (current entries only)\n';assert txt[h].count(anchor)==1;txt[h]=txt[h].replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| Phase 5 full closure |';row=next(x for x in txt[h].splitlines() if x.startswith(prefix));txt[h]=txt[h].replace(row,'| Phase 5 full closure | Root01a187fc / win-naji | OPEN. Reviewed retirement/Source shim/S0b/historyR5 now integrated as source; S0b frozenPG on2fc running, new5+7 runtime UNRUN. Existing native5/39/20 reused. Original H-A/B RED/CLEAN recorded before history extraction, failed cases remain repair debt. | Measured cold-import/scope/mutation repairs, actual callback/QUERY/preS9/default composition and full gates/review/merges/deploy/acceptance. |',1)
rule='- '+json.loads((Q/'HISTORICAL_R5_SAME_FIX_LESSON.json').read_text(encoding='utf-8'))['text'];assert rule not in txt[a]
marker='## 5. Before you stop (or when a usage limit is near)';assert txt[a].count(marker)==1;txt[a]=txt[a].replace(marker,rule+'\n\n'+marker,1)
sep='|---|---|---|---|---|---|---|';assert sep in txt[l]
row='| 2026-11-12 | Root/S9 historical review | Continuing historical checkpoint validation reused outstanding-debt admission | A completed obligation would disappear from pending lookup | Provenance and admission had one helper | Historical immutable publication/Saved/plan/fill derivation now separate; new acquisition and completion still require genuine pending debt; later-head coverage remains explicit debt | historicalR5 source0048efd0/reviewfd2369de, seven tests UNRUN |'
txt[l]=txt[l].replace(sep,sep+'\n'+row,1)
for p in paths:assert p.read_bytes()==raw[p];p.write_bytes(txt[p].encode('utf-8'))
names=[*pins,'docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md'];git('diff','--check','--',*names);git('add','--',*names)
assert set(git('diff','--cached','--name-only').decode().splitlines())==set(names)
git('commit','-m','Separate historical protection lineage from outstanding debt admission');head=git('rev-parse','HEAD').decode().strip();git('push','origin','claude/p5-primary-receiver');assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
proof={'utc':stamp,'base':base,'head':head,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'source_pins':pins,'runtime':'ALL7_UNRUN','review':'CLOSED0_SOURCE_ONLY_fd2369de','pre_move_baseline':'ORIGINAL_H_A_AND_B_TERMINAL_RED_RETAINED; NO_REPEAT'}
(Q/'ACTUAL_HISTORY_R5_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof))

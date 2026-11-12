from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';E=R/'.cache/claude-85437152/p5-primary-receiver/cold-import-cycle-2fc-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b):return hashlib.sha256(b).hexdigest()
base=git('rev-parse','HEAD').decode().strip();assert base=='ae45cd6304af7fd7306a4121575a6b27be7530ab'
assert not git('diff','--name-only','--','.',':(exclude)deploy/router/bootstrap.toml')
assert not git('diff','--cached','--name-only')
patch=E/'candidate-lf.patch';assert sha(patch.read_bytes())=='e6856574be58323763beaa047ea08ac5bb1b65f0a1ff761b264d60ee3b2cbb43'
git('apply','--check',str(patch));git('apply',str(patch))
source_names=['src/trader/sys/service/paper_plans.py','tests/unit/service/test_native_paper_protection.py']
for name in source_names:assert (W/name).read_bytes()==(E/'candidate'/name).read_bytes(),name
paths=[W/'docs/HANDOFF.md',W/'AGENTS.md',W/'docs/spec/mistakes-ledger.md'];raw={p:p.read_bytes() for p in paths};txt={p:raw[p].decode('utf-8').replace('\r\n','\n') for p in paths};h,a,l=paths
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT/CLAUDE: Measured plans-first cold import cycle source repaired by exact candidatef754d8d2 on SAME PRIMARYae45: eager Source import is below original defining _ENGINE/_HUB/_MARKET/_original fences. No lazy permission, new grant, exception widening or function/class body changes; inverse734ea858 and source style2 retained. Added plans-first route to original cold subprocess declaration control; new route/runtime and impacted cold imports UNRUN. Root independent source review CLOSED0, source-only. Existing Source.__new__ allocation failure is separate; original diagnostic preparation remains at final_train_prepare, no claimed cure from import order. H3scope/H5CF02/SI5 and actual R6 runtime/full5/6 OPEN.'
anchor='## Now (current entries only)\n';assert txt[h].count(anchor)==1;txt[h]=txt[h].replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| Phase 5 full closure |';row=next(x for x in txt[h].splitlines() if x.startswith(prefix));txt[h]=txt[h].replace(row,'| Phase 5 full closure | Root01a187fc / win-naji | OPEN. PRIMARY reviewed retirement/Source shim/S0b/historyR5 plus measured cold-import source repair integrated. New runtime controls UNRUN; exact2fc S0b PG running. Prior native5/39/20 reused; original H-A/B RED retained. | First current failed/new/affected checks and actual R6 runtime/completion/QUERY/recovery/default flow, full gates/review/verified merges/deploy/acceptance. |',1)
rule='- When an eager defining-module completion consumes another module\'s original fences, establish those fences before the back-edge import. Verify every supported first-import route in a fresh interpreter; an already-imported pytest process cannot qualify cold startup. Keep function/class identities and fail-closed original checks intact.'
assert rule not in txt[a];marker='## 5. Before you stop (or when a usage limit is near)';assert txt[a].count(marker)==1;txt[a]=txt[a].replace(marker,rule+'\n\n'+marker,1)
transport_rule='- Write generated unified patches as explicit bytes with LF line endings and verify git apply --check against the actual target before release. Static source/style success does not qualify patch transport; preserve a rejected patch and its exact newline-only correction.'
assert transport_rule not in txt[a];txt[a]=txt[a].replace(marker,transport_rule+'\n\n'+marker,1)
sep='|---|---|---|---|---|---|---|';assert sep in txt[l]
row='| 2026-11-12 | Root / final_train_prepare | Eager financial Source completion imported protection records before Plan fences existed | Original1b8 focused Linux cold imports failed | Existing cold-route matrix omitted plans-first | Move only eager import after original fences, retain all function/class ASTs and add plans-first subprocess route; runtime pending | cold-import-cycle-2fc-v1 proof734ea858, patchf754d8d2 |'
txt[l]=txt[l].replace(sep,sep+'\n'+row,1)
transport_row='| 2026-11-12 | Root / candidate author | Candidate unified diff was CRLF against exact LF target files | Checked apply refused before any source effect | Text-mode newline translation in patch generator | Originalf754 retained, LF-only e685 apply-check passed on unchanged actual target; bytes/line-ending rule added | cold-import-cycle-2fc-v1 patch repair proofa5f0ad48 |'
txt[l]=txt[l].replace(sep,sep+'\n'+transport_row,1)
for p in paths:assert p.read_bytes()==raw[p];p.write_bytes(txt[p].encode('utf-8'))
names=source_names+['docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md'];git('diff','--check','--',*names);git('add','--',*names);assert set(git('diff','--cached','--name-only').decode().splitlines())==set(names)
git('commit','-m','Establish original plan fences before eager protection completion');head=git('rev-parse','HEAD').decode().strip();git('push','origin','claude/p5-primary-receiver');assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
proof={'utc':stamp,'base':base,'head':head,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'source':{n:sha((W/n).read_bytes()) for n in source_names},'root_review':'CLOSED0_SOURCE_ONLY','runtime':'UNRUN','allocator_failure':'SEPARATE_UNRESOLVED'}
(E/'ACTUAL_SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof))

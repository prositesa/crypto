from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/cold-import-cycle-2fc-v1/allocator-test-isolation-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b):return hashlib.sha256(b).hexdigest()
base=git('rev-parse','HEAD').decode().strip();assert base=='f7093c1bd71f4f2595c0d9f0440c21fef3afaa3b'
assert not git('diff','--name-only','--','.',':(exclude)deploy/router/bootstrap.toml')
assert not git('diff','--cached','--name-only')
name='tests/unit/service/test_native_paper_financial_source.py'
assert sha((W/name).read_bytes())=='b6fbfef980cc5f19e1e91a539e519f573b29b8b05bae3cfcf9baac6769f65a00'
patch=E/'candidate.patch';assert sha(patch.read_bytes())=='62af6139b560873908a4e8549466038c1fa185e639d619e83ef98ca70452cde7'
repair=json.loads((E/'STDERR_REPAIR.json').read_text(encoding='utf-8'));assert repair['whole_ast_inverse_exact_after_one_added_assert'] is True
git('apply','--check',str(patch));git('apply',str(patch))
assert sha((W/name).read_bytes())=='0a33c0c23b767a84bb2b63a5008560a9ab523ea9307fde110aac8c42cbca3719'
paths=[W/'docs/HANDOFF.md',W/'AGENTS.md',W/'docs/spec/mistakes-ledger.md'];raw={p:p.read_bytes() for p in paths};txt={p:raw[p].decode('utf-8').replace('\r\n','\n') for p in paths};h,a,l=paths
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT: Original allocator causal3P1F35f197 repair applied on SAME PRIMARYf709: actual hostile constructor exercise/args/assertions AST unchanged, moved into own bounded fresh interpreter for each original parameter. Existing run_bounded owns retirement; exact module path/exit0/empty stderr/exact marker required. Patch62af6139/test0a33c0c2/staticPASS retained. Independent review reported only OPEN1 stderr loss; Root checked exact one-assert inverse and resolved it, final peer follow-up interrupted by usage limit and carried to integrated review. No product allocation/custody/timeout changed. Ordered4 postrepair and current source qualification UNRUN. All three delegated agents are quota-stopped; Root sole active successor preserves their caches and work.'
anchor='## Now (current entries only)\n';assert txt[h].count(anchor)==1;txt[h]=txt[h].replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| Phase 5 full closure |';row=next(x for x in txt[h].splitlines() if x.startswith(prefix));txt[h]=txt[h].replace(row,'| Phase 5 full closure | Root01a187fc / win-naji; sole active successor | OPEN. Latest dispatch ownership and constructor-test isolation integrated; source static passes retained, current runtime UNRUN. Original causal3P1F/nativeS0b4P1F/H3-H5 failures retained; no whole replay. | Current failed/new/affected checks, remaining R6 producers and default/additions; full gates/integrated review/verified merges/deploy/acceptance. |',1)
marker='## 5. Before you stop (or when a usage limit is near)';assert txt[a].count(marker)==1
rule='- Hostile replacement of a heap type __new__ may alter CPython tp_new after its Python namespace is restored. Isolate that control in a bounded fresh interpreter with the unchanged genuine Core/refusal/no-write assertions; qualify a genuine parent constructor afterward. Require child exit, expected output and empty diagnostic stderr rather than accepting a marker while dropping unraisable/thread errors. Never repair test contamination by weakening product allocation or factory guards.'
assert rule not in txt[a];txt[a]=txt[a].replace(marker,rule+'\n\n'+marker,1)
sep='|---|---|---|---|---|---|---|';assert sep in txt[l]
record='| 2026-11-12 | Root successor / final_train_prepare | Hostile __new__ constructor test changed CPython allocation slot after monkeypatch namespace restoration | Original ordered4: baseline and both refusals pass, next genuine constructor fails object.__new__ | Python-level restoration did not restore tp_new | Isolate unchanged real exercise in owned bounded child, require exit0/marker/empty stderr; no product change; runtime repair proof pending | allocator-test-isolation-v1 patch62af6139/causal26b5ff8a |'
txt[l]=txt[l].replace(sep,sep+'\n'+record,1)
for p in paths:assert p.read_bytes()==raw[p];p.write_bytes(txt[p].encode('utf-8'))
names=[name,'docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md'];git('diff','--check','--',*names);git('add','--',*names);assert set(git('diff','--cached','--name-only').decode().splitlines())==set(names)
git('commit','-m','Isolate hostile constructor controls from the parent interpreter');head=git('rev-parse','HEAD').decode().strip();git('push','origin','claude/p5-primary-receiver');assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
proof={'utc':stamp,'base':base,'head':head,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'test_sha256':sha((W/name).read_bytes()),'root_review':'OPEN1 exact stderr repair verified; independent integrated review remains','runtime':'UNRUN'}
(E/'ACTUAL_SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof))

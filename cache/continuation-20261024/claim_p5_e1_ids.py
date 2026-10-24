from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
branch='codex/p5-e1-vocabulary'
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert not tree.exists()
assert not git(root,'branch','--list',branch)
base=git(root,'rev-parse','codex/phase4-integration')
assert base=='3bc1572ba05ef020090270cdf0a56e8a3e15bf76'
assert git(root,'branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git(root,'status','--porcelain=v1')
block='''
- 2026-10-24, Codex01a16a93 ROOT / mv14c_review / win-naji: independent E1 IDs CLAIM.
  User's explicit parallel-task direction: pure deterministic L0 ID foundation only, not formal
  E1 start/acceptance; E0 correctedguardrails must integrate and verify before finalE1gate.
  Existing E0 PR14 source/REDproof preserved; E1inventory22484f4f found NO existing E1 sourceclaim
  or retainedcandidate under knownnames. Reuse H5-01 sixL0types +guard_wire GateEnvelope/
  GateOutcome/GateRefusal +ContractVenue/VenueId +P1/P2; do not redefine or rebuild them.
  New temporary reviewcopy .claude/worktrees/codex-p5-e1-vocabulary, branchcodex/p5-e1-vocabulary
  from PR9/source97e via3bc1572ba (same1277nondocs), canonicalroot remainscache/sharedmemoryowner.
  No cache/memory restore in reviewcopy. Exact3paths mv14c_review: src/trader_domain/exec_ids.py,
  tests/unit/execution/__init__.py, tests/unit/execution/test_ids.py. No other relativepath edit.
  Implement planned 32char deterministiccodec, DispatchKey/purpose/revision/attempt/slice,
  ContractVenue segment+book binding,17coremintroles and3guardclassify-only; no entropy/clock/
  financialwrites/providercalls or duplicate enums. Pin independentgoldenvectors/invalidcontrols.
  Propertyfile/OP4/writeoutcomes/24codes/models/ports and fullE1 remain explicit follow-up on
  SAME taskbranch; no claim of E1completion from IDs alone. Do not invent unresolvedP2facts.
  Source only afterclaimcommit+syncsuccess. ROOT Git/docs/index; native only after coherentpin.
  P4 pair75901/property94629 andE0repair/B6source+native remain disjoint and preserved.
'''
heading="### 2026-10-24: complete phases 4, 5 and 6; continue Kimi's existing work"
answers=(root/'docs/spec/readme-answers.md').read_text(encoding='utf-8')
assert heading in answers
decision=answers[answers.index(heading):]
def claim(place):
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 assert 'independent E1 IDs CLAIM.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 old=next(x for x in after.splitlines() if x.startswith('| P4 H4 final mutation campaign |'))
 row='| P5 E1 deterministic IDs foundation | win-naji; Codex01a16a93 ROOT / mv14c_review; codex/p5-e1-vocabulary | Exact3paths CLAIMED; source release aftersync. Reuse existingL0/GateWire/P1/P2; E0 integration/fullE1 verification pending, no financialwrites. |'
 after=after.replace(old,old+'\n'+row,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
heads={}
claim(root)
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim independent phase5 deterministic IDs continuation'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
heads['canonical']=git(root,'rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','-b',branch,str(tree),'codex/phase4-integration'],cwd=root,check=True)
assert git(tree,'rev-parse','HEAD')==base and not git(tree,'status','--porcelain=v1')
assert not (tree/'.cache').exists()
claim(tree)
p=tree/'docs/spec/readme-answers.md';before=p.read_text(encoding='utf-8')
docs=['docs/HANDOFF.md']
if heading not in before:
 assert p.read_text(encoding='utf-8')==before
 p.write_text(before.rstrip()+'\n\n'+decision,encoding='utf-8',newline='\n')
 docs.append('docs/spec/readme-answers.md')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*docs],cwd=tree,check=True)
assert set(git(tree,'diff','--cached','--name-only').splitlines())==set(docs)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim phase5 ID foundation with existing phase4 vocabulary'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','-u','origin',branch],cwd=tree,check=True)
heads['task']=git(tree,'rev-parse','HEAD')
out=root/'.cache/continuation-20261024/phase5-continuation/E1-inventory/claim.json'
with out.open('x',encoding='utf-8') as f:json.dump({'heads':heads,'base':base,'tree':str(tree),'branch':branch,'paths':['src/trader_domain/exec_ids.py','tests/unit/execution/__init__.py','tests/unit/execution/test_ids.py'],'release':'WAIT_SUCCESSFUL_SYNC','cache_memory':'CANONICAL_ROOT_ONLY','phase_acceptance':False},f,indent=2)
print(json.dumps({'heads':heads,'tree':str(tree),'release':'WAIT_SUCCESSFUL_SYNC'}),flush=True)

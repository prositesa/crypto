from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
branch='codex/p5-e1-vocabulary'
main='bcdf167c247d69bc2fe3efba9015a9eb42b021dc'
old='74c0b891d8b488776285b65bb4310c09d7ce0b47'
out=base/'phase5-continuation/E1-outcomes/claim-main-integration'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
proposal=base/'phase5-continuation/E1-outcomes/ownership-proposal.json'
assert sha(proposal)=='45220532ef21e95938e5b9872f565fd909317ecf48e1442024604a1549fb225a'
data=json.loads(proposal.read_text(encoding='utf-8'))
ready_path=base/'phase5-continuation/E1-ids/source-ready.json'
assert sha(ready_path)=='4b4a959b441cb5170ccddc482aae91bd71424f298477b566de9563054156d051'
ready=json.loads(ready_path.read_text(encoding='utf-8'))
pins=ready['source_pins']
assert len(pins)==3,pins
assert git(tree,'branch','--show-current')==branch and git(tree,'rev-parse','HEAD')==old
assert git(tree,'rev-parse','origin/main')==main
assert not git(tree,'status','--porcelain=v1')
assert not git(root,'status','--porcelain=v1')
for name,digest in data['preimages'].items():
 assert (not (tree/name).exists()) if digest is None else sha(tree/name)==digest,name
out.mkdir()
r=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',main],cwd=tree,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(out/'merge.log').write_bytes(r.stdout)
assert r.returncode in {0,1}
unmerged=git(tree,'diff','--name-only','--diff-filter=U').splitlines()
assert set(unmerged)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'},unmerged
for name in unmerged:
 for stage,label in [(1,'base'),(2,'own'),(3,'main')]:
  (out/(Path(name).name+'.'+label)).write_bytes(subprocess.check_output(['git','-c','core.fsmonitor=false','show',f':{stage}:{name}'],cwd=tree))
 p=tree/name;lines=p.read_text(encoding='utf-8').splitlines(keepends=True);result=[];i=0
 while i<len(lines):
  if not lines[i].startswith('<<<<<<< '):result.append(lines[i]);i+=1;continue
  mid=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\n')=='=======')
  end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
  own=lines[i+1:mid];incoming=lines[mid+1:end]
  if name=='docs/spec/readme-answers.md':
   assert not own or own==incoming,'Inspect a genuine decision conflict before resolving'
   chosen=incoming
  elif i<20:chosen=incoming
  elif all(not x.strip() or x.startswith('|') for x in own+incoming):
   keys={x.split('|')[1].strip() for x in incoming if x.startswith('|')}
   chosen=incoming+[x for x in own if x.startswith('|') and x.split('|')[1].strip() not in keys]
  elif own==incoming:chosen=own
  else:chosen=own+(['\n'] if own and incoming else [])+incoming
  result.extend(chosen);i=end+1
 p.write_text(''.join(result),encoding='utf-8',newline='\n')
for name,digest in pins.items():assert sha(tree/name)==digest,name
note='''
- 2026-10-24, Codex01a16a93 ROOT / mv14c_review / win-naji: SAME PR15 E1 write-vocabulary CLAIM.
  Accepted Phase4 mainbcdf167c2 integrated ordinarily; Phase4 CLOSED/MERGED, no replay. Preserve
  all3 IDs sourceblobs from actual94native/independentpeer; no IDs replay. Exact6 agentpaths:
  src/trader_domain/{outcomes.py,risk_codes.py}; tests/unit/execution/{test_write_outcome.py,
  test_oms_properties.py}; tests/unit/exchange_core/test_outcomes.py (catalogue append only);
  tests/unit/risk/test_reason_codes.py. ROOT separately owns docs/GLOSSARY.md for24 E1 codes.
  Append NOT_SENT last, preserve existing read classifier/helpers/oracles; OP4 conservative.
  PinnedP2 correction: DAPI-4188 clock/INDETERMINATE, DAPI-4087/-4088 invalidpair/time,
  permissions DAPI-4089/-4090; USD_M semantics not broadcast across segments. Historical
  inventory22484 retained with correction. HTTP200+negativeREJECTED unverified => INDETERMINATE.
  Pure vocabulary/classification only; no transport/send/signing/journal/retry implementation.
  Source release only after claimcommit+sync. ROOT Git/shared docs; E1/fullPhase5 still OPEN.
'''
heads={}
for place,br in [(tree,branch),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+note,1)
 row='| P5 E1 write outcomes/codes/OP4 | win-naji; Codex01a16a93 ROOT / mv14c_review; SAME PR15 | Exact6paths CLAIMED; ROOT Glossary separate. IDs94 retained; source aftersync; models/ports/E2-E19/fullPhase5 OPEN. |'
 assert not any(x.startswith('| P5 E1 write outcomes/codes/OP4 |') for x in after.splitlines())
 oldrow=next(x for x in after.splitlines() if x.startswith('| P5 E1'))
 after=after.replace(oldrow,oldrow+'\n'+row,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md',*(['docs/spec/readme-answers.md'] if place==tree and 'docs/spec/readme-answers.md' in unmerged else [])],cwd=place,check=True)
 if place==tree:
  assert not git(tree,'diff','--name-only','--diff-filter=U')
  assert set(git(tree,'diff','--name-only',main).splitlines())<=set(pins)|{'docs/HANDOFF.md'}
 else:assert git(root,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim E1 write outcomes after accepted phase4 integration'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',br],cwd=place,check=True)
 heads[br]=git(place,'rev-parse','HEAD')
with (out/'receipt.json').open('x',encoding='utf-8') as f:json.dump({'heads':heads,'accepted_main':main,'ids_preserved':pins,'agent_paths':data['agent_exact_paths'],'root_docs':'docs/GLOSSARY.md','release':'WAIT_SUCCESSFUL_SYNC','phase_acceptance':False},f,indent=2)
print(json.dumps(heads),flush=True)

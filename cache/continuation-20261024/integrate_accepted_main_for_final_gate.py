from pathlib import Path
import hashlib
import json
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
kind=sys.argv[1]
main='bcdf167c247d69bc2fe3efba9015a9eb42b021dc'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if kind=='kr6':
 tree=root/'.claude/worktrees/codex-kr6-public-foundation'
 # Resolve the registered path; this task must use its existing checkout.
 rows=subprocess.check_output(['git','-c','core.fsmonitor=false','worktree','list','--porcelain'],cwd=root,text=True,encoding='utf-8').split('\n\n')
 matches=[r for r in rows if 'branch refs/heads/codex/kr6-public-foundation' in r.splitlines()]
 assert len(matches)==1
 tree=Path(matches[0].splitlines()[0].removeprefix('worktree '))
 branch='codex/kr6-public-foundation';expected='c7a1c250d3baa43b91fc599004d5795cb685d177'
 p=base/'kr6-foundation/pr10-integration-preparation/receipt.json'
 assert sha(p)=='f943afc7dc64bfd80eef5179f7ed3101465d9f00d4223e4b3279caf377d6ab00'
 data=json.loads(p.read_text(encoding='utf-8'))
 pins={row['path']:row['pr10_sha256'] for row in data['preserved_12_foundation_blobs']}
 assert len(pins)==12
 out=base/'kr6-foundation/accepted-main-integration'
 note='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: PR10 accepted-main integration.
  Phase4 is CLOSED/PUBLISHED/MERGED PR9 mainbcdf167c2, not a pending dependency. ONE ordinary
  merge brings that exact acceptedmain into SAME foundationbranch; preserve all12 ownblobs
  byteexact native5ad117 and originalK6-5causalwitness. HANDOFF rawpreimages preserved before
  resolving onlymetadata; no sourceconflict automaticallydiscarded. Native117 remains retained,
  not replayed. NEXT freeze this coherentmergedsource and ONE unchangedofficialfullgate
  KR6-FOUNDATION-FINAL. Finalcombinedgate/sourcepeer then expectedHEADagentmergePR10;
  fullKR6runtime is separate, not invented as foundationblocker. No config/grants/privatecalls.
'''
 rowprefix='| KR6 public-read foundation, offline preparation |'
 row='| KR6 public-read foundation, offline preparation | win-naji; Codex01a16a93 ROOT / kr4_review; PR10 | Acceptedmain9 integrated;12native5ad foundationblobs preserved. ONEfinalcombinedgate next, no117/K6-5 replay; fullKR6runtime separate. |'
elif kind=='e0':
 tree=root/'.claude/worktrees/codex-p5-e0-guardrails'
 branch='codex/p5-e0-guardrails';expected='e1b4e89e7473f73a7b13d713ff74c683528c0412'
 p=base/'phase5-continuation/E0/repair-v2/exactpair-mutations/final-verification.json'
 assert sha(p)=='bcad980a31241640f1a0cabd0a58f61b776588b86f83026b9907aefb452d7bc9'
 data=json.loads(p.read_text(encoding='utf-8'));pins=data['source_pins'];assert len(pins)==11
 out=base/'phase5-continuation/E0/accepted-main-integration'
 note='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: E0 accepted-main integration.
  Phase4 CLOSED/MERGED PR9 mainbcdf167c2. ONE ordinarymerge brings acceptedPhase4 into SAMEPR14,
  preserving all11guardrail/Paperdoc sourcepins from actuale1b4 nativeproofs. Focusedrepair29,
  fiveactualcausalmutants andrestoredunion8 CLOSED; independentrawreviewee1ec82335d3223481d091d3b232f371485bc5c16809e43a60c68561f3ff4cde clean.
  Original321/7RED and exactoracles retained honestly; no321/29/8/campaign replay. NEXT freeze
  coherentmergedsource and ONEunchangedofficial P5-E0-FINAL gate. Guardrailpreparation scope
  only; formalE0 LX-V/B12 prerequisites/fullPhase5 acceptance not inventedGREEN. No financial
  executionimplementation or grantrows; E1-E19/latehandoffs remain withtheirplannedowners.
'''
 rowprefix='| P5 E0 independent guardrail preparation |'
 row='| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT / kr4_review; PR14 | Acceptedmain9 integrated;11sourcepins/29focused/fivecausalmutants/union8/independentrawpeer preserved. ONEfinalguardrailgate next; no Phase5 acceptance. |'
else:raise ValueError(kind)
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')==branch
assert git('rev-parse','HEAD')==expected
assert git('rev-parse','origin/main')==main
active=subprocess.run(['git','-c','core.fsmonitor=false','rev-parse','--verify','-q','MERGE_HEAD'],cwd=tree,capture_output=True,text=True)
if active.returncode==0:assert kind=='e0' and active.stdout.strip()==main
else:assert not git('status','--porcelain=v1')
for name,digest in pins.items():assert sha(tree/name)==digest,name
if active.returncode!=0:
 out.mkdir()
 r=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',main],cwd=tree,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 (out/'merge.log').write_bytes(r.stdout)
 assert r.returncode in {0,1},r.stdout.decode('utf-8',errors='replace')
unmerged=git('diff','--name-only','--diff-filter=U').splitlines()
assert set(unmerged)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'},unmerged
conflicts=[]
if 'docs/spec/readme-answers.md' in unmerged:
 for stage,label in [(1,'base'),(2,'own'),(3,'main')]:
  raw=subprocess.check_output(['git','-c','core.fsmonitor=false','show',f':{stage}:docs/spec/readme-answers.md'],cwd=tree)
  (out/f'readme-answers.{label}.md').write_bytes(raw)
 p=tree/'docs/spec/readme-answers.md';lines=p.read_text(encoding='utf-8').splitlines(keepends=True)
 result=[];i=0
 while i<len(lines):
  if not lines[i].startswith('<<<<<<< '):result.append(lines[i]);i+=1;continue
  mid=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\n')=='=======')
  end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
  assert mid==i+1,'Unexpected own decision conflict; preserve and inspect before resolving'
  result.extend(lines[mid+1:end]);i=end+1
 p.write_text(''.join(result),encoding='utf-8',newline='\n')
if 'docs/HANDOFF.md' in unmerged:
 for stage,label in [(1,'base'),(2,'own'),(3,'main')]:
  raw=subprocess.check_output(['git','-c','core.fsmonitor=false','show',f':{stage}:docs/HANDOFF.md'],cwd=tree)
  (out/f'HANDOFF.{label}.md').write_bytes(raw)
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines(keepends=True)
 result=[];i=0
 while i<len(lines):
  if not lines[i].startswith('<<<<<<< '):result.append(lines[i]);i+=1;continue
  mid=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\n')=='=======')
  end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
  own=lines[i+1:mid];incoming=lines[mid+1:end]
  conflicts.append({'line':i+1,'own_lines':len(own),'main_lines':len(incoming)})
  if i<20:chosen=incoming
  elif all(not x.strip() or x.startswith('|') for x in own+incoming):
   keys={x.split('|')[1].strip() for x in incoming if x.startswith('|')}
   chosen=incoming+[x for x in own if x.startswith('|') and x.split('|')[1].strip() not in keys]
  elif own==incoming:chosen=own
  elif not own:chosen=incoming
  elif not incoming:chosen=own
  else:chosen=own+['\n']+incoming
  result.extend(chosen);i=end+1
 p.write_text(''.join(result),encoding='utf-8',newline='\n')
p=tree/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
assert not any(x.startswith(('<<<<<<< ','=======','>>>>>>> ')) for x in before.splitlines())
marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
after=before.replace(marker,marker+note,1)
old=next(x for x in after.splitlines() if x.startswith(rowprefix));after=after.replace(old,row,1)
assert p.read_text(encoding='utf-8')==before
p.write_text(after,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md',*(['docs/spec/readme-answers.md'] if 'docs/spec/readme-answers.md' in unmerged else [])],cwd=tree,check=True)
assert not git('diff','--name-only','--diff-filter=U')
for name,digest in pins.items():assert sha(tree/name)==digest,name
own_delta=set(git('diff','--name-only',main).splitlines())
assert own_delta<=set(pins)|{'docs/HANDOFF.md'},sorted(own_delta-set(pins)-{'docs/HANDOFF.md'})
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m',f'Merge accepted phase4 main into {kind} verification source'],cwd=tree,check=True)
head=git('rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
with (out/'receipt.json').open('x',encoding='utf-8') as f:json.dump({'kind':kind,'tree':str(tree),'before':expected,'accepted_main':main,'head':head,'own_pins':pins,'all_own_blobs_preserved':True,'source_conflicts':[],'documentation_conflicts':conflicts,'own_delta_vs_main':sorted(own_delta),'final_gate':'NEXT_NOT_YET','phase_acceptance':False},f,indent=2)
print(json.dumps({'kind':kind,'tree':str(tree),'head':head,'preserved_own_files':len(pins),'documentation_conflicts':len(conflicts),'final_gate':'NEXT_NOT_YET'}),flush=True)

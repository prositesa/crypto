from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
out=base/'phase5-continuation/E1-outcomes/root-checkpoint-e0-integration'
e0='1b1de34cb33b1271c7e53dedfa0841cb99e93599'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
ready=base/'phase5-continuation/E1-outcomes/final-v2/source-ready.json'
assert sha(ready)=='e8ed89f0de1768d156429aac75ece730a31ff927bd12fe3eebf117d7a009ad1d'
data=json.loads(ready.read_text(encoding='utf-8'));pins=data['paths'];assert len(pins)==6
glossary='docs/GLOSSARY.md';pins={**pins,glossary:'4f4f7df866a316d67cad66a5e28ecc77219ebad648b878e42f00ef5b1fe4386e'}
paused={'src/trader_domain/venue_models.py':'e6d4f88fbacad49f1ab6960d41066dba903ebc3c89944ba496341524d35269db','src/trader_domain/venue_ports.py':'78979bd30f3121f4cb3ae7db7ef8119df01cfc3e257a5313f65f6f969596c019','tests/unit/execution/test_venue_models.py':'0a89664ab5c0aee09f999ce3a061fcb58c002e2f999ea3fd9709346a016a0104','tests/unit/execution/test_venue_ports.py':'88a65ccfbacb78ebadc3250ce87ea71a9cb432d4160ec3dfd2f6ee4588f9e257'}
assert git(tree,'rev-parse','HEAD')=='7a2d2e25f4b3a4bf9fbed6479fe756116bc87866'
assert not git(tree,'diff','--cached','--name-only') and not git(root,'status','--porcelain=v1')
for name,digest in {**pins,**paused}.items():assert sha(tree/name)==digest,name
out.mkdir()
for name,digest in paused.items():
 p=out/'paused-models'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((tree/name).read_bytes());assert sha(p)==digest
note='''
- 2026-10-24, Codex01a16a93 ROOT / mv14c_review / kr4_review / win-naji: E1 outcomes6 checkpoint.
  Writeclassifier/NOT_SENTlast/24codes/OP4+ROOTGlossary sourcefrozen-v2 e8ed89f0de1768d156429aac75ece730a31ff927bd12fe3eebf117d7a009ad1d;
  ROOTreview caught HTTP418 banmetadata loss and malformed success; narrowrepair preservesvalidated
  status evenwhenuncertain, nativeTrue only, ack/errorcontradictionsunknown. Original522d retained,
  no execution/mutationcredit fromreview. Oldread14definitions/22tables/32testdefinitions andall92
  oldcodevalues/messages retained; KR1exact5oracle anchoredforappend. Static6plusnarrow2GREEN.
  Models4WIP paused/preservedseparately, not staged. NEXT ordinaryreviewedE0source1b1de34c merge
  into thisworkbranch forreal tokenowner scanner; itsrunninggate53913 untouched/noacceptance.
  Then ONEfocusednative7selectors withONLY2newOP4thorough10k each, no default/old40/IDs94replay.
  FullE1/Phase5 staysOPEN; E0formalLX-V/B12 prerequisites andactualUserEvent port remain explicit.
'''
p=tree/'docs/HANDOFF.md';hand=p.read_text(encoding='utf-8');marker=next(x for x in hand.splitlines() if x.startswith('## Now ('))+'\n'
assert p.read_text(encoding='utf-8')==hand;p.write_text(hand.replace(marker,marker+note,1),encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*pins,'docs/HANDOFF.md'],cwd=tree,check=True)
assert set(git(tree,'diff','--cached','--name-only').splitlines())==set(pins)|{'docs/HANDOFF.md'}
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','feat: classify write outcomes with segment-bound conservative evidence'],cwd=tree,check=True)
checkpoint=git(tree,'rev-parse','HEAD');subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/p5-e1-vocabulary'],cwd=tree,check=True)
for name,digest in paused.items():assert sha(tree/name)==digest,name
r=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',e0],cwd=tree,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(out/'merge.log').write_bytes(r.stdout);assert r.returncode in {0,1}
unmerged=git(tree,'diff','--name-only','--diff-filter=U').splitlines()
for name in unmerged:
 for stage,label in [(1,'base'),(2,'e1'),(3,'e0')]:
  (out/(Path(name).name+'.'+label)).write_bytes(subprocess.check_output(['git','-c','core.fsmonitor=false','show',f':{stage}:{name}'],cwd=tree))
assert set(unmerged)<={'docs/HANDOFF.md'},unmerged
for name in unmerged:
 p=tree/name;lines=p.read_text(encoding='utf-8').splitlines(keepends=True);result=[];i=0
 while i<len(lines):
  if not lines[i].startswith('<<<<<<< '):result.append(lines[i]);i+=1;continue
  mid=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\n')=='=======')
  end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
  own=lines[i+1:mid];incoming=lines[mid+1:end]
  if own==incoming:chosen=own
  elif all(not x.strip() or x.startswith('|') for x in own+incoming):
   keys={x.split('|')[1].strip() for x in own if x.startswith('|')}
   chosen=own+[x for x in incoming if x.startswith('|') and x.split('|')[1].strip() not in keys]
  else:chosen=own+(['\n'] if own and incoming else [])+incoming
  result.extend(chosen);i=end+1
 p.write_text(''.join(result),encoding='utf-8',newline='\n')
e0receipt=json.loads((base/'phase5-continuation/E0/accepted-main-integration/receipt.json').read_text(encoding='utf-8'))
e0pins=e0receipt['own_pins'];assert len(e0pins)==11
for name,digest in {**pins,**paused,**e0pins}.items():assert sha(tree/name)==digest,name
merge_note='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: reviewedE0source ordinarily integrated into SAMEPR15.
  Parent1b1de34c all11E0sourcepins exact; all6writevocabulary+Glossary and4pausedmodelWIP bytes
  preserved. Modeldrafts unstaged, no sourceconflict or duplicatedpolicy. Real E0token-owner scanner
  nowavailable; KR4 mayresume onlyits4paths and scopedstatic. E0officialgate53913 unchanged/running,
  not claimedGREEN; thisworkbranch merge is notmainacceptance. ONEnewE1focused/thorough next.
'''
for place,branch in [(tree,'codex/p5-e1-vocabulary'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8');marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+(merge_note if place==tree else merge_note+note),1)
 old=next(x for x in after.splitlines() if x.startswith('| P5 E1 write outcomes/codes/OP4 |'))
 row='| P5 E1 write outcomes/codes/OP4 | win-naji; Codex01a16a93 ROOT / mv14c_review; SAME PR15 | Source6+Glossary frozen-v2/staticGREEN/reviewrepairclosed; reviewedE0source integrated with11pins exact. ONEfocused/thorough2x10k NEXT, notnativeGREEN; models4separate. |'
 after=after.replace(old,row,1);assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert not set(git(place,'diff','--cached','--name-only').splitlines())&set(paused)
 if place==tree:assert not git(tree,'diff','--name-only','--diff-filter=U')
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Merge reviewed E0 guardrail source into E1 vocabulary' if place==tree else 'docs: record E1 write vocabulary and reviewed E0 integration'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
head=git(tree,'rev-parse','HEAD')
for name,digest in {**pins,**paused,**e0pins}.items():assert sha(tree/name)==digest,name
receipt={'checkpoint':checkpoint,'head':head,'reviewed_e0_parent':e0,'source_pins':pins,'e0_pins_preserved':e0pins,'paused_model_wip_preserved_unstaged':paused,'conflicts':unmerged,'native':'NEXT_ONCE_FOCUSED_THOROUGH','formal_E1_or_E0_acceptance':False,'canonical':git(root,'rev-parse','HEAD')}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'checkpoint':checkpoint,'head':head,'canonical':receipt['canonical'],'e0_source_pins':len(e0pins),'model_wip_preserved_unstaged':len(paused),'native':'NEXT'}),flush=True)

from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');bridge=root/'.claude/worktrees/project-status-remaining-dd262f';codec=root/'.claude/worktrees/control-fallback-codec';archive=root/'.cache/continuation-20261024/linux-archives/P5-ENTRY-BRIDGE-CURRENT-17624';label='P5-ENTRY-BRIDGE-ARCH11-ARM'
r=json.loads((archive/(label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after']
assert r['log_sha256']=='63bff6bc8d70e750c4749bb3532da7ba0e76ba5ce28d10a521f00e4692950f73'
receipt=bridge/'.cache/linux-gate'/label/'run-0001';d=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert d['router']['removed'] and d['verdict']=='GREEN' and d['steps']['pytest-B']['report']['outcomes']=={'passed':1386}
out=root/'.cache/p6-full-closure/p5-native-entry-admission-20261104/native-current-architecture-17624';out.mkdir(exist_ok=False)
for name in ['summary.json','router-pytest-B.log']:(out/name).write_bytes((receipt/name).read_bytes())
br='PR94 actual17624 currentarchitecture11ARM1386PASS63bff6bc/source2047ZIP234d9836/pre-postsourceheld/strictremovedtrue; canonicalreceipt native-current-architecture-17624. Bridgeproductionc206/test405a exactoriginaldaacc, original12PASS EACH reusablebounded perIRdacbCLOSED0/currentinputsheld. Newmain classifierconsumer/currentfullgate/UIDprereq/finalsize/expectedhead/verifiedmerge OPEN; no fullfiniteEngine/runtime/phaseacceptance. DependentactualEnginePR101 source71c23/native1694ARM isseparategenuinegoal/SIZE_HELD untilBridge, notclosedthroughBridge. No otherDockerchecks whileUID59205.'
co='PR85 sourcee0ae1f62b actual18line stored-rowpayload witness202a adopted/pushed afterBEFOREclaim08035; production686150/WHOLEoriginal82AST/assertions unchanged, Rootindependentadded-testreviewCLOSED0/staticGREEN, NEW1nativeUNRUN. Sourcecommit e0 followedprecedingclaimHandoff080; postadoptionHANDOFF timinggap correctedbyordinarydocumentationcommit here (no rewrittenhistory/no pretend sourcechanged). ActualGitHubbeforewitness973 includesgenuineinheritedAdmin/Risk/Live goals; tree-delta18791 missingmodernfixtures notproposeddeletions. StillDRAFT/SIZE_HELD untilgenuineprerequisites/currentmainintegration/fullcurrentgate/finalscope/review/verifiedmerge; prior767each retainedowninputs, no fullphaseclaim.'
def update(tree,items):
 assert subprocess.check_output(['git','status','--porcelain'],cwd=tree)==b''
 p=tree/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  for prefix,row,result in items:
   if line.startswith(prefix):lines[i]=prefix.split(' CURRENT')[0]+' CURRENT (Rootp8 / win-naji):** '+result;hits+=1
   elif line.startswith(row):
    c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  if line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+' '.join(x[2] for x in items);hits+=1
 assert hits==2*len(items)+1,(hits,tree)
 assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record exact native bridge result and adopted row witness status'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=tree,check=True)
b=('- **P5 E17 actual native EntryAdmission bridge CURRENT','| P5 E17 actual EntryAdmission bridge |',br);c=('- **P5 E17 control fallback codec ','| P5 E17 control fallback codec |',co)
update(bridge,[b]);update(codec,[c]);update(root,[b,c])

from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');packet=root/'.cache/p6-full-closure/p5-native-entry-admission-20261104/actual-engine-repair-20261105/current-qualified-results.json'
data=json.loads(packet.read_text(encoding='utf-8'));assert data['ARM']['passed']==1694 and data['ARM']['failed']==0
result='PR101 currentdocs4e774 source71c23: actualcurrent20literalmodules ARM1694PASS/0other dff3b587, source2048ZIP2b79 heldbefore/after andremote_removedtrue. AfteroriginalD10regressions1684P2F/c1bc, narrowRiskbb524 data-onlyDISPATCHED replay repair+changedretainedrecord guard f8reviewCLOSED0; x86original54PASS+onlyregex-correctednew1PASS5bdaad distinct (NOTfresh55), affectedRiskAST604PASS48f0. Originalreceipt/root/H1/changedbody/RESERVED-newTX1 checks retained; no generalDISPATCHEDauthority. ActualcurrentALLtracked746 vs33151340/517vsdaacc SIZE_HELD, historical335/378 notcurrentready. GenuineBridgePR94 prerequisite first; finalcurrentintegration/scope/fullgate/verifiedmerges/finitehistory/Source/StoreTX1/runtime/full5/6 OPEN.'
p=root/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 actual prepared-entry integration causal repair'):
  lines[i]='- **P5 actual prepared-entry integration causal repair CURRENT (Codex successor / win-naji; PR101DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 actual prepared-entry integration repair |'):
  cols=line.split('|');cols[3]=' '+result+' ';lines[i]='|'.join(cols);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):
  lines[i]=line.replace('ActorPR101currentNative20ARM97657 running71c23, x8654+new1distinct+604ASTPASS/reviewf8closed, stackSIZE_HELD.',result);hits+=1
 elif line.startswith('- **ROOT priority merge queue CURRENT'):
  lines[i]=line.replace('PR94bridge→PR101actualprepared/recheck/TX1replay378historicalgenuinegoal/current752stackHELD, currentARM20running','PR94bridge→PR101actualprepared/recheck/TX1replay historical335goal/current746stackHELD, currentARM1694PASS/source71c23')
assert hits==3,hits
assert p.read_bytes()==original
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: replace superseded Engine checkpoints with actual current native result'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)

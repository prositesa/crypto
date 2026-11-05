from pathlib import Path
import subprocess,json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/store-audit-abort';archive=root/'.cache/continuation-20261024/linux-archives/P5-AUDIT-ABORT-B-FIRST';label='P5-AUDIT-ABORT-B-NEW14-OLD-ARM';r=json.loads((archive/(label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after']
receipt=tree/'.cache/linux-gate'/label/'run-0001';summary=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert summary['verdict']=='GREEN' and summary['router']['removed'] and summary['steps']['pytest-B']['report']['outcomes']=={'passed':28}
out=root/'.cache/p6-full-closure/admin-reader-isolation-candidate-20261105/natural-producer-B/native-ARM-first';out.mkdir(exist_ok=False)
for n in ['summary.json','router-pytest-B.log']:(out/n).write_bytes((receipt/n).read_bytes())
b='ActualPR104DRAFT source0a2caa017 source+WHOLEtest147/ALLtracked153vs5b0c. FIRSTARMnew14+oldE4audit14=28PASS875296ce/source2046ZIP3a712310/pre-postheld/strictremovedtrue; canonicalnative-ARM-first. Actualsource6371/ec378 exactB_READY386a/static2GREEN/IRd403CLOSED0, default/ALLhashlinkseq/canonical/cache checks retained. B independentA/C; oldmainAPIabsence notunsafe-baseline proof. x86same28/currentfullgate/integratedactualnativebatch/finalinputs/size/expectedhead/verifiedmerge OPEN. Whole532/265consumer preserved, no actualAdmin/runtime/fullphase acceptance.'
c='ActualC_READY04b4e36f full542BEFOREcoord SIZE_HELD/native30UNRUN/static3GREEN; full542and322rawtest/whole359testf96c and30case-oracleinventory preserved, consumer265unchanged. CONFIRMEDsourceP2 C-SUBMIT-01 (stdlib3.14 thread.py actualput→adjust→Thread.start): post-enqueue submitfailure canleaveorphan executing/releasingforeignlease. RootBEFOREfix SAMEClease: cancelperjob+failreadonlyworker untilWriterreopen, nonblockingpoisonedexecutor shutdown(cancel_futures=True), no retry/newpool/retiredlist growth; financialwriterstayshealthy. Workentry under_state mustcheckexactactiveEvent/cancel/failed BEFOREStore/operation; finally releasesONLYmatchingevent. Preserveoriginalsubmitexception+allcleanup. NewrealownedThread.start-refusal control +readUNAVAILABLE/noqueuegrowth/journal500healthy/close+freshOwnerreopen. Explicitprototypepolicy-disposition changesONLYoriginalimmediate-submit test sameOwnerretryexpectation tofailedReaderUNAVAILABLE+healthyWriter+freshOwnerrecovery, old30/pins retained; allothercases/asserts preserved, no capfitrefactor. No nativeRED/oldgatecauseclaim; currentsize/review/native/gates/merge/phaseOPEN.'
a='A fixedV2d942277/sourceIR91f9CLOSED0pendingnative; actualknownP2v1baseline+unchangedwholeV2new44test stagedsamecodex/p5-reader-abort-snapshot@1fc7c96f/source2046, ONLYnewrollbackcase first next (safeactualSQLiteauthorization/refusal/cleanup). NoDraftPR/readiness/oldmainmissingAPIbaseline; afteractualcausalRED preserved adoptv2. Source277pluscoordmeasuredlater; whole532/265/B unchanged.'
e='ActualSAMEPR95 ordinarymainintegration5d9315c6 afterBEFOREclaim6176/currentmainDD9ca: ONLYHANDOFFconflict/all3stagespreserved, all15ownsource/config/test/docpins exactd164; source→current onlycoord/readmepriority, package/grants/locksheld. ActualGitHub16files375ALLtracked/DRAFT/nullautoMerge verified8d462ead. Originalretry2PASS EACHb217/760e +prior4629 +oldarchitecture77673 remainOWNboundedinputs; le99newinput requirescurrentaffectedarchitecture beforefullgate. Oldfull77673CANCELLED neverrevived. New8literalASTselectors preflightonly, no tests/Docker/router. Currentfullgate/finalreview/source/size/expectedhead/verifiedmerge/runtimebackofflistdebt/full5/6 OPEN.'
def update(target,main=False):
 p=target/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();foundnow=False;hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 Store cooperative audit verification CURRENT'):lines[i]='- **P5 Store cooperative audit verification CURRENT (Rootp8 / win-naji; PR104DRAFT):** '+b;foundnow=True;hits+=1
  elif line.startswith('| P5 Store cooperative audit verification |'):
   cols=line.split('|');cols[3]=' '+b+' ';lines[i]='|'.join(cols);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+b;hits+=1
  if main:
   if line.startswith('| P5 Store owned readonly worker |'):
    cols=line.split('|');cols[3]=' '+c+' ';lines[i]='|'.join(cols)
   elif line.startswith('| P5 Store cancellable reader snapshots |'):
    cols=line.split('|');cols[3]=' '+a+' ';lines[i]='|'.join(cols)
   elif line.startswith('- **P5 E11 execution configuration integration '):lines[i]='- **P5 E11 execution configuration integration CURRENT (Rootp8 / integratione11 / win-naji; PR95DRAFT):** '+e
   elif line.startswith('| P5 E11 execution configuration integration |'):
    cols=line.split('|');cols[3]=' '+e+' ';lines[i]='|'.join(cols)
 if not foundnow:
  i=next(i for i,l in enumerate(lines) if l.startswith('## Now ('));lines[i+2:i+2]=['- **P5 Store cooperative audit verification CURRENT (Rootp8 / win-naji; PR104DRAFT):** '+b,''];hits+=1
 if main:
  i=next(i for i,l in enumerate(lines) if l.startswith('## Now ('));lines[i+2:i+2]=['- **P5 Store owned readonly worker finding CLAIM (Rootp8 / authoruid_peer / win-naji):** '+c,'']
 assert hits==3;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record actual audit native pass and fence submitted worker failure'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=target,check=True)
update(tree);update(root,True)

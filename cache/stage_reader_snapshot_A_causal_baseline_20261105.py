from pathlib import Path
import subprocess,json,hashlib,sys
root=Path('C:/Users/NSDAA/CRYPTO');packet=root/'.cache/p6-full-closure/admin-reader-isolation-candidate-20261105/natural-producer-A';old=packet/'preserved221-before-A-SNAPSHOT-01';ready=json.loads((packet/'A_READY_V2.json').read_text(encoding='utf-8'));oldready=json.loads((old/'A_READY.json').read_text(encoding='utf-8'))
assert hashlib.sha256((packet/'INDEPENDENT_SOURCE_REVIEW_V2.json').read_bytes()).hexdigest()=='91f9b07ea9990467c646eb954a3aa0e8fd07e0f859ad7463596af97d18ba3359'
source='src/trader/store/connection.py';test='tests/unit/store/test_reader_abort_snapshot.py';olddata=(old/'files'/source).read_bytes();testdata=(packet/'files'/test).read_bytes();assert hashlib.sha256(olddata).hexdigest()==oldready['pins'][source]['candidate_sha256'];assert hashlib.sha256(testdata).hexdigest()==ready['pins'][test]['candidate_sha256']
branch='codex/p5-reader-abort-snapshot';tree=root/'.claude/worktrees/reader-abort-snapshot';assert not tree.exists();base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
subprocess.run(['git','worktree','add','-b',branch,str(tree),base],cwd=root,check=True);assert hashlib.sha256((tree/source).read_bytes()).hexdigest()==ready['pins'][source]['original_sha256'];assert not (tree/test).exists()
def update(status):
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();result='GoalA actualReaderConnection coherentcancellableWALsnapshot API. '+status+' A-SNAPSHOT-01 prototypev1rollbackretirement failure preserved; fixedV2 source277/IR91f9CLOSED0pendingactualbaseline/remedy. OriginalWHOLE169AST retained inWHOLEnew218testfile44cases; no movedconsumer265/no ledger/default/budget/auth changes. Baselineis existingNEWproducerAPIv1, notoldmainmissingAPI/nonfinancialauthority. Native1 safelyalwaysclosesReader/finally/actualSQLiteauthorizer test; x86/fullgate/currentinputs/finalsize/verifiedmerge/fullAdmin/runtime/phase5/6 OPEN. No Dockerchecks whileexclusiveUID59205.'
 hits=0
 for i,line in enumerate(lines):
  if line.startswith('| P5 Store cancellable reader snapshots |'):
   c=line.split('|');c[2]=' Rootp8 / sourceauthorp6 / win-naji; '+branch+' ';c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
 now='- **P5 Store cancellable reader snapshots CURRENT (Rootp8 / sourceauthorp6 / win-naji):** '+result
 idx=[i for i,l in enumerate(lines) if l.startswith('- **P5 Store cancellable reader snapshots CURRENT')]
 if idx:lines[idx[0]]=now
 else:i=next(i for i,l in enumerate(lines) if l.startswith('## Now ('));lines[i+2:i+2]=[now,'']
 assert hits==2;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
update('BEFOREadoptionownclaim: stageONLYv1knownP2source+unchangedV2test forcausal1target; NOTready/noDraftPR/autoqueue.')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: claim safe snapshot rollback baseline before adoption'],cwd=tree,check=True);subprocess.run(['git','push','-u','origin',branch],cwd=tree,check=True)
(tree/source).write_bytes(olddata);p=tree/test;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(testdata)
update('DELIBERATEWIPbaseline prototypev1knownP2 ADOPTED, newrollbackcaseUNRUN/expectedcausalRED. DoNOTadoptv2untilactualbaselinepreserved; no readiness fromsource/static.')
subprocess.run(['git','add','docs/HANDOFF.md',source,test],cwd=tree,check=True);subprocess.run(['git','commit','-m','test(store): freeze actual rollback failure baseline for reader snapshots'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip();num=subprocess.check_output(['git','diff','--numstat',base,head],cwd=tree,text=True);total=sum(int(v) for l in num.splitlines() for v in l.split('\t')[:2]);assert total<=400,total
(packet/'ROOT-BASELINE-ADOPTION.json').write_bytes(json.dumps({'head':head,'base':base,'tree':str(tree),'ALLtracked':total,'source':'v1 knownP2; newtest unchangedv2','producer_v1_sha':hashlib.sha256(olddata).hexdigest(),'test':hashlib.sha256(testdata).hexdigest(),'native':'UNRUN','ready':False,'draft':False},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/freeze_committed_source.py'),str(tree),'P5-READER-SNAPSHOT-A-BASELINE'],cwd=root,check=True);print(json.dumps({'head':head,'alltracked':total,'baseline':'UNRUN_EXPECTED_CAUSAL_RED'}))

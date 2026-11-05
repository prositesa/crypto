from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/fresh-replay-validation';out=root/'.cache/p5-financial-load-diagnostic1/validation-remedy-candidate/final-after-UID-merge-20261105';out.mkdir(exist_ok=False);source='4d26ccad2f7daf49c98bb11dd18b4e83f2a8ab36'
def git(*a):return subprocess.check_output(['git',*a],cwd=tree)
assert git('status','--porcelain')==b'';main=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip();assert main.startswith('c6320545a') and git('rev-parse','origin/main').decode().strip()==main
uid=json.loads((root/'.cache/p6-full-closure/uid-peer-ready-race-20261105/final-current-main-before-merge/VERIFIED-GITHUB-MERGE.json').read_text(encoding='utf-8'));assert uid['after']['state']=='MERGED' and uid['actual_merge'].startswith('e8e890e2f')
own=['src/trader/risk/cash.py','src/trader/risk/reservations.py','src/trader/risk/durable_state.py','src/trader_domain/risk_replay.py','tests/unit/risk/test_fresh_replay_derivation.py'];m=json.loads((root/'.cache/continuation-20261024/linux-archives/P5-FRESH-REPLAY-CURRENT-4d26/manifest.json').read_text(encoding='utf-8'))
for n in own:assert hashlib.sha256((tree/n).read_bytes()).hexdigest()==m['files'][n]
for n in ['scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py']:assert (tree/n).read_bytes()==(root/n).read_bytes()
oldhead=git('rev-parse','HEAD').decode().strip();merge=subprocess.run(['git','merge','--no-ff','--no-commit',main],cwd=tree,capture_output=True);(out/'merge-attempt.json').write_bytes(json.dumps({'old_head':oldhead,'main':main,'exit':merge.returncode,'stdout':merge.stdout.decode('utf-8'),'stderr':merge.stderr.decode('utf-8')},indent=2).encode('utf-8'));assert merge.returncode in [0,1]
conflicts=git('diff','--name-only','--diff-filter=U').decode().splitlines();assert set(conflicts)<={'docs/HANDOFF.md'}
for n in conflicts:
 for stage in [1,2,3]:p=out/f'stage-{stage}'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(git('show',f':{stage}:{n}'))
 (tree/n).write_bytes((root/n).read_bytes())
result='ActualUIDprerequisite PR96 VERIFIEDMERGED e8e890e2f expected7421/base9ef/source2exact/canonicalFF; newUIDfull47109each ee06 andfinalIRfa8225closed, old3c9RED/causeUNKNOWN historicalpreserved. SAMEPR99 currentmainc632 ordinaryintegration, allpure5 EXACTb863/frozen4d26 andUID2 EXACTd4b/main; no semantic changes/config/grant/package/plan amendments. Existing4d26 authoritativefullTools+A/B47128PASS each+EXACTdocumentedSI5targetskip/strict0/sourceheld/log84300cb4/2047ZIPc7ae remains EXACTproductsource; onlyHandoffdiff. Native6each/IR76eb+3478broadx86+composedactual43ARM owninputqualification held, no inventedfresh3478ARM/fullphase. IRcbabcomposed0 nowdependencygenuinefulfilled; finalindependentready/head/actualpure-onlyALLtracked<=400/expectedGHhead/ordinaryverifiedmerge next, no newchecksreplayed. Pureownedcallvalidation only/no globalcache/publicproof/authority; SnapshotPR100/financialPR91/runtime/full5/6 stillOPEN.'
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0;now=False
for i,line in enumerate(lines):
 if line.startswith('| P5 fresh anchored financial replay producer |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
 elif line.startswith('- **P5 fresh anchored financial replay producer CURRENT'):lines[i]='- **P5 fresh anchored financial replay producer CURRENT (Rootp8 / win-naji; PR99DRAFT):** '+result;now=True
if not now:i=next(i for i,l in enumerate(lines) if l.startswith('## Now ('));lines[i+2:i+2]=['- **P5 fresh anchored financial replay producer CURRENT (Rootp8 / win-naji; PR99DRAFT):** '+result,'']
assert hits==2;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for n in own:assert hashlib.sha256((tree/n).read_bytes()).hexdigest()==m['files'][n]
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);assert git('diff','--name-only','--diff-filter=U')==b'';subprocess.run(['git','commit','-m','merge: qualify pure replay producer after verified UID prerequisite'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
head=git('rev-parse','HEAD').decode().strip();assert git('diff','--name-only',source,head).decode().splitlines()==['docs/HANDOFF.md']
delta=git('diff','--name-only',main,head).decode().splitlines();assert set(delta)==set(own+['docs/HANDOFF.md']);num=git('diff','--numstat',main,head).decode();total=sum(int(v) for l in num.splitlines() for v in l.split('\t')[:2]);assert total<=400,total
(out/'FINAL-CURRENT-INPUTS.json').write_bytes(json.dumps({'head':head,'base':main,'gate_source':source,'only_gate_delta':['docs/HANDOFF.md'],'genuine_dependency_merge':uid['actual_merge'],'own5_pins':{n:m['files'][n] for n in own},'all_tracked':total,'numstat':num,'delta':delta,'full_gate':'GREEN84300/47128each','final_batch':'PENDING','phase_closed':False},indent=2).encode('utf-8'));print(json.dumps({'head':head,'base':main,'alltracked':total,'dependency':'VERIFIED_MERGED'}))

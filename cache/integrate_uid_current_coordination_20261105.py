from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/uid-peer-close';out=root/'.cache/p6-full-closure/uid-peer-ready-race-20261105/current-coordination-integration-20261105';out.mkdir(exist_ok=False)
def git(*args,check=True):return subprocess.run(['git',*args],cwd=tree,check=check,capture_output=True).stdout
assert git('status','--porcelain')==b''
oldhead=git('rev-parse','HEAD').decode().strip();assert oldhead.startswith('247d74ff6')
main=git('rev-parse','origin/main').decode().strip();assert main==subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
assert set(git('diff','--name-only','d4b680e834df99ea5768eb213dead469d03776de',main).decode().splitlines())=={'docs/HANDOFF.md','docs/spec/readme-answers.md','scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py'}
originalpins={n:hashlib.sha256((tree/n).read_bytes()).hexdigest() for n in ['scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py']}
merge=subprocess.run(['git','merge','--no-ff','--no-commit',main],cwd=tree,capture_output=True)
(out/'merge-command.json').write_bytes(json.dumps({'old_head':oldhead,'merged_main':main,'exit':merge.returncode,'stdout':merge.stdout.decode('utf-8'),'stderr':merge.stderr.decode('utf-8')},indent=2).encode('utf-8'))
assert merge.returncode in [0,1]
conflicts=git('diff','--name-only','--diff-filter=U').decode().splitlines();assert set(conflicts)<= {'docs/HANDOFF.md','docs/spec/readme-answers.md'},conflicts
for name in conflicts:
 for stage in [1,2,3]:
  raw=git('show',f':{stage}:{name}');target=out/f'stage-{stage}'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
 # Canonical latest contains all existing UID source/native/oldRED evidence; add current pending state below.
 (tree/name).write_bytes((root/name).read_bytes())
result='Actuald4b originalfull36480 RED3c9ddd: ToolsGREEN/A47108P1F/B47109P+documentedSI5targetskip; native_fill_rig journal.mark_sent DB_WRITE_FAILED BEFOREfaultbody, suppressedcauseUNKNOWN. Originalnative268PASS EACH/review52bbCLOSED0; focusedB1PASSb084 andpassiveA1PASS95cb/prefix5PASSe05b/context[] areNONREPRODUCTIONONLY, notcausefix/wholeupgrade. FreshUNCHANGEDauthoritativeUID-PEER-EXCLUSIVE-FULL-D4B session59205 RUNNING withnootherDockerchecks, resourcehypothesisnotoldcauseclaim. Independentcurrentinput455ee729: ALL2046frozenpins checked,2042nonown/noncoordEXACT vsmodernmain; onlyHANDOFF/readmeprioritycoordination differ, no productgrant/config/plan/budget amendment. Ordinarycurrentmain coordinationintegratedintoSAMEPR96, source2exactd4b; fullgatearchiveuntouched. DRAFT/notready untilactualfreshfullterminalGREEN/currentinputs/finalsize/expectedhead/verifiedordinarymerge, historicalRED/causeUNKNOWN preserved; no full5/6acceptance.'
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5/P6 native UID peer fixture initial-close repair CURRENT'):
  lines[i]='- **P5/P6 native UID peer fixture initial-close repair CURRENT (Codex successor / win-naji; PR96DRAFT):** '+result;hits+=1
 elif line.startswith('| Native UID fixture initial peer close |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):
  lines[i]=line+' UID/PR96 ordinarycurrentmain coordinationmerged/source2exactd4b; freshfull59205PENDING, no prematurelyGREEN.';hits+=1
assert hits==3,hits;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for name,sha in originalpins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha
git('add','docs/HANDOFF.md','docs/spec/readme-answers.md');assert git('diff','--name-only','--diff-filter=U')==b''
git('commit','-m','merge: retain current coordination while exact UID source gate runs')
head=git('rev-parse','HEAD').decode().strip();assert git('diff','--name-only','d4b680e834df99ea5768eb213dead469d03776de',head).decode().splitlines()==['docs/HANDOFF.md','docs/spec/readme-answers.md']
numstat=git('diff','--numstat',main,head).decode();total=sum(int(v) for line in numstat.splitlines() for v in line.split('\t')[:2]);assert total<=400,total
(out/'source-proof.json').write_bytes(json.dumps({'head':head,'source': 'd4b680e834df99ea5768eb213dead469d03776de','merged_main':main,'source2_exact':originalpins,'only_coord_delta_from_gate_source':['docs/HANDOFF.md','docs/spec/readme-answers.md'],'readme':'priority/fullacceptance/restrictedacts only per independent455ee review; no behavioural change','conflicts_preserved':conflicts,'ALLtracked':total,'numstat':numstat,'fresh_gate':'PENDING59205','old_gate':'RED3c9/causeUNKNOWN','ready':False},indent=2).encode('utf-8'))
git('push','origin','HEAD');print(json.dumps({'head':head,'alltracked':total,'source2_exact':True,'gate':'PENDING'}))

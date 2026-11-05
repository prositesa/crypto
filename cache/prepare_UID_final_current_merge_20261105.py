from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/uid-peer-close';out=root/'.cache/p6-full-closure/uid-peer-ready-race-20261105/final-current-main-before-merge';out.mkdir(exist_ok=False)
def git(*a):return subprocess.check_output(['git',*a],cwd=tree)
assert git('status','--porcelain')==b'';main=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip();assert main.startswith('9ef1a2554');assert git('rev-parse','origin/main').decode().strip()==main
original='d4b680e834df99ea5768eb213dead469d03776de';m=json.loads((root/'.cache/continuation-20261024/linux-archives/UID-PEER-INITIAL-CLOSE-REMEDY/manifest.json').read_text(encoding='utf-8'))
merge=subprocess.run(['git','merge','--no-ff','--no-commit',main],cwd=tree,capture_output=True);(out/'merge-attempt.json').write_bytes(json.dumps({'exit':merge.returncode,'stdout':merge.stdout.decode('utf-8'),'stderr':merge.stderr.decode('utf-8')},indent=2).encode('utf-8'));assert merge.returncode in [0,1]
conflicts=git('diff','--name-only','--diff-filter=U').decode().splitlines();assert set(conflicts)<={'docs/HANDOFF.md'}
for n in conflicts:
 for stage in [1,2,3]:p=out/f'stage-{stage}'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(git('show',f':{stage}:{n}'))
 (tree/n).write_bytes((root/n).read_bytes())
for n in ['scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py']:assert hashlib.sha256((tree/n).read_bytes()).hexdigest()==m['files'][n]
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();note=' Finalordinarycurrentmain9ef1a2554 integration BEFOREmerge: own2productpins remainEXACTd4b/freshfullGREENee06, package/grants/config/precedence/plan unchanged; onlycoordination/readmepriority differsfromfrozengate. LatestRootA/B/C/E11/Safetyclaims retained, allconflictstages preserved. Finalindependentreview/actualGitHubhead+size+verifiedordinarymerge next; no freshchecks repeated/no phaseclosure.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5/P6 native UID peer fixture initial-close repair CURRENT'):lines[i]=line+note;hits+=1
 elif line.startswith('| Native UID fixture initial peer close |'):
  c=line.split('|');c[3]=c[3].rstrip()+note+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+note;hits+=1
assert hits==3;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);assert git('diff','--name-only','--diff-filter=U')==b'';subprocess.run(['git','commit','-m','merge: retain final current coordination for qualified UID fixture'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
head=git('rev-parse','HEAD').decode().strip();delta=git('diff','--name-only',original,head).decode().splitlines();assert set(delta)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
num=git('diff','--numstat',main,head).decode();total=sum(int(v) for l in num.splitlines() for v in l.split('\t')[:2]);assert total<=400,total
(out/'FINAL-SOURCE-AND-READINESS-INPUTS.json').write_bytes(json.dumps({'head':head,'base':main,'full_gate_source':original,'only_coord_delta_from_gate':delta,'own_source2_exact':True,'alltracked':total,'numstat':num,'fresh_gate':'GREENee06/47109each/strict0','prior_gate':'RED3c9/causeUNKNOWN preserved','source_native_review':'52bb/455ee qualified','final_review':'PENDING','phase_closed':False},indent=2).encode('utf-8'));print(json.dumps({'head':head,'base':main,'alltracked':total}))

from pathlib import Path
import json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'
Q=R/'.cache/p6-full-closure/pr48-child150-parent-20261107'; Q.mkdir(exist_ok=True)
H='662da30e8fbb087c43c66397a34541409201cf23'; B='a5c2f3793177a56d5b2d36e69041fbdf35578960'
def run(a): return subprocess.check_output(a,cwd=W,text=True,encoding='utf-8').strip()
assert run(['git','rev-parse','HEAD'])==B and not run(['git','status','--porcelain'])
assert run(['git','ls-remote','origin','refs/heads/claude/p6-renewal-busy']).split()[0]==H
claim='Root01a187fc/win-naji TAKES SAMEPR48 parent continuation on a5c2f3793: ordinary adoption of reviewed childPR150 exact662da30e8fbb087c43c66397a34541409201cf23, plus exact retained12 failed fixture/current-source/doc tests and three native source-pin tables. Actual childA/B remainsRED12+2975PASS each, not wholeGREEN; reuse causal14 and changed controls, no passing2975 replay. Six failing test modules+existing named docs and threepin paths are the bounded initial lease; no production semantic rewrite, native custody/clock/role weakening or invented result. Exact native filesystem/root tests remain distinct from declared pure table DATA. Source preflight and failed-only immutable current native run next, then affected gates/review/ARM. All child residuals/fullPR48/phase5/6 OPEN.'
p=W/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8')
headings=[x for x in t.splitlines() if x.startswith('## Now')]; assert len(headings)==1
anchor=headings[0]+'\n\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'- **ROOT child150 parent integration CURRENT:** '+claim+'\n',1)
table='| Task | Machine | State |\n|---|---|---|\n'; assert t.count(table)==1
t=t.replace(table,table+'| PR48 child150 parent integration | Root01a187fc / win-naji | '+claim+' |\n',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim child150 parent integration and actual retained failures'],['git','push','origin','claude/p6-attestd-runkinds']]: subprocess.run(a,cwd=W,check=True)
claimhead=run(['git','rev-parse','HEAD']); assert run(['git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds']).split()[0]==claimhead
(Q/'CLAIM.json').write_text(json.dumps({'base':B,'claim_head':claimhead,'child':H,'claim':claim},indent=2)+'\n',encoding='utf-8')
print(claimhead)

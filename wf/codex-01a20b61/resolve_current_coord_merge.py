"""Keep both concurrent phase coordination updates and preserve conflict inputs."""
from pathlib import Path
import hashlib,json,subprocess,zipfile
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-coordination-01a20b61';O=C/'.cache/integration/p6-phase-join-01a20b61/main-merge-de1f-225b-v1';H='de1f26ce928036e8e0a10fa077f02262f500de9d';I='225bb129c0e858338d86bf7b60e4bdc13a6e9ed0'
def git(*a):return subprocess.check_output(['git','-C',str(R),*a])
assert git('rev-parse','HEAD').decode().strip()==H and git('rev-parse','MERGE_HEAD').decode().strip()==I
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
assert not O.exists();O.mkdir(parents=True)
hf=R/'docs/HANDOFF.md';raw=hf.read_bytes();saved={str(i):git('show',f':{i}:docs/HANDOFF.md') for i in (1,2,3)};saved['working']=raw
with zipfile.ZipFile(O/'CONFLICT-STAGES.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in saved.items():z.writestr(name+'.md',data)
t=raw.decode();assert t.count('<<<<<<<')==t.count('=======')==t.count('>>>>>>>')==1;a=t.index('<<<<<<< HEAD\n');b=t.index('=======\n',a);c=t.index('>>>>>>> origin/main\n',b);t=t[:a]+t[a+len('<<<<<<< HEAD\n'):b]+t[b+len('=======\n'):c]+t[c+len('>>>>>>> origin/main\n'):]
row='- **P6-CURRENT-4C23-STATIC-GREEN-B-RUNNING-20261124 / TO P7:** Sole Root job P6-DEFAULT-H3-4C23-B-20261124 is now LEG_RUNNING afteractual full official STATIC_GREEN/fence0; tool selected17B paths includingwholeunit/service plusarchitecture/H3/scaffold, and requiredA4paths. Source4c exactclean/boundede7; no Bpass orAPass yet. Current source receipt qualifications/P6-DEFAULT-H3-4C23-B-20261124/source.json; result/archivepending, hostsession68195. Actual4c component Source0 inheritedb21/fd55 with ONLY CSRfixtureassert4096 is current-component-source-4c23.json SHAe54985bceaafe9d0b8eb54cb11393efa6fc76648ee2093bdd3ac30176d382ec6. RootalreadyexecutingB andwillrun requiredA, no P7duplicate/fullgate. P7canbindcourieractual4c review+futureactualreceipts withouttargetborrow; static/sourceC0 isnotnative/default/phaseacceptance.\n\n'
hf.write_bytes((row+t).encode());git('add','--','docs/HANDOFF.md');git('diff','--cached','--check');print(json.dumps({'prior':H,'incoming':I,'staged':git('diff','--cached','--name-only').decode().splitlines(),'all_conflict_histories_preserved':True}))

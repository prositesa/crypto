from pathlib import Path
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'funding-dep-a48';Q.mkdir(exist_ok=True)
OURS='fbbabbcf0987d0f495ec7d9fba35abb12d6a5e58'
THEIRS='a48a784020c53a47e467674c2c91c4ead43a70be'
BASE='273a420a9cd798df60cdcd9d523bd6e359e9f011'
def run(args,check=True):return subprocess.run(args,cwd=W,check=check,capture_output=True)
def git(*args):return run(['git',*args]).stdout
assert git('rev-parse','HEAD').decode().strip()==OURS and not git('status','--porcelain')
assert git('merge-base',OURS,THEIRS).decode().strip()==BASE
assert not git('diff','e01d365bfbdb4e93349c4503bd97460a18eb25dc',THEIRS,'--','src')
paths=git('diff','--name-only',BASE,THEIRS).decode().splitlines()
suppliers=[]
for i,path in enumerate(paths):
    raw=git('show',THEIRS+':'+path);(Q/('supplier_'+str(i)+'.bin')).write_bytes(raw)
    suppliers.append({'path':path,'sha256':hashlib.sha256(raw).hexdigest(),'file':'supplier_'+str(i)+'.bin'})
proof={'ours':OURS,'theirs':THEIRS,'merge_base':BASE,'supplier_prod':'ALLsrc exacte01 actual healthy wire+4connection+16domain PASS; remaining prior39scope NOT blanket GREEN',
       'supplier_paths':suppliers,'own_src_before':{p:hashlib.sha256(git('show',OURS+':'+p)).hexdigest()
         for p in git('ls-files','src').decode().splitlines()}}
(Q/'BEFORE.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
r=run(['git','merge','--no-ff','--no-commit',THEIRS],check=False)
(Q/'MERGE.log').write_bytes(r.stdout+r.stderr)
assert r.returncode in (0,1),(r.stdout+r.stderr)
unmerged=git('ls-files','-u');(Q/'UNMERGED.txt').write_bytes(unmerged)
conflicts=git('diff','--name-only','--diff-filter=U').decode().splitlines()
assert set(conflicts)<={'docs/HANDOFF.md','AGENTS.md'},conflicts
for path in conflicts:
    for stage in (1,2,3):
        (Q/(path.replace('/','_')+'.stage'+str(stage)+'.bin')).write_bytes(git('show',':'+str(stage)+':'+path))
print(json.dumps({'conflicts':conflicts,'merge_exit':r.returncode,'paths':paths}))

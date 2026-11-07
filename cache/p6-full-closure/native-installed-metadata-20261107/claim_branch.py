from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
claim=json.loads((Q/'CLAIM.json').read_text(encoding='utf-8'))
WORK=Path(claim['worktree']);branch=claim['branch']
assert not WORK.exists()
assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+branch],cwd=ROOT).returncode==1
subprocess.run(['git','worktree','add','-b',branch,str(WORK),claim['base']],cwd=ROOT,check=True)
for path,pin in claim['source_pins'].items():assert hashlib.sha256((WORK/path).read_bytes()).hexdigest()==pin
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK)
canonical=(ROOT/'docs/HANDOFF.md').read_bytes()
assert b'ROOT NEW PRE-SOURCE CLAIM (samePR140)' in canonical
(WORK/'docs/HANDOFF.md').write_bytes(canonical)
for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim closed installed metadata control on retained role source'],['git','push','origin',branch]]:subprocess.run(args,cwd=WORK,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()
remote=subprocess.check_output(['git','ls-remote','origin','refs/heads/'+branch],cwd=WORK,text=True).split()[0]
assert remote==head
(Q/'BRANCH_CLAIM.json').write_text(json.dumps({'head':head,'branch':branch,'base':claim['base'],'worktree':str(WORK),'status':'PUSH_VERIFIED_BEFORE_SOURCE_EDITS','claim_sha256':hashlib.sha256((Q/'CLAIM.json').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'status':'BRANCH_CLAIM_PUSH_VERIFIED'}),flush=True)

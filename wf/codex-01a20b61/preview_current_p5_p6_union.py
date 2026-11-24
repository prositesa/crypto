"""Object-only merge preview; never alter a checkout, index or shared branch."""
import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
P6='59016bd750c82c31467cf7a4bf73207fda908a67'
P5='2142b2accf02e46081875bbf1fc400ba758ae125'
O=C/'.cache/integration/p6-phase-join-01a20b61/p5-2142-union-preview-v1'
def git(*args):
    return subprocess.check_output(['git','-C',str(R),*args])
if O.exists() or git('rev-parse','HEAD').decode().strip()!=P6 or git('status','--porcelain'):
    raise RuntimeError('Require unused evidence and unchanged clean Root source')
index=git('ls-files','-s')
mergebase=git('merge-base',P5,P6).decode().strip()
O.mkdir(parents=True)
p=subprocess.run(['git','-C',str(R),'merge-tree','--write-tree','--name-only','--no-messages',P5,P6],capture_output=True)
(O/'merge-tree.stdout.txt').write_bytes(p.stdout)
(O/'merge-tree.stderr.txt').write_bytes(p.stderr)
if p.returncode not in (0,1):
    raise RuntimeError('Merge preview tool failure; preserve raw evidence')
lines=p.stdout.decode('utf-8').splitlines()
tree=lines[0]
if len(tree)!=40 or any(c not in '0123456789abcdef' for c in tree):
    raise RuntimeError('Unexpected merge tree output')
conflicts=sorted(set(line for line in lines[1:] if line))
if any(path.startswith(('/', '\\')) or '..' in Path(path).parts for path in conflicts):
    raise RuntimeError('Unexpected conflict path')
if git('ls-files','-s')!=index or git('rev-parse','HEAD').decode().strip()!=P6 or git('status','--porcelain'):
    raise RuntimeError('Preview changed current checkout/index identity')
result={'format':'p5.p6.object-only-union-preview.v1','P5':P5,'P6':P6,'merge_base':mergebase,'preview_tree':tree,'exit':p.returncode,'conflict_paths':conflicts,'checkout_index_branches_unchanged':True,'runtime_launched':False,'production_source_edited':False,'candidate_merge_or_phase_acceptance':False,'limits':'Earlier P5 financial carrier only; active P5 recheck repair and Source16/Graph8 still in progress. Conflict absence does not prove semantics/current final integration. Resolutions remain with actual path owners.'}
(O/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'P5':P5,'P6':P6,'exit':p.returncode,'conflicts':conflicts,'result_sha256':hashlib.sha256((O/'RESULT.json').read_bytes()).hexdigest(),'source_or_branch_mutation':False}))

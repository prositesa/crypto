from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

workspace=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO').resolve()
repo=Path('C:/Users/NSDAA/CRYPTO')
dest=repo/'.cache/integration/p5-closure-20261123/tools'
dest.mkdir(exist_ok=True)
for path in (workspace/'.cache/p5-closure-20261123').glob('*.py'):
    target=dest/path.name
    shutil.copyfile(path,target)
    assert target.read_bytes()==path.read_bytes()
print('Root workflow sources preserved:',len(list(dest.glob('*.py'))))
path=(workspace/'.cache/p5-diag-setting-age').resolve()
assert path.parent==(workspace/'.cache').resolve() and path.name=='p5-diag-setting-age'
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args,cwd=repo):
    return subprocess.run(['git','-C',str(cwd),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert git('branch','--show-current',cwd=path)=='codex/p5-diag-setting-age-20261123'
assert not git('status','--porcelain',cwd=path)
head=git('rev-parse','HEAD',cwd=path)
assert git('rev-parse','origin/codex/p5-diag-setting-age-20261123')==head
gitdir=Path(git('rev-parse','--absolute-git-dir',cwd=path))
assert not (gitdir/'locked').exists()
markers=gitdir/'receipt-runs'
assert not markers.exists() or not any(markers.iterdir())
registered=[Path(line[9:]).resolve() for line in git('worktree','list','--porcelain').splitlines() if line.startswith('worktree ')]
assert not any(other!=path and path in other.parents for other in registered)
assert not (path/'.cache/linux-gate').exists(),'archive any run logs before removal'
evidence={'utc':datetime.now(timezone.utc).isoformat(),'path':str(path),'head':head,'remote_branch':'codex/p5-diag-setting-age-20261123','scope':'DIAGNOSTIC_NEVER_MERGE','all_run_logs':'already archived per stable receipt cleanup files','removed':False}
git('worktree','remove','--force',str(path))
assert not path.exists()
evidence['removed']=True
(repo/'.cache/integration/p5-closure-20261123/diagnostic-working-cleanup.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print('Terminal diagnostic working copy removed; exact source retained on pushed NEVER-MERGE branch',head)

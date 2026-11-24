from pathlib import Path
import hashlib
import subprocess
import sys

C=Path('C:/Users/NSDAA/CRYPTO')
H='bae8321900ca840ce12a69b8f150f23d4df0711e'
L='DIAG-P6-KERNEL-BAE-B'
F=C/'.cache/integration/frozen'/L
def git(*a):return subprocess.check_output(['git','-C',str(C),*a])
if F.exists() or git('rev-parse','refs/remotes/origin/codex/p6-supervisor-fork-cleanup-01a20b61').decode().strip()!=H:
    raise RuntimeError('Require unused owned frozen source and saved exact ref')
if hashlib.sha256(git('show',H+':deploy/router/supervisor.py')).hexdigest()!='da03a2552c1423131cc5c983b9c3965e68202e2d11a859edadaac2be51b1970d':
    raise RuntimeError('Baseline product Kernel changed')
git('worktree','add','--detach',str(F),H)
git('worktree','lock','--reason','Codex01a20b61 owned '+L,str(F))
if subprocess.check_output(['git','-C',str(F),'status','--porcelain']):raise RuntimeError('Dirty freeze')
p=subprocess.run([sys.executable,'-I',str(C/'_wf/claude-85437152/qualify.py'),str(F),L,'--leg','B','--diagnostic','--','tests/unit/deploy/test_supervisor_fork_cleanup.py'],cwd=C)
raise SystemExit(p.returncode)

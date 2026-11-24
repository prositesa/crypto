from pathlib import Path
import hashlib
import subprocess
import sys

C=Path('C:/Users/NSDAA/CRYPTO')
H='5297da69b3cd0ef480ecb0e43ff61cdb69dc1477'
L='DIAG-P6-KERNEL-5297-B'
F=C/'.cache/integration/frozen'/L
def git(*a):return subprocess.check_output(['git','-C',str(C),*a])
if F.exists() or git('rev-parse','refs/remotes/origin/codex/p6-supervisor-fork-cleanup-01a20b61').decode().strip()!=H:
    raise RuntimeError('Require unused owned frozen source and saved exact ref')
if hashlib.sha256(git('show',H+':deploy/router/supervisor.py')).hexdigest()!='1ba605c139714d0fdfb82b714f51a2d1c2a1072a941ad679491fa0433ae1f23d':
    raise RuntimeError('Baseline product Kernel changed')
git('worktree','add','--detach',str(F),H)
git('worktree','lock','--reason','Codex01a20b61 owned '+L,str(F))
if subprocess.check_output(['git','-C',str(F),'status','--porcelain']):raise RuntimeError('Dirty freeze')
p=subprocess.run([sys.executable,'-I',str(C/'_wf/claude-85437152/qualify.py'),str(F),L,'--leg','B','--diagnostic','--','tests/unit/deploy/test_supervisor_fork_cleanup.py'],cwd=C)
raise SystemExit(p.returncode)

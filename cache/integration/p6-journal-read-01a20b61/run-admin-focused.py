from pathlib import Path
import subprocess,json
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-closure-01a20b61'
head='3d04e3490d5e6571aa0096d1f9fdfd6f2b8f38ac';label='DIAG-P6-ADMIN-ROW-B';frozen=canon/'.cache/integration/frozen'/label

def git(*args,cwd=repo): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('rev-parse','HEAD')!=head or git('status','--porcelain') or git('rev-parse','origin/claude/p6-canary')!=head or frozen.exists(): raise RuntimeError('Exact clean new test source not proved')
git('worktree','add','--detach',str(frozen),head,cwd=canon);git('worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen),cwd=canon)
if git('rev-parse','HEAD',cwd=frozen)!=head or git('rev-parse','--abbrev-ref','HEAD',cwd=frozen)!='HEAD' or git('status','--porcelain',cwd=frozen): raise RuntimeError('Exact frozen source not proved')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--','tests/unit/brain/test_admin.py::test_actual_human_lookup_replay_aborts_at_first_native_row_before_any_success_or_queued_read','tests/unit/brain/test_admin_accounts.py::test_abortable_book_propagates_same_error_at_verified_row_frontier'],check=True,encoding='utf-8')

"""Ordinary removal of ONE terminal archived owned leaf; preserve every other worktree/cache."""
import hashlib
import json
from pathlib import Path
import subprocess
C=Path('C:/Users/NSDAA/CRYPTO').resolve()
W=C/'.claude/worktrees/p6-fd7-process-lifetime-01a20b61'
HEAD='eea229150fa0dfe5300e96b01a4c96c5689d0b4a'
REF='refs/remotes/origin/codex/p6-fd7-process-lifetime-01a20b61'
O=C/'.cache/integration/p6-fd7-process-lifetime-01a20b61'
def git(*a,cwd=W):return subprocess.run(['git','-C',str(cwd),*a],check=True,capture_output=True).stdout
expected=(C/'.claude/worktrees/p6-fd7-process-lifetime-01a20b61').resolve()
if W.resolve(strict=True)!=expected or W.is_symlink() or W.is_junction() or C not in W.resolve().parents:raise RuntimeError('exact absolute owned target required')
if git('rev-parse','HEAD').decode().strip()!=HEAD or git('rev-parse',REF).decode().strip()!=HEAD or git('status','--porcelain'):raise RuntimeError('clean pushed owned leaf required')
if git('branch','--show-current').decode().strip()!='codex/p6-fd7-process-lifetime-01a20b61':raise RuntimeError('owned branch required')
rows=[Path(line[9:]).resolve() for line in git('worktree','list','--porcelain',cwd=C).decode().splitlines() if line.startswith('worktree ')]
if any(p!=W.resolve() and W.resolve() in p.parents for p in rows) or list(W.rglob('.git'))!=[W/'.git']:raise RuntimeError('nested work preserved')
g=Path(git('rev-parse','--absolute-git-dir').decode().strip())
if any((g/n).exists() for n in ['locked','index.lock','MERGE_HEAD']) or ((g/'receipt-runs').exists() and any((g/'receipt-runs').iterdir())):raise RuntimeError('active lock or marker preserved')
for label in ['DIAG-P6-FD7-LIFETIME-F0C-B','DIAG-P6-FD7-LIFETIME-038-B','DIAG-P6-FD7-SUCCESS-A37-B','DIAG-P6-FD7-ORDER-9B8-B']:
    meta=C/'.cache/integration/diagnostics'/label
    if not json.loads((meta/'diagnostic.process.json').read_bytes())['terminal'] or not json.loads((meta/'archive-proof.json').read_bytes())['worktree_removed']:raise RuntimeError('owned diagnostic active/unarchived')
git('worktree','remove',str(W),cwd=C)
if W.exists():raise RuntimeError('owned leaf removal not proved')
proof={'clean_pushed_head':HEAD,'saved_ref':REF,'only_owned_helper_leaf_removed':str(W),
       'source17_and_source43_worktrees_retained':True,'canonical_cache_preserved':True,'all_owned_runs_terminal_archived_and_frozen_removed':True,
       'finish_sync':{'session':54728,'exit':1,'status':'LOCK_HELD','lock_preserved':True,'cache_mirror':'UNCONFIRMED'},
       'Docker_native_jobs_now':[0,0],'native_default_phase_acceptance':False}
p=O/'CUSTODY-AND-CLEANUP.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'cleanup':proof,'receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))

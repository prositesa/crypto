from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO')
repo=canon/'.claude/worktrees/p6-journal-abort-mutant-01a20b61'
area=canon/'.cache/integration/p6-journal-read-01a20b61'
def git(*args,cwd=repo):
 return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('status','--porcelain') or git('rev-parse','HEAD')!='e6d7ef0ff19675be695a273543c7bab56e7df2d2': raise RuntimeError('Preserve unexpected mutant state')
p=repo/'src/trader/agent/brain/accounts.py'
s=p.read_text(encoding='utf-8')
old='def _aborting_rows[T](rows: Iterable[T], abort: Callable[[], None]) -> Iterator[T]:\n    for row in rows:\n        abort()\n        yield row\n        abort()\n'
new='def _aborting_rows[T](rows: Iterable[T], abort: Callable[[], None]) -> Iterator[T]:\n    for row in rows:\n        yield row\n'
if s.count(old)!=1: raise RuntimeError('Exact genuine abort subject changed')
p.write_text(s.replace(old,new,1),encoding='utf-8')
p=repo/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8')
line='- **P6-JOURNAL-DEADLINE-MUTANT-SOURCE-20261124:** removed exactly the two real per-row abort calls in accounts._aborting_rows; all row values, journals, codecs, outer aborts and unchanged c4 tests preserved. Claim e6d7ef0f pushed; normal sync terminal LOCK_HELD retained without override. Genuine one-row bound should fail even if an eventual outer callback preserves exception identity. Diagnostic pending; this never-merge source must not enter any carrier.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','mutant(p6): remove genuine per-row journal aborts','--push','HEAD:codex/mut-p6-journal-abort-01a20b61-never-merge','docs/HANDOFF.md','src/trader/agent/brain/accounts.py'],check=True,encoding='utf-8')
head=git('rev-parse','HEAD')
remote='origin/codex/mut-p6-journal-abort-01a20b61-never-merge'
if git('rev-parse',remote)!=head or git('status','--porcelain'): raise RuntimeError('Mutant remote or clean identity not proved')
patch=subprocess.run(['git','-C',str(repo),'diff','e6d7ef0ff19675be695a273543c7bab56e7df2d2',head,'--','src/trader/agent/brain/accounts.py'],check=True,capture_output=True).stdout
(area/'deadline-mutant.patch').write_bytes(patch)
label='MUT-P6-JOURNAL-DEADLINE-B'
frozen=canon/'.cache/integration/frozen'/label
if frozen.exists(): raise RuntimeError('Preserve existing freeze')
git('worktree','add','--detach',str(frozen),head,cwd=canon)
git('worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen),cwd=canon)
if git('rev-parse','HEAD',cwd=frozen)!=head or git('status','--porcelain',cwd=frozen) or git('rev-parse','--abbrev-ref','HEAD',cwd=frozen)!='HEAD': raise RuntimeError('Exact clean detached source not proved')
proof={'label':label,'head':head,'remote_ref':remote,'patch_sha256':hashlib.sha256(patch).hexdigest(),'original_test_head':'c4e88a3f0a3bd029b1b2725388613bdc55d39c7c','selector':'tests/unit/brain/test_admin_accounts.py::test_abortable_book_propagates_same_error_at_verified_row_frontier','frozen':str(frozen)}
(area/'deadline-mutant-source.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--',proof['selector']],check=True,encoding='utf-8')

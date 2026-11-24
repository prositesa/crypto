from pathlib import Path
import subprocess,json,importlib.util,shutil
canon=Path('C:/Users/NSDAA/CRYPTO');source=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61';label='PRE-P6-TRADE-FB09';base='6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b'
spec=importlib.util.spec_from_file_location('shared_qualify',canon/'_wf/claude-85437152/qualify.py');q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
before_source=q.receipt.ident(source)
if before_source['head']!='fb0994727042060f84c38a497a18ad3d9f6cebc0' or before_source['status_porcelain']: raise RuntimeError('Exact clean approved source not proved')
frozen=canon/'.cache/integration/frozen'/label;output=canon/'.cache/integration/pre-gates'/label
if frozen.exists() or output.exists(): raise RuntimeError('Preserve previous pre-gate preparation')
output.mkdir(parents=True);q.receipt.git(canon,'worktree','add','--detach',str(frozen),before_source['head']);q.receipt.git(canon,'worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen))
before=q.receipt.ident(frozen)
if not before['detached'] or before['status_porcelain'] or before['head']!=before_source['head']: raise RuntimeError('Exact frozen source not proved')
data={'status':'PREGATE_RUNNING_NO_HEAVY_LEG','label':label,'head':before['head'],'base':base,'frozen':str(frozen),'source':str(source),'before':before,'heavy_leg_launched':False}
q.receipt.write_json(output/'source.json',data)
r=q.run_logged(['C:/Python314/python.exe','-I',str(q.receipt.PREGATE),str(frozen),'--base',base],frozen,output,'pregate')
after=q.receipt.ident(frozen)
if not q.receipt.unchanged(before,after) or after['status_porcelain']: raise RuntimeError('Source identity changed during pre-gate')
data.update(status='PREGATE_GREEN_NO_HEAVY_LEG' if r.returncode==0 else 'PREGATE_RED_NO_HEAVY_LEG',exit=r.returncode,after=after,identity='PROVEN_CLEAN_AND_UNCHANGED')
if r.returncode==0:
 data['tool_selected_B']=q.receipt.selected_scope(r.stdout,'B',native=False);data['tool_selected_A']=q.receipt.selected_scope(r.stdout,'A',native=False)
for line in r.stdout.splitlines():
 if line.startswith('MYPY-COMPLETE-REPORT '):
  report=Path(line.removeprefix('MYPY-COMPLETE-REPORT ').strip()).resolve(strict=True)
  if not report.is_relative_to((canon/'.cache/integration/pregate-reports').resolve()) or report.is_symlink() or report.is_junction(): raise RuntimeError('Unexpected Mypy report destination')
  target=output/'mypy-report';target.mkdir()
  for path in report.iterdir():
   if not path.is_file() or path.is_symlink() or path.is_junction(): raise RuntimeError('Unexpected report entry')
   shutil.copyfile(path,target/path.name)
q.receipt.write_json(output/'source.json',data)
archive,digest=q.archive_logs(output,frozen,label);data.update(archive=str(archive),archive_sha256=digest)
gitdir=Path(q.receipt.git(frozen,'rev-parse','--absolute-git-dir').stdout.strip());lock=gitdir/'locked'
if f'Codex01a20b61 owned {label}' not in lock.read_text(encoding='utf-8'): raise RuntimeError('Owned lock identity changed')
marks=gitdir/'receipt-runs'
if marks.exists() and any(marks.iterdir()): raise RuntimeError('Receipt markers remain')
registered=[Path(line[9:]).resolve() for line in q.receipt.git(canon,'worktree','list','--porcelain').stdout.splitlines() if line.startswith('worktree ')]
if any(p!=frozen and frozen in p.parents for p in registered) or any(p.parent!=frozen for p in frozen.rglob('.git')): raise RuntimeError('Nested Git work retained')
q.receipt.git(canon,'worktree','unlock',str(frozen));q.receipt.git(canon,'worktree','remove',str(frozen))
if frozen.exists(): raise RuntimeError('Owned pre-gate worktree removal failed')
data['worktree_removed']=True;q.receipt.write_json(output/'result.json',data);q.receipt.write_json(area/'official-pregate-fb09.json',data)
print(json.dumps(data),flush=True)
raise SystemExit(r.returncode)

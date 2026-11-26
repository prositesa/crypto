"""Read-only assessment of existing receipts/source/OS owners; no unlock or receipt writes."""
from pathlib import Path
import ctypes, hashlib, importlib.util, json, sys
from ctypes import wintypes
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); L='DIAG-P5-CANCEL-MARKET-REPAIR-d341dd-FAILED2-B'; F=C/'.cache/integration/frozen'/L; D=C/'.cache/integration/p5-continuity-20261124/entry-cancel-market-race-20261126/receipt-readonly-assessment'; D.mkdir(exist_ok=False)
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path); o=importlib.util.module_from_spec(s); sys.modules[name]=o; s.loader.exec_module(o); return o
g=mod('d341_readonly_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); sys.path.insert(0,str(C/'_wf/claude-85437152')); wf=mod('d341_readonly_workflow',C/'_wf/claude-85437152/qualify.py')
paths={'canonical':C/'.cache/integration/receipts'/f'{L}.json','local':F/'.cache/linux-gate'/L/'receipt.json'}; rows={}; before={}
for name,p in paths.items():
 data=p.read_bytes(); before[name]=data; rows[name]=json.loads(data); (D/f'{name}.original.json').write_bytes(data)
gitdir=Path(g.git(F,'rev-parse','--absolute-git-dir')); marks=gitdir/'receipt-runs'; owners=[]
for p in marks.iterdir():
 assert not p.is_symlink() and p.is_file(); raw=p.read_bytes(); owners.append({'path':str(p),'sha256':hashlib.sha256(raw).hexdigest(),'value':json.loads(raw)}); (D/p.name).write_bytes(raw)
kernel=ctypes.WinDLL('kernel32',use_last_error=True); kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]; kernel.OpenProcess.restype=wintypes.HANDLE; kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]; kernel.GetExitCodeProcess.restype=wintypes.BOOL; kernel.CloseHandle.argtypes=[wintypes.HANDLE]
pids={rows['canonical']['child_pid'],rows['local']['child_pid']}; pids.update(x['value']['owner_pid'] for x in owners); states=[]
for pid in sorted(pids):
 assert type(pid) is int and pid>0; handle=kernel.OpenProcess(0x1000,False,pid)
 if not handle:states.append({'pid':pid,'openprocess_error':ctypes.get_last_error(),'handle_opened':False})
 else:
  try:
   code=wintypes.DWORD(); ok=kernel.GetExitCodeProcess(handle,ctypes.byref(code)); states.append({'pid':pid,'handle_opened':True,'exit_read':bool(ok),'exit':code.value if ok else None})
  finally:kernel.CloseHandle(handle)
lock=gitdir/'locked'; reason=lock.read_text() if lock.exists() else None; now=wf.receipt.ident(F); summary_path=F/'.cache/linux-gate'/L/'run-0001/summary.json'; summary=json.loads(summary_path.read_bytes()); (D/'summary.original.json').write_bytes(summary_path.read_bytes()); (D/'pytest-B.original.log').write_bytes(summary_path.with_name('pytest-B.log').read_bytes())
proof={'label':L,'canonical_state':rows['canonical']['state'],'local_state':rows['local']['state'],'local_identity':rows['local']['identity'],'both_initial_records_agree':all(rows['canonical'][k]==rows['local'][k] for k in ['label','worktree','command','before','scope','child_pid']),'local_original_after_matches_before':wf.receipt.unchanged(rows['local']['before'],rows['local']['after']),'source_at_assessment':now,'source_matches_original_local_after':wf.receipt.unchanged(rows['local']['after'],now),'git_common_dir':g.git(F,'rev-parse','--path-format=absolute','--git-common-dir'),'recorded_markers':owners,'process_query_results':states,'lock_reason':reason,'actual_inner_summary':summary,'original_receipts_changed':False,'markers_locks_or_worktree_changed':False,'qualification':'NO_NEW_ACCEPTANCE_OR_RECONSTRUCTED_RECEIPT','original_auto_review_rejection':'Canonical receipt publication and marker/lock release were rejected due to insufficient trusted proof after unprivileged safe.directory refusal. This assessment only preserves/reads original state.'}
for name,p in paths.items():assert p.read_bytes()==before[name]
(D/'assessment.json').write_text(json.dumps(proof,indent=2)+'\n'); print(json.dumps(proof))

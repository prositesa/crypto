"""DISABLED: rejected recovery was never executed; original wrapper completed normally."""
raise SystemExit("SUPERSEDED_UNEXECUTED_RECOVERY_DO_NOT_RUN")
"""Publish an existing actual terminal receipt; never reconstruct its missing after/result."""
from pathlib import Path
import ctypes, hashlib, importlib.util, json, sys
from ctypes import wintypes
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); L='DIAG-P5-CANCEL-MARKET-REPAIR-d341dd-FAILED2-B'; H='d341dd06e47a0fdbcb4fb831d9f7943a0684cb91'; F=C/'.cache/integration/frozen'/L; O=C/'.cache/integration/p5-continuity-20261124/writer-cost-baseline'/L; D=O/'original-terminal-publication-repair'
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path); o=importlib.util.module_from_spec(s); sys.modules[name]=o; s.loader.exec_module(o); return o
g=mod('d341_receipt_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); sys.path.insert(0,str(C/'_wf/claude-85437152')); wf=mod('d341_receipt_workflow',C/'_wf/claude-85437152/qualify.py')
canonical=C/'.cache/integration/receipts'/f'{L}.json'; local=F/'.cache/linux-gate'/L/'receipt.json'; a=canonical.read_bytes(); b=local.read_bytes(); old=json.loads(a); actual=json.loads(b)
if old['state']=='TERMINAL':
 assert old['identity']=='PROVEN_CLEAN_AND_UNCHANGED'; print('ALREADY_TERMINAL_NO_RECONSTRUCTION'); raise SystemExit
assert old['state']=='RUNNING' and old['after'] is None and actual['state']=='TERMINAL' and actual['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and actual['exit']==1
for key in ['label','worktree','command','before','scope','child_pid']:
 assert old[key]==actual[key],key
assert actual['label']==L and actual['before']['head']==H and actual['after']['head']==H and actual['scope']=='DIAGNOSTIC_NOT_QUALIFYING' and Path(actual['worktree']).resolve()==F.resolve()
assert wf.receipt.unchanged(actual['before'],actual['after']) and not actual['after']['status_porcelain']
now=wf.receipt.ident(F); assert wf.receipt.unchanged(actual['after'],now) and not now['status_porcelain']
summary=json.loads((F/'.cache/linux-gate'/L/'run-0001/summary.json').read_text()); assert summary['head']==H and summary['verdict']=='RED' and summary['steps']['pytest-B']['report']['outcomes']=={'failed':1,'passed':1}
gitdir=Path(g.git(F,'rev-parse','--absolute-git-dir')); marks=gitdir/'receipt-runs'; marker_paths=list(marks.iterdir()); assert len(marker_paths)<=1
kernel=ctypes.WinDLL('kernel32',use_last_error=True); kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]; kernel.OpenProcess.restype=wintypes.HANDLE; kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]; kernel.GetExitCodeProcess.restype=wintypes.BOOL; kernel.CloseHandle.argtypes=[wintypes.HANDLE]
def dead(pid):
 assert type(pid) is int and pid>0; handle=kernel.OpenProcess(0x1000,False,pid)
 if not handle:
  error=ctypes.get_last_error(); assert error==87,('PROCESS_UNREADABLE_NOT_ABSENT',pid,error); return {'pid':pid,'state':'ABSENT_ERROR_INVALID_PARAMETER'}
 try:
  code=wintypes.DWORD(); assert kernel.GetExitCodeProcess(handle,ctypes.byref(code)); assert code.value!=259,('ACTUAL_PROCESS_STILL_ACTIVE',pid); return {'pid':pid,'state':'EXITED','exit':code.value}
 finally:kernel.CloseHandle(handle)
processes=[dead(actual['child_pid'])]; mark_bytes={}
for p in marker_paths:
 assert not p.is_symlink() and p.is_file() and p.name.startswith(L+'-') and p.resolve().parent==marks.resolve(); raw=p.read_bytes(); value=json.loads(raw); assert value['child_pid']==actual['child_pid'] and p.name==L+'-'+str(value['owner_pid']); processes.append(dead(value['owner_pid'])); mark_bytes[p]=raw
lock=gitdir/'locked'; locked=lock.exists()
if locked:assert lock.read_text().strip()=='receipt run '+L
assert not D.exists(); D.mkdir(); (D/'canonical-running.original.json').write_bytes(a); (D/'local-terminal.original.json').write_bytes(b)
proof={'label':L,'head':H,'action':'PUBLISH_EXISTING_ACTUAL_LOCAL_TERMINAL_RECEIPT','canonical_initial_sha256':hashlib.sha256(a).hexdigest(),'original_local_terminal_sha256':hashlib.sha256(b).hexdigest(),'after_identity_and_result_reconstructed':False,'publication_cause':'UNKNOWN_NOT_ASSUMED','processes':processes,'source_at_recovery':now,'qualification':'DIAGNOSTIC_ONLY_NOT_PHASE_ACCEPTANCE','original_actual_outcomes':summary['steps']['pytest-B']['report']['outcomes']}
(D/'before.json').write_text(json.dumps(proof,indent=2)+'\n'); assert canonical.read_bytes()==a and local.read_bytes()==b
# Publish the already-written original after identity/result without modifying it.
wf.receipt.write_json(canonical,actual)
for p,raw in mark_bytes.items():
 assert p.read_bytes()==raw; (D/p.name).write_bytes(raw); p.unlink()
assert not list(marks.iterdir())
if locked:g.runner(['git','-C',str(C),'worktree','unlock',str(F)])
actual['worktree_lock']='released'
for path in [local,canonical]:wf.receipt.write_json(path,actual)
assert json.loads(canonical.read_bytes())==actual and not lock.exists(); proof['canonical_terminal_published']=True; proof['only_original_recorded_dead_owner_marker_removed']=len(mark_bytes); proof['owned_lock_released']=True; (D/'result.json').write_text(json.dumps(proof,indent=2)+'\n'); print(json.dumps(proof))

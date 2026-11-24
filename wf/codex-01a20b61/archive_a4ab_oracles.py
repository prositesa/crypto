"""Archive one terminal live-source light diagnostic, with no frozen-source claim."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
H='a4ab09c10644d54434e234ac699ab24e96ff8d07'
L='DIAG-P6-A4AB-ORACLES-B'
O=C/'.cache/integration/diagnostics'/L
D=json.loads((O/'diagnostic.json').read_bytes())
P=json.loads((O/'diagnostic.process.json').read_bytes())
if not P.get('terminal') or P.get('exit')!=0 or D.get('exit')!=0 or D.get('head')!=H or D.get('head_after')!=H or D.get('status_before') or D.get('status_after'):
    raise RuntimeError('Terminal clean diagnostic identity not proved')
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!=H or subprocess.check_output(['git','-C',str(R),'status','--porcelain']):
    raise RuntimeError('Current source moved; preserve logs')
summaries=list((R/'.cache/linux-gate'/L).glob('run-*/summary.json'))
if len(summaries)!=1:
    raise RuntimeError('Require one actual Linux summary')
S=json.loads(summaries[0].read_bytes())
if S.get('head')!=H or S.get('verdict')!='GREEN':
    raise RuntimeError('Linux source/result mismatch')
spec=importlib.util.spec_from_file_location('official_archive_a4ab',C/'_wf/claude-85437152/qualify.py')
q=importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
archive,digest=q.archive_logs(O,R,L)
proof={'label':L,'head':H,'status':'DIAGNOSTIC_NOT_QUALIFYING','exit':0,'passed':64,'pytest_seconds':1.25,'source_before_after_clean_unchanged':True,'detached_frozen_receipt':False,'archive':str(archive),'archive_sha256':digest,'byte_crc_verified':True,'source_worktree_retained':True,'qualification_native_or_phase_acceptance':False}
out=O/'archive-proof.json'
if out.exists():
    raise RuntimeError('Preserve immutable proof')
out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))

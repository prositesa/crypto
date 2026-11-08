from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
P=Q/'NATIVE_ALLOCATION_REMAINING_TEST_DRAFT.py'
PY=Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe')
raw=P.read_bytes();(Q/'REMAINING_DRAFT_BEFORE_IMPORT_FORMAT.bin').write_bytes(raw)
cmd=[str(PY),'-m','ruff','check','--fix','--select','I',
     '--stdin-filename','tests/unit/sim/test_native_allocation.py','-']
r=subprocess.run(cmd,cwd=W,input=raw,capture_output=True,check=False)
assert r.returncode==0,r.stderr
ast.parse(r.stdout.decode('utf-8'));P.write_bytes(r.stdout)
cmd=[str(PY),'-m','ruff','check',
     '--stdin-filename','tests/unit/sim/test_native_allocation.py','-']
r=subprocess.run(cmd,cwd=W,input=P.read_bytes(),capture_output=True,check=False)
(Q/'REMAINING_DRAFT_RUFF_AS_TEST.log').write_bytes(r.stdout+r.stderr)
print((r.stdout+r.stderr).decode('utf-8'))
assert r.returncode==0
env=dict(os.environ,MYPYPATH=str(W/'src'),PYTHONUTF8='1')
r=subprocess.run([str(PY),'-m','mypy','--config-file',str(W/'pyproject.toml'),str(P)],
                 cwd=W,env=env,capture_output=True,check=False)
(Q/'REMAINING_DRAFT_MYPY.log').write_bytes(r.stdout+r.stderr)
print((r.stdout+r.stderr).decode('utf-8'))
assert r.returncode==0
proof={'status':'IGNORED_DRAFT_STATIC_ONLY_NOT_TRACKED_NOT_RUN',
       'sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'cases':5,
       'qualification':'Ruff stdin logical test filename/mypy; no target import or execution',
       'initial':'Ruff called directly on ignored .cache path applied product-only assert/magic/namespace rules; wrong logical target, not source/native failure; corrected via --stdin-filename without changing any rule or oracle',
       'scope':'Funding once/executed principal; original computed liquidation; actual synthetic bankruptcy ordinary/gap; original outer recording rollback plus same-id retry',
       'integration':'Already leased new test_native_allocation only, remove its self-helper import when appending. Current tracked b431 remains frozen; no product delta proposed.'}
(Q/'REMAINING_DRAFT_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))

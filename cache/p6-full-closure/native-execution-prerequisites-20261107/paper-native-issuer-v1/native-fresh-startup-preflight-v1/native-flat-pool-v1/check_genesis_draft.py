from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
P=Q/'FRESH_GENESIS_POSITIVE_DRAFT.py'
PY=Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe')
raw=P.read_bytes();ast.parse(raw.decode('utf-8'))
cmd=[str(PY),'-m','ruff','check','--stdin-filename',
     'tests/unit/service/test_native_paper_fresh_bootstrap.py','-']
r=subprocess.run(cmd,cwd=W,input=raw,capture_output=True,check=False)
(Q/'GENESIS_DRAFT_RUFF.log').write_bytes(r.stdout+r.stderr)
print((r.stdout+r.stderr).decode('utf-8'));assert r.returncode==0
env=dict(os.environ,MYPYPATH=str(W/'src'),PYTHONUTF8='1')
r=subprocess.run([str(PY),'-m','mypy','--config-file',str(W/'pyproject.toml'),str(P)],
                 cwd=W,env=env,capture_output=True,check=False)
(Q/'GENESIS_DRAFT_MYPY.log').write_bytes(r.stdout+r.stderr)
print((r.stdout+r.stderr).decode('utf-8'));assert r.returncode==0
proof={'status':'IGNORED_GENUINE_GENESIS_POSITIVE_DRAFT_STATIC_ONLY_NO_IMPORT_OR_RUN',
       'sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'cases':1,
       'source':'Currentcoherent940/a48 dependency; native Rootfunding firstwire+fourconnection+16domain21PASS reused, not wholefundinggate',
       'stack':'Actual HTTPX2/WebSocket/SystemClock/Source +original calibration-before-Hub, actual owned risk-listing read and measured REST RTT; no installed samples/DTO/guard replacement',
       'target':'Existing once-open runtime actual closed source -> original GENESIS commitReturn before original riskInitializeStart -> original sameWriter history; one10000seedpool/no postedprincipal/unsetlever, UNRESTORED noS9',
       'monitor':'Two fixed original CodeObjects only; local PY_RETURN/PY_START, bounded8events, unconditional restore; no locals/arguments/product override',
       'not_covered':'ENTRY/defaultfactory/finalPaperClock, nonflatrestore, observercancel/epoch/source-close negatives remain OPEN; author firstpositive then actual controls without weakening original currentness',
       'next':'Integrate same leased whole fresh-bootstrap test after current940PG/native12 isolated freeze; preserve all old22 bodies/current source. Run only after Root actualsource review/resource coordination.'}
(Q/'GENESIS_DRAFT_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))

"""Scoped Windows verification: explicit worktree module roots and saved raw evidence."""
from pathlib import Path
import contextlib
import hashlib
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
sys.path[:0]=[str(WT/'src'),str(WT)]
os.chdir(WT)
label=sys.argv[1]
out=Path(__file__).parent/label
out.mkdir(exist_ok=False)
code=99
with (out/'run.log').open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
    import pytest
    import trader_domain.risk_aggregate as aggregate
    import trader_domain.risk_evaluate as evaluate
    import trader_domain.risk_verify as verify
    for module in [aggregate,evaluate,verify]:
        p=Path(module.__file__).resolve()
        assert p.is_relative_to(WT/'src')
        print(json.dumps({'module':module.__name__,'file':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}),flush=True)
    code=int(pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(out/'temp'),'--junitxml='+str(out/'results.xml'),*sys.argv[2:]]))
receipt={'exit':code,'label':label,'selectors':sys.argv[2:],'worktree':str(WT),'python':sys.version,'log_sha256':hashlib.sha256((out/'run.log').read_bytes()).hexdigest()}
(out/'result.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps(receipt))
sys.exit(code)

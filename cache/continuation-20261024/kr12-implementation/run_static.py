"""Run only the KR12 claimed paths and save exact tool outcomes."""
from pathlib import Path
import subprocess
import sys
import json
import hashlib

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
PATHS=['src/trader_domain/'+name+'.py' for name in ('risk_inputs','risk_aggregate','risk_book','risk_evaluate','risk_verify','risk_state')]+['src/trader/risk/inputs.py','src/trader/risk/settlement.py']+['tests/unit/risk/'+name+'.py' for name in ('test_kr12_aggregate','test_kr12_composition','test_engine_gate_properties','test_engine_limit_properties','test_risk_math_properties')]
out=Path(__file__).parent/sys.argv[1]
out.mkdir(exist_ok=False)
actions={'imports':['ruff','check','--fix','--select','I,F401'],'format':['ruff','format'],'lint':['ruff','check'],'format-check':['ruff','format','--check'],'mypy':['mypy']}
result={}
for label in sys.argv[2:]:
    command=[sys.executable,'-m',*actions[label],*PATHS]
    done=subprocess.run(command,cwd=WT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    log=out/(label+'.log')
    log.write_bytes(done.stdout)
    result[label]={'exit':done.returncode,'command':command,'log':str(log),'sha256':hashlib.sha256(done.stdout).hexdigest()}
    print(label,done.returncode,done.stdout.decode('utf-8',errors='replace'))
(out/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')

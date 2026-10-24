"""Static-only exact source/accepted-kernel inventory for original KR12 proposals."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
need={'src/trader_domain/risk_aggregate.py':{'pool_equity_agg','pool_equity_last'},'src/trader_domain/risk_evaluate.py':{'settlement','evaluate','evaluate_gates'},'src/trader_domain/settlement.py':{'basis_state'}}
result={}
for path,names in need.items():
    data=(WT/path).read_text(encoding='utf-8')
    result[path]=[{'name':node.name,'line':node.lineno,'source':ast.get_source_segment(data,node)} for node in ast.walk(ast.parse(data)) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names]
accepted=ROOT/'.cache/continuation-20261024/h4-execution/acceptance/first990.json'
content=json.loads(accepted.read_text())
rows=[r for r in content['kill_table'] if r.get('path')=='src/trader_domain/settlement.py']
result['accepted_settlement_kernel']={'path':str(accepted),'sha256':hashlib.sha256(accepted.read_bytes()).hexdigest(),'rows':rows}
out=Path(__file__).parent/'mutation-source-inspection.json'
out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
for path,items in result.items():
    if path!='accepted_settlement_kernel':
        for row in items:
            print(path,row['name'],row['line'],row['source'])
print('ACCEPTED_SETTLEMENT_ROWS',json.dumps(rows))

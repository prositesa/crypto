from pathlib import Path
import ast
import json

root=Path('C:/Users/NSDAA/CRYPTO')
graph={}
for name in ['market_quality.py','market_models.py','exchange_models.py','venues.py','risk_codes.py']:
 module=ast.parse((root/'src/trader_domain'/name).read_text(encoding='utf-8'))
 graph[name]=[node.module for node in module.body if isinstance(node,ast.ImportFrom) and node.module and node.module.startswith('trader_domain')]
print(json.dumps({'existing_dependency_graph':graph},indent=2))
p=root/'.claude/worktrees/codex-p5-e1-vocabulary/tests/unit/execution/test_write_outcome.py'
module=ast.parse(p.read_text(encoding='utf-8'))
print(json.dumps({'new_test_functions':[{ 'name':node.name,'line':node.lineno,'end':node.end_lineno} for node in module.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))]},indent=2))
out=root/'.cache/continuation-20261024/phase5-continuation/E1-outcomes/root-source-review-r1'
out.mkdir(exist_ok=True)
p=out/'review.json'
if not p.exists():
 receipt={'reviewer':'ROOT independent of MV sixpath author; ROOT owns Glossary separately','reviewed_source_receipt_sha256':'522d6427a39b38843dd9c0679838c01b0b7b9ccd52d1f0b3a247a84904cdceaa','source_outcomes_sha256':'ec331c7105fa2c7c3c88011fafd46028028502a958f1a555264f826b24c40bd9','status':'REPAIR_REQUIRED_BEFORE_CHECKPOINT','findings':[{'priority':'P1','issue':'Native HTTP418 ban metadata is dropped on unknown body/code/message paths; stop_all_requests becomes False','required':'Preserve independently validated native status while retaining INDETERMINATE and no body echo; add malformed/SENT cases'},{'priority':'P2','issue':'Explicit success values zero/null/string false are accepted because only identity False is rejected','required':'If success is present require native True; unsupported shapes INDETERMINATE with direct tests'}],'source_test_runs':0,'new_mutants':0,'full_phase_acceptance':False}
 p.write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')

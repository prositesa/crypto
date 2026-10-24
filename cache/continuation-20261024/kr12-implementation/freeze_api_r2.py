"""Immutable KR12 review snapshot and append-only property AST proof."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
OUT=Path(__file__).parent/'api-r2'
OUT.mkdir(exist_ok=False)
files=['src/trader_domain/'+name+'.py' for name in ('risk_inputs','risk_aggregate','risk_book','risk_evaluate','risk_verify','risk_state')]+['src/trader/risk/inputs.py','src/trader/risk/settlement.py']+['tests/unit/risk/'+name+'.py' for name in ('test_kr12_aggregate','test_kr12_composition','test_engine_gate_properties','test_engine_limit_properties','test_risk_math_properties')]
pins={}
for relative in files:
    data=(WT/relative).read_bytes()
    target=OUT/'source'/relative
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(data)
    pins[relative]=hashlib.sha256(data).hexdigest()
proof={}
for relative in files[-3:]:
    old=subprocess.run(['git','show','7c821ff47ff7e9677e1f2b505421b06f63bb7d3f:'+relative],cwd=WT,stdout=subprocess.PIPE,check=True).stdout
    before=ast.parse(old)
    after=ast.parse((WT/relative).read_bytes())
    matches=[ast.dump(node,include_attributes=False)==ast.dump(after.body[index],include_attributes=False) for index,node in enumerate(before.body)]
    assert all(matches),relative
    proof[relative]={'original_top_level_nodes':len(matches),'all_original_nodes_unchanged':True,'appended_nodes':len(after.body)-len(before.body),'old_sha256':hashlib.sha256(old).hexdigest()}
result={'status':'IMMUTABLE_API_R2_SOURCE_REVIEW_DRAFT_NOT_ACCEPTANCE','pins':pins,'property_append_proof':proof,'flow_contract':{'reference_flow':'worst-case approval-equity delta, native KR1 FLOW law unchanged','unit_flow':'p_last/par trip-equity delta','venue_flow':'actual USD collateral delta','neutrality':'approval-projection R-E and trip NAV/DD each neutral; stored trip ledger R-E changes by reference_flow-unit_flow'},'fixed_peer_findings':['signed negative account equity retained in trip projection, only final RiskObservation clamps','independent fresh account AND LIVE venue-state predicate','explicit conservative complete observation preserves unrelated held faults','globally configured FX port/terms omitted from old no-Kraken packet/hash'],'checks':[str(p.relative_to(ROOT)).replace('\\','/') for p in Path(__file__).parent.glob('*/result.json')],'pending':['static cleanup/type verification ongoing','additional CAS/fault controls and original14 mutation campaign','independent final review and native Linux acceptance']}
(OUT/'receipt.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(OUT/'receipt.json'),'sha256':hashlib.sha256((OUT/'receipt.json').read_bytes()).hexdigest(),'property_original_ASTs_unchanged':proof}))

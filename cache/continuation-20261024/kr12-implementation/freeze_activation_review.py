"""Source-only final activation delta, immutable reviewer inputs and original helper proof."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
WT=ROOT/'.claude/worktrees/codex-kr12-aggregate'
OUT=Path(__file__).parent/(sys.argv[1] if len(sys.argv)>1 else 'api-r4')
OUT.mkdir(exist_ok=False)
pins={}
for path in json.loads((Path(__file__).parent/'api-r3/receipt.json').read_text())['pins']:
    data=(WT/path).read_bytes()
    target=OUT/'source'/path
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(data)
    pins[path]=hashlib.sha256(data).hexdigest()
path='src/trader_domain/risk_aggregate.py'
before=ast.parse(subprocess.check_output(['git','show','68e37884d:'+path],cwd=WT))
after=ast.parse((WT/path).read_bytes())
old={node.name:node for node in before.body if isinstance(node,(ast.FunctionDef,ast.ClassDef))}
new={node.name:node for node in after.body if isinstance(node,(ast.FunctionDef,ast.ClassDef))}
assert all(ast.dump(node)==ast.dump(new[name]) for name,node in old.items())
selection=json.loads((Path(__file__).parent/'api-r3/native-selection.json').read_text())
selection.append('tests/unit/risk/test_risk_math_properties.py::test_kr12_activation_keeps_the_independent_reference_and_trip_nav_laws')
proof={}
for relative in set(selector.split('::')[0] for selector in selection[2:]):
    oldtree=ast.parse(subprocess.check_output(['git','show','7c821ff47ff7e9677e1f2b505421b06f63bb7d3f:'+relative],cwd=WT))
    newtree=ast.parse((WT/relative).read_bytes())
    assert all(ast.dump(node)==ast.dump(newtree.body[index]) for index,node in enumerate(oldtree.body))
    proof[relative]={'old_AST_nodes_unchanged':len(oldtree.body),'appended_nodes':len(newtree.body)-len(oldtree.body)}
result={'status':'FROZEN_SOURCE_FOR_INDEPENDENT_ACTIVATION_REVIEW_NATIVE_PENDING','pins':pins,'aggregate_existing_top_level_function_and_class_ASTs_unchanged':len(old),'new_functions':sorted(new.keys()-old.keys()),'property_append_proof':proof,'native_selection':selection,'activation_authority_precondition':'Only financial projection. No repository state slot creation/removal or activation authorization; configured native state slots remain original owner authority. State CAS still rejects missing/foreign slots.','new_controls':['configured-only and stored-only account completeness','native USDT wallet haircut flow and no R revaluation','activation golden198.72936USD/199aggregate and UNKNOWN first/existing aggregate','MVP6 independent Fraction reference/unit law and MVP8 exposure inequality']}
(OUT/'receipt.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(OUT/'native-selection.json').write_text(json.dumps(selection,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(OUT/'receipt.json'),'sha256':hashlib.sha256((OUT/'receipt.json').read_bytes()).hexdigest(),'aggregate_sha':pins[path],'old_helper_ASTs_unchanged':len(old)}))

import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
head='96538f3c0780fa56543802e923533cb10c9c98d0'
scope=json.loads((Q/'ABSENCE6_SCOPE.json').read_text(encoding='utf-8'));scope['head']=head;scope['grade']='ROOT_RELEASED_MEASURED_SETUP_CORRECTION_FAILED1_PLUS_UNRUN5';scope['test_sha256']=hashlib.sha256((WT/'tests/unit/execution/test_position_absence_cut.py').read_bytes()).hexdigest()
scope['preserved']='Originalsixselectors/IDs/order/time/Count/oracles held; pairedLIVEbooktestdata corrected, allproduct536unchanged; no rawhostproductcause yet.'
tree=ast.parse((WT/'tests/unit/execution/test_position_absence_cut.py').read_text(encoding='utf-8'))
for selector in scope['literal_selectors_in_order']:
    name=selector.split('::')[1].split('[')[0];assert any(getattr(n,'name',None)==name for n in tree.body)
(Q/'ABSENCE6B_SCOPE.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
qual=(Q/'QUALIFY_NEXT.py').read_text(encoding='utf-8').replace("Q/'NATIVE_SCOPE.json'","Q/'ABSENCE6B_SCOPE.json'").replace("Q/'NEXT_INPUTS.json'","Q/'ABSENCE6B_HELPERS.json'")
(Q/'QUALIFY_ABSENCE6B.py').write_text(qual,encoding='utf-8')
run=(Q/'RUN20.py').read_text(encoding='utf-8').replace('b31a4cd2c6050544d2e6b5c681a8206f3afa4522',head).replace('SOURCE-QUERY-ORAC20-b31a','SOURCE-ABSENCE6B-96538').replace('SUP5_PG_RECEIPT','SUP9_PG_RECEIPT').replace('SCOPE20.json','ABSENCE6B_SCOPE.json').replace('SCOPE20_INPUTS.json','ABSENCE6B_HELPERS.json').replace('ORAC20_','ABSENCE6B_').replace('ROOT_RELEASED_CHANGED18_GUARD_ORACLES_PLUS_ORIGINAL_POSITIVE2_ONLY','ROOT_RELEASED_ORIGINAL_ABSENCE_CONSUMER_FAILED1_UNRUN5_ONLY')
(Q/'RUN_ABSENCE6B.py').write_text(run,encoding='utf-8');print('Prepared6 failed1+unrun5 positiveoffsetFIRST, nativehelduntilRootrelease')

import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
head='b31a4cd2c6050544d2e6b5c681a8206f3afa4522'
nodes=[
 ('tests/unit/service/test_native_recon_adoption.py','test_native_query_fill_reception_is_separate_from_order_time_and_association_is_once',2),
 ('tests/unit/execution/test_ownership_supplier.py','test_actual_query_order_history_refuses_audited_donated_successors',18)]
selectors=[];details=[]
for path,name,count in nodes:
    tree=ast.parse((WT/path).read_text(encoding='utf-8'))
    node=next(n for n in tree.body if getattr(n,'name',None)==name)
    p=[d for d in node.decorator_list if isinstance(d,ast.Call)and isinstance(d.func,ast.Attribute)and d.func.attr=='parametrize']
    assert len(p)==1
    assert ast.literal_eval(p[0].args[0])!='request'
    ids=ast.literal_eval(p[0].args[1]);assert len(ids)==count
    selectors.append(path+'::'+name)
    details.append({'selector':selectors[-1],'cases':count,'literal_ids':ids,'ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()})
scope={'grade':'ROOT_RELEASED_AFFECTED_LITERAL_SCOPE_AST_ONLY_NOT_NATIVE','head':head,'literal_selectors_in_order':selectors,'scope_cases':20,'details':details,'not_rerun':'Priorf1 healthy4/physical5/oldABI1 nativePASS inputsunchanged; no replay. Changednegative18 priorgenericPASSdoesnotproveguard. Originallyunrunearliestseparateonlyafter20actualPASS.'}
(Q/'SCOPE20.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
qual=(Q/'QUALIFY_NEXT.py').read_text(encoding='utf-8').replace("Q/'NATIVE_SCOPE.json'","Q/'SCOPE20.json'").replace("Q/'NEXT_INPUTS.json'","Q/'SCOPE20_INPUTS.json'")
(Q/'QUALIFY20.py').write_text(qual,encoding='utf-8')
print('Validated20 literalcases positiveFalse/True thennegative18; qualifierprepared')

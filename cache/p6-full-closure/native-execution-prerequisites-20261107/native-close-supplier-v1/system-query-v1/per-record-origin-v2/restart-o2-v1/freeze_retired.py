import ast
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q=Path(__file__).parent
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
assert head=='2b86241c37c6e2f934fb6c51f6fc3d15a0c748d9'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=root)
log=q/'PREGATE_2B862_RETIRED.log'
assert 'PREGATE GREEN (static)' in log.read_text(encoding='utf-8')
label='tests/unit/service/test_native_system_query.py'
tree=ast.parse((root/label).read_text(encoding='utf-8'))
names={'test_original_engine_restart_reads_actual_v2_without_reissuing_dispatch','test_actual_recovery_read_cannot_be_copied_transferred_or_used_for_tx2','test_original_recovery_read_retains_physical_result_without_late_permission','test_changed_original_reap_property_never_executes_getter_or_drops_actual_task'}
selectors=[]
for node in tree.body:
    if isinstance(node,ast.FunctionDef) and node.name in names:
        cases=1
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                assert 'request' not in ast.literal_eval(dec.args[0]).split(',')
                cases*=len(ast.literal_eval(dec.args[1]))
        selectors.append({'selector':label+'::'+node.name,'literal_cases':cases})
assert sum(s['literal_cases'] for s in selectors)==8
files={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in ['src/trader/store/repos/system_orders.py','src/trader/store/journal_db.py','src/trader/sys/service/oms_runtime.py',label]}
data={'head':head,'clean':True,'scope':'SOURCE/static only; actual original Engine producer failure unresolved, new8 native UNRUN, Claude resources HOLD',
      'source_sha256':files,'pg':{'path':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'exit_code':0,'affected_paths':159},
      'selectors':selectors,'literal_case_count':8,'review_proof':str(q/'RETIRED_TASK_SOURCE_PROOF.json'),
      'normal_physical_truth_order_proof':str(q/'REAP_PHYSICAL_TRUTH_ORDER_PROOF.json'),
      'native':'UNRUN/no dispatch by owner; not factory/phase acceptance'}
(q/'FROZEN_RESTART8_SOURCE_READY.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
p=root/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8').replace('Next current uniquePG and Root coordinated native after Claude resources release;','Current clean2b HOST PG74465 terminal0 GREEN159, unique PREGATE_2B862_RETIRED.log; FROZEN_RESTART8_SOURCE_READY.json pins exact head/4files/literal8/nativeUNRUN. AST proof confirms original physical predicate inputs disjoint from intervening synchronous original logical map clear, no await; normal close truth/order preserved. Next Root coordinated native after Claude resources release;')
p.write_text(s,encoding='utf-8')
print(json.dumps(data['pg']))

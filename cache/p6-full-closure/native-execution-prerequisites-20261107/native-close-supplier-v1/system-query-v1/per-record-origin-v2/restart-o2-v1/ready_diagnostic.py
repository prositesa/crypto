import ast
import hashlib
import json
import subprocess
from pathlib import Path
q=Path(__file__).parent
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
assert head=='12bb7c0d7a4ad8405a986500187f92c82720f387'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=root)
log=q/'PREGATE_12BB_DIAGNOSTIC.log'
assert 'PREGATE GREEN (static)' in log.read_text(encoding='utf-8')
source=json.loads((q/'FAILURE_DIAGNOSTIC_SOURCE_PROOF.json').read_text(encoding='utf-8'))
label='tests/unit/service/test_native_system_query.py'
assert hashlib.sha256((root/label).read_bytes()).hexdigest()==source['current_test_sha256']
for path,names in [('src/trader/execution/engine.py',{'_submit_system','_system_record'}),('src/trader_domain/binance_write.py',{'build_write_request','_native','request_kind','_params','_new_params','_stp','_gate_shape','_order_params','_number'})]:
    old=ast.parse(subprocess.check_output(['git','show','e1e68201b:'+path],cwd=root).decode('utf-8'))
    new=ast.parse((root/path).read_text(encoding='utf-8'))
    def selected(tree):
        return {n.name:ast.dump(n,include_attributes=False) for n in ast.walk(tree) if isinstance(n,ast.FunctionDef|ast.AsyncFunctionDef) and n.name in names}
    assert selected(old)==selected(new) and set(selected(new))==names
ready={'head':head,'clean_before_after_pg':True,'scope':'ONE diagnostic only; no production/native/performance acceptance',
       'selector':source['selector'],'literal_cases':1,'whole_test_inverse':source,
       'pg':{'path':str(log),'sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'exit_code':0,'affected_paths':159},
       'fixed_original_code_asts_exact_e1':True,'product':'exact64e5 source WIP; O2 actual controls UNRUN; diagnostic stops before native issuance if original refusal repeats',
       'alternative_e1_test_only_patch':str(q/'E1_DIAGNOSTIC_TEST_ONLY.patch'),
       'native_dispatch':'Root only; no native launched by owner'}
(q/'FAILURE_DIAGNOSTIC_NATIVE_READY.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
p=root/'docs/HANDOFF.md'
text=p.read_text(encoding='utf-8').replace('current new-test input PG qualification next.','fresh clean12bb HOST PG61686 exit0 GREEN159, unique PREGATE_12BB_DIAGNOSTIC.log SHAa8c9b749; fixed original11 code ASTs exacte1. FAILURE_DIAGNOSTIC_NATIVE_READY.json freezes one selector, native UNRUN/Root queue only.')
p.write_text(text,encoding='utf-8')
print(json.dumps(ready['pg']))

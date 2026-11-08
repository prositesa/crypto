import ast
import hashlib
import json
import subprocess
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q=Path(__file__).parent
parent=q.parent
base='ee18f90b9'
path='tests/unit/service/test_native_system_query.py'
old=subprocess.check_output(['git','show',f'{base}:{path}'],cwd=root).decode('utf-8')
raw=(root/path).read_bytes();new=raw.decode('utf-8')
old_error='^ASYNC_OMS_ENGINE_BINDING_CHANGED$'
new_error='^ASYNC_OMS_ACTUAL_SYSTEM_PORT_REQUIRED$'
assert new.count(new_error)==1
restored=ast.parse(new)
class Inverse(ast.NodeTransformer):
 def visit_Constant(self,node):
  if node.value==new_error:node.value=old_error
  return node
assert ast.dump(Inverse().visit(restored),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
assert subprocess.check_output(['git','diff','--name-only',base],cwd=root,text=True,encoding='utf-8').splitlines()==[path]
assert subprocess.check_output(['git','diff','--name-only','30d44a693','--','src'],cwd=root)==b''
runtime=ast.parse((root/'src/trader/sys/service/oms_runtime.py').read_text(encoding='utf-8'))
cls=next(n for n in runtime.body if isinstance(n,ast.ClassDef) and n.name=='AsyncOmsRuntime')
methods={n.name:n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert 'engine._native_system_emitter' in ast.unparse(methods['_ports'])
enter=methods['enter_system']
calls=[n for n in ast.walk(enter) if isinstance(n,ast.Call)]
guard=next(n for n in calls if isinstance(n.func,ast.Name) and n.func.id=='_SYSTEM_CHECK_PORTS')
actual_enter=next(n for n in calls if isinstance(n.func,ast.Attribute) and n.func.attr=='_enter')
assert guard.lineno<actual_enter.lineno
check=methods['_check_system_ports']
assert new_error.strip('^$') in ast.unparse(check)
assert 'self._ports(engine)' in ast.unparse(check) and 'captured' in ast.unparse(check)
engine=ast.parse((root/'src/trader/execution/engine.py').read_text(encoding='utf-8'))
ecls=next(n for n in engine.body if isinstance(n,ast.ClassDef) and n.name=='ExecEngine')
submit=next(n for n in ecls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='submit_system')
assert ast.unparse(submit).index('settlement.enter_system(self)')<ast.unparse(submit).index('await self._submit_system(')
selector=path+'::test_original_system_engine_refuses_another_real_actor_emitter_before_tx1'
f=next(n for n in ast.parse(new).body if isinstance(n,ast.FunctionDef) and n.name==selector.split('::')[1])
assert not f.decorator_list
assert not subprocess.check_output(['git','diff','--name-only','30d44a693','--','tests/unit/store/test_system_order_snapshots.py'],cwd=root)
previous=json.loads((parent/'ROOT_REMAIN37_RESULT.json').read_text(encoding='utf-8'))
later=json.loads((parent/'ROOT_UNRUN26_RESULT.json').read_text(encoding='utf-8'))
assert previous['report']['outcomes']=={'failed':1,'passed':10}
assert previous['report']['failures'][0]['id']==selector
assert later['pass']==26 and later['restart8_and_metadata3_included'] is True
(q/'FAILED_ONLY_SELECTOR.json').write_text(json.dumps([selector],indent=2)+'\n',encoding='utf-8')
r={'grade':'TESTONLY_EXACT_EARLIER_GUARD_ORACLE_SOURCE_PROOF','base':base,'product_source':'2ef10fc81800dd0a4bb853a493a81e55327d7ec4','test_sha256':hashlib.sha256(raw).hexdigest(),'whole_module_inverse':'EXACT after only anchored error string restoration; all old payload/assertion/cleanup/limit/body nodes exact','actual_cause':'Original submit_system->enter_system->_SYSTEM_CHECK_PORTS runs before _enter and _submit_system. Frozen _ports includes _native_system_emitter; actual other actor emitter changes that identity and earlier exact ACTUAL_SYSTEM_PORT_REQUIRED guard refuses. Later generic check_available ENGINE_BINDING_CHANGED is never reached.','anchors':{'submit_system':submit.lineno,'enter_system':enter.lineno,'guard':check.lineno,'ports':methods['_ports'].lineno},'preserved_oracles':['same ValueError exact anchored code (no broadening)','no dispatch state','actual audit count unchanged','actual users empty','actual foreign emitter restored before original cleanup'],'all_product':'EXACT2ef/30d; source/interface/config/tool unchanged','passed_reused':'37 DISTINCT actualARM (first1+10+26), including restart8+metadata3. No replay or new whole claim.','old_failure_raw_sha256':previous['raw_sha256'],'passed26_raw_sha256':later['raw_sha256'],'new_native_scope':[selector],'native':'failed1 ONLY pending Root; no author launch','statics':'Initial Ruff line101 preparationRED fixed by linewrap only; final Ruff/format/strictmypy1 PASS, currentuniquePG pending'}
(q/'EARLIER_GUARD_ORACLE_PROOF.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r,indent=2))

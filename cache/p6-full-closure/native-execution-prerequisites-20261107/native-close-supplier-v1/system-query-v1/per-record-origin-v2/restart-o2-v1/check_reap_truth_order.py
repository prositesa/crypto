import ast
import json
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
tree=ast.parse((root/'src/trader/sys/service/oms_runtime.py').read_text(encoding='utf-8'))
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AsyncOmsRuntime')
prop=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='physical_reaped')
reap=next(n for n in cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_reap')
direct_reads=sorted({n.attr for n in ast.walk(prop) if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=='self'})
clear=next(n for n in reap.body if isinstance(n,ast.If) and isinstance(n.test,ast.Attribute) and n.test.attr=='physical_reaped')
writes=sorted({target.attr for n in ast.walk(clear) if isinstance(n,ast.Assign) for target in n.targets if isinstance(target,ast.Attribute) and isinstance(target.value,ast.Name) and target.value.id=='self'})
cleared=sorted({n.func.value.attr for n in ast.walk(clear) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='clear' and isinstance(n.func.value,ast.Attribute) and isinstance(n.func.value.value,ast.Name) and n.func.value.value.id=='self'})
assert not set(direct_reads)&set(writes+cleared)
assert not any(isinstance(n,ast.Await) for n in ast.walk(clear))
result={'scope':'SOURCE AST semantic input qualification only; no native/physical proof','original_physical_property_direct_inputs':direct_reads,'intervening_original_logical_field_writes':writes,'intervening_original_logical_maps_cleared':cleared,'overlap':False,'intervening_await':False,'reason':'Computing defining original physical truth before original logical map clear cannot be changed by those disjoint synchronous field writes. Original native close/retire body/order retained; changed descriptor is explicit integrity failure.'}
(Path(__file__).parent/'REAP_PHYSICAL_TRUTH_ORDER_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))

from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
base='18c55b17fd6cecc44d25fd08d72b161f9e2606c3';name='src/trader/sys/service/runtime_inputs.py'
original=subprocess.check_output(['git','show',base+':'+name],cwd=W)
current=(W/name).read_bytes();old=ast.parse(original.decode('utf-8'));new=ast.parse(current.decode('utf-8'))
def dump(node):return ast.dump(node,include_attributes=False)
def owner(tree):return next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='RuntimeInputs')
def method(tree,name):return next(x for x in owner(tree).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==name)
candidate=copy.deepcopy(new)
candidate.body=[x for x in candidate.body if not (isinstance(x,ast.ImportFrom) and x.module=='trader.risk.durable_repository') and not (isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_STARTUP_SYSTEM_METHODS' for t in x.targets))]
old_build=method(old,'execution_inputs');new_build=method(candidate,'execution_inputs')
calls=[x for x in ast.walk(new_build) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='ExecEngine'];assert len(calls)==1
kw=next(x for x in calls[0].keywords if x.arg=='system');assert dump(kw.value)==dump(ast.parse('native._journal',mode='eval').body)
kw.value=ast.parse('self.store.journal',mode='eval').body;assert dump(new_build)==dump(old_build)
klass=owner(candidate);klass.body=[copy.deepcopy(method(old,'_start_execution')) if isinstance(x,ast.AsyncFunctionDef) and x.name=='_start_execution' else x for x in klass.body]
assert dump(candidate)==dump(old),'undeclared whole-module AST change'
test='tests/unit/service/test_runtime_inputs.py';test_bytes=(W/test).read_bytes();assert test_bytes==subprocess.check_output(['git','show',base+':'+test],cwd=W),'tests already changed before original freeze'
(Q/'ORIGINAL_runtime_inputs.py').write_bytes(original)
(Q/'ORIGINAL_test_runtime_inputs.py').write_bytes(test_bytes)
proof={'base':base,'product_sha256':hashlib.sha256(current).hexdigest(),'original_sha256':hashlib.sha256(original).hexdigest(),'original_tests_sha256':hashlib.sha256(test_bytes).hexdigest(),'whole_module_inverse':'exact after ONLY two declared methods, one native_method_matches import, frozen original resume/_resume tuple','execution_inputs_inverse':'exact after ONLY original samejournal system kw','native':'UNRUN; originalcall/journal gap source-qualified only; causal new tests pending'}
(Q/'PRE_TEST_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=W/'AGENTS.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');marker='- Live coordination between assistants';idx=s.index(marker);assert '  (64)' not in s
lesson='  (64) Startup consumes the actual native SYSTEM recovery, not a second journal facade or\n  a readiness flag. Bind each sealed actor to the SAME captured journal used by its OMS, await\n  every original actor recovery before Source or venue startup, and retain the one startup task\n  through observer cancellation. Recheck the sealed actor set, owners and original methods after\n  awaits; a missing result, error or cancelled operation is never an empty successful recovery.\n'
s=s[:idx]+lesson+s[idx:];assert p.read_bytes()==before;p.write_text(s,encoding='utf-8',newline='\n')
print(json.dumps(proof))

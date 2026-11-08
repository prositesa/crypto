import ast
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q=Path(__file__).parent
label='src/trader/sys/service/oms_runtime.py'
before=subprocess.check_output(['git','show','72cfbcd9c:'+label],cwd=root).decode('utf-8')
after=(root/label).read_text(encoding='utf-8')
a,b=ast.parse(before),ast.parse(after)
for tree in (a,b):
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AsyncOmsRuntime')
    node=next(n for n in cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_reap')
    node.body=[ast.Pass()]
b.body=[n for n in b.body if not (
    isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_SYSTEM_PHYSICAL_REAPED_GETTER' for t in n.targets)
    or isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_SYSTEM_PHYSICAL_REAPED_PROPERTY'
)]
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
test_label='tests/unit/service/test_native_system_query.py'
old=ast.parse(subprocess.check_output(['git','show','72cfbcd9c:'+test_label],cwd=root).decode('utf-8'))
new=ast.parse((root/test_label).read_text(encoding='utf-8'))
prior={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,ast.FunctionDef)}
current={n.name:ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,ast.FunctionDef)}
changed=[n for n in prior if prior[n]!=current[n]]
assert changed==['test_original_recovery_read_retains_physical_result_without_late_permission'],changed
added=sorted(set(current)-set(prior))
assert added==['test_changed_original_reap_property_never_executes_getter_or_drops_actual_task'],added
assert not any(isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize' and 'request' in ast.literal_eval(d.args[0]).split(',') for n in new.body if isinstance(n,ast.FunctionDef) for d in n.decorator_list)
result={'scope':'SOURCE WIP/nativeUNRUN; no physical/phase acceptance','base':'72cfbcd9c','whole_module_inverse':'only _reap +EOF original property/fget captures',
        'runtime_sha256':hashlib.sha256((root/label).read_bytes()).hexdigest(),'test_sha256':hashlib.sha256((root/test_label).read_bytes()).hexdigest(),
        'old_test_nodes_exact_except':changed,'new_tests':added,'restart_native_cases':8,
        'rule':'closed original user lease +all physical pool joins +normal original Writer barrier +same captured actual owner/call/Task/Writer/Clock +original property identity, no failures, then exact completed-reference release only. Changed descriptor appends original integrity failure after joins; getter0, no close/retire or debt release. Test cleanup only restores source then invokes captured original reaper; failed original _cleaning error retained.',
        'new_controls':'actual cancel holds call.task before physical retirement; actual Weakref/GC after original successful reap with Runtime alive; actual held SQL/cancel/changed favourable property getter0 retains exact task+native owner until original source restored and real reaper finishes'}
(q/'RETIRED_TASK_SOURCE_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--output='+str(q/'RETIRED_TASK_SOURCE_DIFF.patch'),'--',label,test_label],cwd=root,check=True)
p=root/'docs/HANDOFF.md'
text=p.read_text(encoding='utf-8')
state='Root b241 exact2node retired Task reference source authored: original user leases/pools+actual normal sameWriter barrier+closed/no failures/captured engine-call-Task-Writer-Clock and original property/fget before exact map deletion only. Changed property adds explicit ASYNC_OMS_ORIGINAL_PHYSICAL_REAPED_REQUIRED to original BaseExceptionGroup after joins, getter0/debt retained/native-close skipped; normal original close/retire order stays. Actual cancelled read weakrefGC assertion and real heldSQL/cancel/classgetter0 control authored; restart8 nativeUNRUN. Test-only restored-class original-reaper cleanup preserves original failed _cleaning Task/error, no production retry. Ruff/format/mypy4 PASS, original module inverse exact outside released2nodes; no Source156/execution.py/financial/row changes. Next current uniquePG and Root coordinated native after Claude resources release; diagnostic12bb/e1 remains frozen and exact caught phase UNKNOWN.'
text=text.replace('## Now\n','## Now\n\n- **SAME134 CURRENT retired reference source:** '+state+'\n',1)
start=text.index('| P5 native Guard work supplier | UID successor')
end=text.index('\n',start)
text=text[:start]+'| P5 native Guard work supplier | UID successor uid_peer_causal_repair / win-naji / SAME134 | '+state+' | Source/integrated/native8/ARCH38/actual producer acceptance OPEN. |'+text[end:]
p.write_text(text,encoding='utf-8')
print(json.dumps(result,indent=2))

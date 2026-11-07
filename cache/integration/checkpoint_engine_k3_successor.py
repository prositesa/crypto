from pathlib import Path
import ast
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
source='src/trader/execution/engine.py'
before=ast.parse(subprocess.check_output(['git','show','529d041ed:'+source],cwd=W).decode('utf-8'))
after=ast.parse((W/source).read_text(encoding='utf-8'))
left=next(x for x in before.body if isinstance(x,ast.ClassDef) and x.name=='ExecEngine')
right=next(x for x in after.body if isinstance(x,ast.ClassDef) and x.name=='ExecEngine')
allowed={'_current_clock_refused','_handoff_committed','_handoff','_submit_system','_system_handoff'}
left_map={x.name:x for x in left.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))}
right_map={x.name:x for x in right.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert set(right_map)-set(left_map)=={'_current_clock_refused'}
assert all(ast.dump(node)==ast.dump(right_map[name]) for name,node in left_map.items() if name not in allowed)
old_if=left_map['_handoff_committed'].body[1]
assert isinstance(old_if,ast.If)
old_predicate=old_if.body[1]; assert isinstance(old_predicate,ast.If)
helper=right_map['_current_clock_refused']
assert isinstance(helper.body[1],ast.Return)
# Bounds naming differs only from stored.bounds to the explicit SAME bounds argument.
old_test=ast.unparse(old_predicate.test).replace('stored.bounds.clock_uncertainty_ns','bounds.clock_uncertainty_ns')
class RenameCurrent(ast.NodeTransformer):
    def visit_Name(self,node):
        if node.id=='uncertainty':node.id='current'
        return node
old_expression=RenameCurrent().visit(ast.parse(old_test,mode='eval').body)
assert ast.dump(old_expression)==ast.dump(helper.body[1].value)
for mod in (before,after):
    mod.body=[n for n in mod.body if not(isinstance(n,ast.ClassDef) and n.name=='ExecEngine')]
assert ast.dump(before)==ast.dump(after)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/integration/qualify_async_recovery_mutation_v2.py')],cwd=R,check=True)
(Q/'ENGINE_K3_SOURCE_PROOF.json').write_text(json.dumps({'base':'529d041ed','allowed_changed_methods':sorted(allowed),'all_other_methods_and_module_exact':True,'original_strict_predicate_exact':True,'new_integration_cases':5,'dispatch_new_cases':10,'native':'UNRUN'},indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
status=('Coherent K3 source CANDIDATE, controls UNRUN: E11 dispatch529d adds optional original uncertainty metadata port, samples only after actual claimedTrue+original monotonic checks, bad value returns truthful CLAIMED_NOT_SENT/CLOCK_SKEW with SENT retained/noO2/POST. Root Engine now samples SAME original strict predicate after logicalTX1/slice publication regardless of async-machine shape, beforehandoff; asyncSYSTEM reserve completion also rechecks and runs actualCREATED-only asyncO2 onrefusal. Primary andSYSTEM actualdispatch receive SAME original uncertainty port; legacy no-claim port remainsNone. Three Root source/test statics GREEN, E11two statics GREEN; onlyfive Engine methods change, allotherAST/module and originalpredicate exact, current222anchors preserved. Added actualEngineclaim/Systemreserve+claim/sliceopen+commit fivecontrols plus E11direct10; no source/gate/nativeacceptance untilqualifiedrun. Original91d35PASS1fixtureFAIL and isolated1cbb1PASS remainseparate, nofresh36. Existingbatchreview b61e OPEN1 awaitingcoherentsuccessor/results; Root reviewsE11dispatcher, E11reviewsRootEngine/testdelta inSAMEreview. ActualnativePAPERreceiver/physicalretirement/factory/fullgates/ARM/MAIN/5/6 OPEN.')
for i,x in enumerate(lines):
    if x.startswith('- **ROOT native async publication seam CURRENT:**'):lines[i]='- **ROOT native async publication seam CURRENT:** '+status
    if x.startswith('| Native async publication seam |'):lines[i]='| Native async publication seam | Root01a187fc Engine / E11 dispatch / win-naji | '+status+' |'
i=lines.index('## Summary for the user');lines.insert(i+2,'- إصلاح فحص الساعة بعد انتظار TX1 والحصص وTX2 مكتوب ومفحوص ساكنًا، ومعه١٥ حالة جديدة لم تُشغّل بعد. الإرسال يمتنع عند تغيّر الحد، وSENT تبقى محفوظة دون تسوية O2 كأنها لم تُرسل.')
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
files=[source,'tests/unit/execution/test_async_native_publication.py','tests/unit/execution/test_async_slice_lifecycle.py','docs/HANDOFF.md']
for args in [['git','diff','--check'],['git','add','--',*files],['git','commit','-m','fix: recheck original clock bounds after native publication waits'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())

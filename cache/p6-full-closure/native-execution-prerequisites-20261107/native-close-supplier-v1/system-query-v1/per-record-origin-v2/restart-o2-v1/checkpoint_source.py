import ast
import hashlib
import json
import subprocess
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q=Path(__file__).parent
base='7efc2df4d'
paths=['src/trader/store/repos/system_orders.py','src/trader/store/journal_db.py','src/trader/sys/service/oms_runtime.py','tests/unit/service/test_native_system_query.py']
previous=q/'CURRENT_SOURCE_WIP.json'
retained=q/'CURRENT_SOURCE_WIP.64E5_FROZEN.json'
if previous.exists() and not retained.exists():
    retained.write_bytes(previous.read_bytes())
result={'scope':'SOURCE WIP; original Engine baseline native refusal OPEN; restart native7 UNRUN including real held read cancellation, descriptor swaps and immutable actual read-return mutation refusal', 'base':base, 'files':{}}
for label in paths:
    old=ast.parse(subprocess.check_output(['git','show',base+':'+label],cwd=root).decode('utf-8'))
    current=ast.parse((root/label).read_text(encoding='utf-8'))
    def nodes(tree):
        found={}
        def visit(node,prefix=''):
            if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                prefix=prefix+'.'+node.name if prefix else node.name
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    found[prefix]=ast.dump(node,include_attributes=False)
            for child in ast.iter_child_nodes(node):
                visit(child,prefix)
        visit(tree)
        return found
    a,b=nodes(old),nodes(current)
    changed=sorted(n for n in a if n in b and a[n]!=b[n])
    added=sorted(set(b)-set(a))
    removed=sorted(set(a)-set(b))
    assert not removed, removed
    if label.startswith('tests/'):
        assert not changed, changed
    result['files'][label]={'sha256':hashlib.sha256((root/label).read_bytes()).hexdigest(),'changed_existing_nodes':changed,'new_nodes':added,'removed_nodes':removed}
test=current
selected=[]
for n in test.body:
    if isinstance(n,ast.FunctionDef) and n.name in {'test_original_engine_restart_reads_actual_v2_without_reissuing_dispatch','test_actual_recovery_read_cannot_be_copied_transferred_or_used_for_tx2','test_original_recovery_read_retains_physical_result_without_late_permission'}:
        count=1
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                assert 'request' not in ast.literal_eval(d.args[0]).split(',')
                count*=len(ast.literal_eval(d.args[1]))
        selected.append({'selector':paths[-1]+'::'+n.name,'cases':count})
assert sum(s['cases'] for s in selected)==7
result['new_selectors']=selected
(q/'CURRENT_SOURCE_WIP.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--output='+str(q/'CURRENT_SOURCE_WIP.patch'),'--',*paths],cwd=root,check=True)
p=root/'docs/HANDOFF.md'
text=p.read_text(encoding='utf-8')
state='RestartO2 source WIP: original7 controls authored/nativeUNRUN (CREATED/SENT2, copy/Task/TX2 refusal1, held cancel/return-method/BEGIN-identity/mutated-return4); Ruff/format/mypy4 PASS. Actual SAME Writer read now registers immutable original record_body +baseline order_json; current observe compares exact returned body and creates recovery-only weak origin from SAME captured bytes/decoded original baseline, no extra read/schema/wire/math/cache. Actual issued returned-object mutation is refused before _system_origins/native issuance. Descriptor-first/frozen identity alias retained; FINISH physical custody independent closed/lifetime. Original _system_unobserved unchanged pending exact successful barrier/reap release proposal, never clear unknown debt. Original old tests unchanged from7ef except append-only diagnostic/newcontrols. Native SYS e1 REFUSED/RISK.CALC_FAILURE remains exact helper phase UNKNOWN; frozen12bb/e1 diagnostic separate. Source input PG34864 on e61 GREEN159 retained, this receipt delta needs fresh current qualification; all native resources HOLD. Full/integrated acceptance OPEN. Evidence restart-o2-v1/CURRENT_SOURCE_WIP.json.'
text=text.replace('**SAME134 CURRENT restart source:**','**SAME134 HISTORICAL restart source:**')
text=text.replace('## Now\n','## Now\n\n- **SAME134 CURRENT restart source:** '+state+'\n',1)
start=text.index('| P5 native Guard work supplier | UID successor')
end=text.index('\n',start)
text=text[:start]+'| P5 native Guard work supplier | UID successor uid_peer_causal_repair / win-naji / SAME134 | '+state+' | ARCH source4e35/new38 UNRUN; current merged PG e1 GREEN159 retained, restart inputs need new qualification. |'+text[end:]
text=text.replace('## ملخص متابعة134\n','## ملخص متابعة134\n\n- استرجاعO2 الحالي مصدرWIP:3ملفات أصلية و3ضوابط nativeمؤلفة، وفحوص4ملفات ناجحة؛ الاسترجاع الفعلي والإلغاء/الاكتمال المتأخر ومراجعة الدمج لم تقبل بعد.\n',1)
p.write_text(text,encoding='utf-8')
print(json.dumps(result,indent=2))

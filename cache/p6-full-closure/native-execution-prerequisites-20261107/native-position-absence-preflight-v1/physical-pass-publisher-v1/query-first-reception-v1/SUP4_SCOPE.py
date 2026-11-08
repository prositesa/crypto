import ast
import hashlib
import json
import subprocess
from pathlib import Path
WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
path='tests/unit/execution/test_ownership_supplier.py'
tree=ast.parse((WT/path).read_text(encoding='utf-8'))
names=['test_actual_query_order_history_requires_its_native_producer_protocol',
 'test_actual_query_order_history_refuses_audited_donated_successors',
 'test_actual_query_order_history_refuses_broken_physical_causal_rows',
 'test_ownership_history_projects_only_audit_rows_after_its_verified_head']
rows=[]
for name in names:
    found=[n for n in tree.body if getattr(n,'name',None)==name]
    assert len(found)==1
    ids=[]
    for d in found[0].decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            assert ast.literal_eval(d.args[0])!='request'
            ids=ast.literal_eval(d.args[1]);assert all(type(i)is str for i in ids)
    rows.append({'selector':path+'::'+name,'cases':len(ids)or 1,'literal_ids':ids,
       'ast_sha256':hashlib.sha256(ast.dump(found[0],include_attributes=False).encode()).hexdigest()})
assert sum(r['cases']for r in rows)==28
record={'grade':'PREPARED_LITERAL_AST_NOT_COLLECTION_OR_NATIVE','head':subprocess.check_output(['git','-C',str(WT),'rev-parse','HEAD']).decode().strip(),
 'test_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest(),'ordered_nodes':rows,
 'native_policy':'Original healthy4 first then newnegative23 and genuineold5arg-counted1; -x. No ownership runtime grant/testsource import or bareDocker; Root one-slot release/currentcleanPG/source review first.',
 'not_acceptance':'Whole159 affected owner leg/H1-H5/fullSource/ARM/default/phase remainUNRUN; earliestQUERY causal remains unmeasured until originaladoptionpositive actuallypasses.'}
(Q/'SUP4_NATIVE_SCOPE.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record))

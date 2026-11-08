from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
base='d8628f1846e575566f3770a601e36cfd61bbf7f0'
head='f1b3ed8141a5bbadcf73e04fb27450127dad56da'
def data(ref,path):return subprocess.check_output(['git','show',ref+':'+path],cwd=W).decode('utf-8')
def dump(node):return ast.dump(node,include_attributes=False)
def fn(tree,name):return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
def restore_imports(tree,original):
    expected={}
    for n in original.body:
        if isinstance(n,ast.ImportFrom):expected.setdefault((n.module,n.level),set()).update((a.name,a.asname) for a in n.names)
    new=[]; additions=[]
    for n in tree.body:
        if isinstance(n,ast.ImportFrom):
            wanted=expected.get((n.module,n.level),set()); keep=[]
            for a in n.names:
                if (a.name,a.asname) in wanted:keep.append(a)
                else:additions.append((n.module,a.name,a.asname))
            if not keep:continue
            n.names=keep
        new.append(n)
    tree.body=new
    return additions
p='src/trader/store/repos/execution.py'
original=ast.parse(data(base,p)); actual=ast.parse(data(head,p)); inverse=copy.deepcopy(actual)
new_validator=fn(inverse,'_ownership_query_projection'); inverse.body.remove(new_validator)
projection=fn(inverse,'_ownership_order_projection')
assert [a.arg for a in projection.args.kwonlyargs]==['writer','audit']
projection.args.kwonlyargs=[]; projection.args.kw_defaults=[]
allowed=projection.body[0].test.comparators[0]
assert isinstance(allowed,ast.Set)
query_names=[n for n in allowed.elts if isinstance(n,ast.Constant) and n.value=='OMS_QUERY_ORDER_RECONCILED']; assert len(query_names)==1
allowed.elts.remove(query_names[0])
chains=[]
for n in ast.walk(projection):
    if isinstance(n,ast.If) and len(n.orelse)==1 and isinstance(n.orelse[0],ast.If):
        child=n.orelse[0]
        if ast.unparse(child.test)=="action == 'OMS_QUERY_ORDER_RECONCILED'":chains.append((n,child))
assert len(chains)==1
parent,child=chains[0];assert len(child.body)==1 and '_ownership_query_projection' in ast.unparse(child.body[0]);parent.orelse=child.orelse
history=fn(inverse,'_ownership_history'); joins=[]
for n in ast.walk(history):
    for field,value in ast.iter_fields(n):
        if isinstance(value,list):
            for i,item in enumerate(value):
                if isinstance(item,ast.If) and ast.unparse(item.test)=="action == 'OMS_QUERY_ORDER_RECONCILED'":joins.append((value,i,item))
assert len(joins)==1
items,i,branch=joins[0];assert len(branch.body)==len(branch.orelse)==1
assert ast.unparse(branch.orelse[0])=='_ownership_order_projection(payload, action, book, sequence, projections)'
assert ast.unparse(branch.body[0])=='_ownership_order_projection(payload, action, book, sequence, projections, writer=writer, audit=audit)'
items[i:i+1]=branch.orelse
imports=restore_imports(inverse,original)
assert dump(inverse)==dump(original),'unexpected product delta outside approved validator and two narrow callers'
assert not any(isinstance(n,(ast.Import,ast.ImportFrom)) and 'oms' in ast.unparse(n) for n in actual.body)
assert 'plain(fill.qty)' in ast.unparse(new_validator)
assert "[{'kind': effect.kind.value, 'quantity': plain(effect.quantity)} for effect in effects]" in ast.unparse(new_validator)
test='tests/unit/execution/test_ownership_supplier.py'
old_test=ast.parse(data(base,test)); cur_test=ast.parse(data(head,test)); inv_test=copy.deepcopy(cur_test)
names=['test_actual_query_order_history_requires_its_native_producer_protocol','test_actual_query_order_history_refuses_audited_donated_successors','test_actual_query_order_history_refuses_broken_physical_causal_rows']
for name in names:inv_test.body.remove(fn(inv_test,name))
test_imports=restore_imports(inv_test,old_test)
assert dump(inv_test)==dump(old_test),'unexpected old test/module change'
report={
 'status':'INTEGRATED_REVIEW_OPEN1_TEST_CAUSALITY', 'reviewer':'Root01a187fc nonauthor Recon supplier', 'head':head,'base':base,
 'independent_whole_product_module_inverse_exact':True,'independent_whole_old_test_module_inverse_exact':True,
 'product_imports':imports,'new_test_imports':test_imports,
 'source_disposition':'No additional source finding in this bounded batch. Genuine verified sameWriter/FULL/Audit context, exactfivefield payload, originalrow predecessor/revision/identity/quantity anchor, originalcanonicaltypednote/evidence/key/physicaldispatch, contiguousfreshfills/physicalrows/outboxes andconditionaloutcome joined. Oldfivepositional ABI and priorprojectionalgorithm exact. No OMS reducerclone/import/neweffect/schema/grant/cache/position/absence change. Measuredcodec2expressions follow originalproducer plain/_effects_data.',
 'finding':{'id':'ROOT-SUP-TEST-01','severity':'test qualification','cause':'Generic RepositoryConflictError on donated successors without genuine next QUERY note also passes if intended early guard is removed and missing-note rejects later. Need guard-specific exacterror or complete validprerequisites exceptonesingledefect.','disposition':'Author ACKED exactguard-message fixture correction. Current28 maycomplete/reuse actualpositives; affectednegative18 needmeaningfulnative. No productchange forfinding.'},
 'native':'12b and421 firstpositive RED preserved; f1 enumfixture currentPG/nativepending. Source earliestreception pair remainsUNRUN untilactual28positive/controlPASS.',
 'remaining':'Close this integrated testfinding afterexactsource/testinverse andaffectednative; downstreamSourcepair/defaultfactory/startup/ARM/fullgates/merge/release/phaseacceptance stillOPEN.'
}
out=Q/'ROOT_SUP_REVIEW.json';assert len(str(out))<260
out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'head':head,'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'product_inverse':True,'old_tests_inverse':True}))

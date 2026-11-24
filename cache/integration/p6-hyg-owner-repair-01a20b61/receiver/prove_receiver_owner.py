from __future__ import annotations
import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

OUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-hyg-owner-repair-01a20b61/receiver')
FIN='src/trader/sys/service/paper_financial_source.py'
PRO='src/trader/sys/service/paper_protection_source.py'
TEST='tests/unit/service/test_native_paper_receiver_reads.py'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
def defs(tree: ast.AST):
    return {node.name:node for node in tree.body if isinstance(node,ast.FunctionDef|ast.AsyncFunctionDef|ast.ClassDef)}
def bytes_of(raw: bytes,node: ast.AST):return b''.join(raw.splitlines(True)[node.lineno-1:node.end_lineno])
def state_term(node: ast.expr) -> bool:
    if isinstance(node,ast.Attribute):return node.attr=='read_queries' and isinstance(node.value,ast.Name) and node.value.id in {'life','old'}
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Not):return state_term(node.operand)
    return isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='bool' and len(node.args)==1 and state_term(node.args[0])
class RemoveOwnedState(ast.NodeTransformer):
    count=0
    def visit_BoolOp(self,node: ast.BoolOp):
        self.generic_visit(node)
        values=[v for v in node.values if not state_term(v)]
        self.count+=len(node.values)-len(values)
        return values[0] if len(values)==1 else ast.copy_location(ast.BoolOp(op=node.op,values=values),node)
def assertions(tree: ast.AST):return [n for n in ast.walk(tree) if isinstance(n,ast.Assert)]
def old_global_assert(node: ast.Assert):
    return isinstance(node.test,ast.UnaryOp) and isinstance(node.test.op,ast.Not) and isinstance(node.test.operand,ast.Attribute) and node.test.operand.attr=='_RECEIVER_QUERIES'
results={}
for label in ['root','p5']:
    before={p:(OUT/label/'before'/p).read_bytes() for p in [FIN,PRO,TEST]}
    after={p:(OUT/label/'source'/p).read_bytes() for p in [FIN,PRO,TEST]}
    trees_before={p:ast.parse(raw) for p,raw in before.items()};trees_after={p:ast.parse(raw) for p,raw in after.items()}
    restored=copy.deepcopy(trees_after[FIN]);life=defs(restored)['_PrimaryLifecycle']
    field=next(n for n in life.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='read_queries');life.body.remove(field)
    imports=[n for n in ast.walk(restored) if isinstance(n,ast.ImportFrom) and n.module=='trader.sys.service.paper_protection_source']
    assert len(imports)==1
    imports[0].names=[alias for alias in imports[0].names if alias.name!='_ReceiverQuery']
    inverse=RemoveOwnedState();restored=inverse.visit(restored)
    assert inverse.count==8,inverse.count
    assert dump(restored)==dump(trees_before[FIN])
    financial_class_before=defs(trees_before[FIN])['NativePaperFinancialSource'];financial_class_after=defs(trees_after[FIN])['NativePaperFinancialSource']
    changed_methods=[];held_methods=[]
    for name,node in defs(financial_class_before).items():
        latter=defs(financial_class_after)[name]
        if bytes_of(before[FIN],node)==bytes_of(after[FIN],latter):held_methods.append(name)
        else:changed_methods.append(name)
    expected={'open_primary_stage','verify_primary_stage_key','finish_primary_stage','primary_stage_active','primary_stage_protection_only','_primary_admit_s9','_quiesce_primary_stage','close'}
    assert set(changed_methods)==expected,changed_methods
    for name in ['_PrimaryReadLoan','_PrimaryKey']:
        assert bytes_of(before[FIN],defs(trees_before[FIN])[name])==bytes_of(after[FIN],defs(trees_after[FIN])[name])
    needed=['_read_primary_key_owned','primary_read_loan','_require_primary_read_loan','primary_read_loan_current','primary_read_loan_writer_check','primary_read_loan_result']
    assert all(name in held_methods for name in needed)
    # Only the existing same-module TYPE_CHECKING name list grew: no new import graph edge.
    edges=lambda tree:{(type(n).__name__,n.module,n.level) for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)}
    assert edges(trees_before[FIN])==edges(trees_after[FIN])
    restored_pro=copy.deepcopy(trees_after[PRO]);old_defs=defs(trees_before[PRO]);new_defs=defs(restored_pro)
    receiver=new_defs['_ReceiverQuery'];queryfield=next(n for n in receiver.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='queries');receiver.body.remove(queryfield)
    globalnode=next(n for n in trees_before[PRO].body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_RECEIVER_QUERIES')
    restored_pro.body.insert(trees_before[PRO].body.index(globalnode),copy.deepcopy(globalnode))
    changed_pro={'_query_scope_retire','_query_enter','query_current'}
    for name in changed_pro:
        current=defs(restored_pro)[name];restored_pro.body[restored_pro.body.index(current)]=copy.deepcopy(old_defs[name])
    assert dump(restored_pro)==dump(trees_before[PRO])
    held_pro=[]
    for name,node in old_defs.items():
        if name not in changed_pro|{'_ReceiverQuery'}:
            assert bytes_of(before[PRO],node)==bytes_of(after[PRO],defs(trees_after[PRO])[name]),name
            held_pro.append(name)
    assert {'_receiver_loan','_receiver_current','_query_scope_closed','_query_exit','_query_read_budget','_query_saved','_query_result','_read_scope','ProtectionReads'}.issubset(held_pro)
    old_asserts=assertions(trees_before[TEST]);new_asserts=assertions(trees_after[TEST])
    old_non_census=Counter(dump(n) for n in old_asserts if not old_global_assert(n));new_count=Counter(dump(n) for n in new_asserts)
    assert len([n for n in old_asserts if old_global_assert(n)])==3
    assert all(new_count[text]>=count for text,count in old_non_census.items())
    assert not any(isinstance(n,ast.Attribute) and n.attr=='_RECEIVER_QUERIES' for n in ast.walk(trees_after[TEST]))
    results[label]={'financial_whole_AST_inverse_exact':True,'only_new8_owned_pending_predicates':changed_methods,'all_other_financial_methods_byte_held':held_methods,'issued_loan_key_classes_byte_held':True,'all_loan_issuance_current_Writer_result_functions_byte_held':needed,'no_new_import_graph_edge':True,'protection_whole_AST_inverse_exact_after_reverting3ops_and_newfields':True,'all_other_protection_definitions_byte_held':held_pro,'ProtectionReads_read_tryfinally_whole_class_byte_held':True,'test_assertion_counts':{'before':len(old_asserts),'after':len(new_asserts),'old_module_census_assertions':3,'all_other_old_assert_ASTs_held':sum(old_non_census.values())},'test_observation_explicit_changes':['One foreign-source global-inventory assertion retired because map now lives only on genuine issued lifecycle','Before/after real receiver assertions inspect actual life.read_queries','Actual active observer uses captured scope.queries and returns before any new validation after retirement','Actual owner existence and scope-map release asserts added'],'before_sha256':{p:SHA(raw) for p,raw in before.items()},'after_sha256':{p:SHA(raw) for p,raw in after.items()}}
root=results['root'];p5=results['p5']
critical_fin=['_PrimaryReadLoan','_PrimaryKey','_PrimaryLifecycle']
before_root=ast.parse((OUT/'root/before'/FIN).read_bytes());before_p5=ast.parse((OUT/'p5/before'/FIN).read_bytes())
shared={name:dump(defs(before_root)[name])==dump(defs(before_p5)[name]) for name in critical_fin}
assert all(shared.values())
pro_root=ast.parse((OUT/'root/before'/PRO).read_bytes());pro_p5=ast.parse((OUT/'p5/before'/PRO).read_bytes())
shared_ops={name:dump(defs(pro_root)[name])==dump(defs(pro_p5)[name]) for name in ['_ReceiverQuery','_receiver_loan','_receiver_current','_query_scope_retire','_query_scope_closed','_query_enter','_query_exit','query_current','ProtectionReads']}
assert all(shared_ops.values())
record={'status':'CACHE_CONCRETE_OWNER_MIGRATION_AST_INVERSES_GREEN_RUNTIME_UNRUN','contexts':results,'Root_P5_current_same_operational_owner_shapes':shared,'Root_P5_same_receiver_scope_contracts':shared_ops,'ownership_reasoning':['The original global key is the actual issued loan, not venue or arbitrary actor id.','Unchanged source _require_primary_read_loan finds only a key whose key.loan is that loan, then joins loan.key() to that actual key and loan.source() to source.','Unchanged primary_read_loan_current joins loan.lifecycle() with that key lifecycle and actual Task/loop/Root/machine/served/deadline/result state. Thus each current genuine loan belongs to one owning lifecycle.','Partitioning the global map by that existing lifecycle preserves per-loan overlap refusal; it does not impose a source-wide bool that would prohibit distinct loans.','The entered scope captures the actual dict object before native await. Finally uses the captured map, not a fresh Source/loan check that may now refuse after revocation.','8 existing readiness/retirement predicates now include the concrete pending map, so inability to retire the operational scope retains owner/lifecycle and blocks READY/S9/reopen/close clearing.','No actor id, opaque seal, class-origin proof or new permission/authority flag is added. The new dict is actual pending read state.'],'limits':['Pure AST/source/static proof is not measured runtime or independent source review.','Any eventual tracked adoption requires P5 explicit release; Root and P5 patches use separate actual baselines, not whole-file copies.','Linux owner/overlap/cancel/retirement controls must run on genuine producer-issued loan/lifecycle; no manufactured loan or UID/Task authority.']}
(OUT/'CONTRACT-PROOF.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':record['status'],'proof_sha256':SHA((OUT/'CONTRACT-PROOF.json').read_bytes()),'root_asserts':root['test_assertion_counts'],'p5_asserts':p5['test_assertion_counts']}))

"""Independent structural inverse of the released QUERY supplier delta."""
import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
BASE='d8628f1846e575566f3770a601e36cfd61bbf7f0'
Q=Path(__file__).parent
def git(*args):
    return subprocess.check_output(['git','-C',str(WT),*args])
def dump(node): return ast.dump(node,include_attributes=False)
def old(path): return git('show',BASE+':'+path).decode('utf-8')
def imports(tree):
    return {(n.module if isinstance(n,ast.ImportFrom) else None,a.name,a.asname) for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom)) for a in n.names}
path='src/trader/store/repos/execution.py'
b=ast.parse(old(path)); c=ast.parse((WT/path).read_text(encoding='utf-8'))
added=imports(c)-imports(b)
expected={
('fractions','Fraction',None),('pydantic','TypeAdapter',None),('trader_domain.risk_records','plain',None),
('trader.store.repos.events','read_events',None),
('trader.store.repos.models','FillRow',None),('trader.store.repos.models','OrderEventRow',None),
('trader_domain.canonical_json','loads_strict',None),('trader_domain.exec_ids','DispatchKey',None),
('trader_domain.exec_ids','DispatchPurpose',None),('trader_domain.exec_journal','note_payload',None),
('trader_domain.exec_machine','EvidenceSource',None),('trader_domain.exec_machine','OrderEffect',None),
('trader_domain.exec_machine','OrderEvidence',None),('trader_domain.exec_machine','OrderState',None),
('trader_domain.exec_machine','PendingOp',None),('trader_domain.venue_models','VenueOrder',None)}
assert added==expected and not imports(b)-imports(c), (added,imports(b)-imports(c))
inverse=copy.deepcopy(c)
indices=[i for i,n in enumerate(inverse.body) if isinstance(n,(ast.Import,ast.ImportFrom))]
where=indices[0]
inverse.body=[n for n in inverse.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
inverse.body[where:where]=[copy.deepcopy(n) for n in b.body if isinstance(n,(ast.Import,ast.ImportFrom))]
assert sum(getattr(n,'name',None)=='_ownership_query_projection' for n in inverse.body)==1
inverse.body=[n for n in inverse.body if getattr(n,'name',None)!='_ownership_query_projection']
projection=next(n for n in inverse.body if getattr(n,'name',None)=='_ownership_order_projection')
assert [a.arg for a in projection.args.kwonlyargs]==['writer','audit']
projection.args.kwonlyargs=[];projection.args.kw_defaults=[]
actions=projection.body[0].test.comparators[0]
assert isinstance(actions,ast.Set)
assert sum(isinstance(v,ast.Constant) and v.value=='OMS_QUERY_ORDER_RECONCILED' for v in actions.elts)==1
actions.elts=[v for v in actions.elts if not(isinstance(v,ast.Constant) and v.value=='OMS_QUERY_ORDER_RECONCILED')]
class UndoQuery(ast.NodeTransformer):
    def visit_If(self,node):
        if dump(node.test)==dump(ast.parse("action == 'OMS_QUERY_ORDER_RECONCILED'",mode='eval').body):
            return node.orelse
        return self.generic_visit(node)
UndoQuery().visit(projection)
history=next(n for n in inverse.body if getattr(n,'name',None)=='_ownership_history')
query_calls=[n for n in ast.walk(history) if isinstance(n,ast.If) and dump(n.test)==dump(ast.parse("action == 'OMS_QUERY_ORDER_RECONCILED'",mode='eval').body)]
assert len(query_calls)==1 and len(query_calls[0].body)==1 and len(query_calls[0].orelse)==1
assert [k.arg for k in query_calls[0].body[0].value.keywords]==['writer','audit']
UndoQuery().visit(history)
assert dump(inverse)==dump(b), 'Released source inverse differs'
test='tests/unit/execution/test_ownership_supplier.py'
bt=ast.parse(old(test));ct=ast.parse((WT/test).read_text(encoding='utf-8'))
oldnodes={n.name:n for n in bt.body if hasattr(n,'name')}
current={n.name:n for n in ct.body if hasattr(n,'name')}
assert all(dump(n)==dump(current[name]) for name,n in oldnodes.items())
newnodes=set(current)-set(oldnodes)
selectors={}
for name in sorted(newnodes):
    n=current[name];count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            names=ast.literal_eval(d.args[0]);assert 'request' not in names.replace(' ','').split(',')
            count*=len(ast.literal_eval(d.args[1]))
    selectors[name]=count
assert sum(selectors.values())==27 and len(newnodes)==3
protected=['src/trader/sys/service/recon_runtime.py','src/trader/store/repos/recon_runtime.py','src/trader/execution/protection.py','src/trader/execution/oms.py','src/trader/store/journal_db.py','tests/unit/service/test_native_recon_adoption.py']
same={p:hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in protected}
assert all((WT/p).read_bytes()==git('show',BASE+':'+p) for p in protected)
assert not git('diff','--name-only',BASE,'--','src/trader_domain').strip()
result={'grade':'SOURCE_INVERSE_ONLY_NATIVE_AFTER_UNRUN','base':BASE,
 'claim':git('rev-parse','HEAD').decode().strip(),'source_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest(),
 'source_inverse_exact':True,'new_imports':sorted(added),'new_validator_only':True,
 'old_action_call_abi':'five positional unchanged; actual writer/audit only for new QUERY action',
 'old_named_test_nodes_exact':len(oldnodes),'new_native_cases':selectors,'protected_bytes':same,
 'domain_all_original':True,'prior_actual':'SOURCE-QUERY-FIRST-d8628 RED1FAIL0PASS; earliest reception causal UNRUN',
 'limits':'Not native, full Source/default/PAPER/ARM/phase acceptance. No new first reception fix.'}
(Q/'SUP4_SOURCE_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))

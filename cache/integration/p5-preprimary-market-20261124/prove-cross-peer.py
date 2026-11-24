import ast,copy,hashlib,json,subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124');base='2146dc47102a9334efe03d222b9d4751b2c7c2c1';out=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-preprimary-market-20261124')
delivery='tests/unit/service/test_native_paper_market_delivery.py';refresh='tests/unit/service/test_native_paper_market_refresh.py';shared='tests/unit/service/native_paper_market_peer.py';names={'_CrossingPeer','crossing_peer','_cross_for_next_market'}
def before(path):return subprocess.check_output(['git','show',base+':'+path],cwd=root)
def nodes(data):return {n.name:n for n in ast.parse(data).body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
def same(a,b):return ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
old_delivery=nodes(before(delivery));new_delivery=nodes((root/delivery).read_bytes());new_shared=nodes((root/shared).read_bytes());exact={name:same(old_delivery[name],new_shared[name]) for name in names};held_delivery={name:same(node,new_delivery[name]) for name,node in old_delivery.items() if name not in names}
positive='test_actual_positive_rtt_market_full_fills_once_and_completes_primary_protection';wrappers={'test_actual_positive_rtt_market_call_cost_diagnostic','test_actual_positive_rtt_market_copy_contributor_diagnostic','test_actual_positive_rtt_market_stack_location_diagnostic'}
class OnlyApprovedPlumbing(ast.NodeTransformer):
    def visit_FunctionDef(self,node):
        node.args.args=[a for a in node.args.args if a.arg!='crossing_peer'];return self.generic_visit(node)
    def visit_Expr(self,node):
        value=node.value
        if isinstance(value,ast.Await) and isinstance(value.value,ast.Call) and isinstance(value.value.func,ast.Attribute) and value.value.func.attr=='_cross_for_next_market':return None
        return self.generic_visit(node)
    def visit_Call(self,node):
        if isinstance(node.func,ast.Name) and node.func.id==positive and isinstance(node.args[-1],ast.Name) and node.args[-1].id=='crossing_peer':node.args.pop()
        return self.generic_visit(node)
old_refresh=nodes(before(refresh));new_refresh=nodes((root/refresh).read_bytes());refresh_proof={}
for name,node in old_refresh.items():
    candidate=copy.deepcopy(new_refresh[name])
    if name in {positive,*wrappers}:candidate=OnlyApprovedPlumbing().visit(candidate)
    refresh_proof[name]=same(node,candidate)
service_imports=[alias.name for n in ast.parse((root/shared).read_bytes()).body if isinstance(n,ast.ImportFrom) and n.module=='tests.unit.service' for alias in n.names]
held={}
for path in ['src/trader/risk/presend_recheck.py','src/trader/risk/engine.py','src/trader/risk/native_paper.py','src/trader/sys/service/paper_financial_source.py','tests/unit/risk/test_entry_predecessor.py','tests/unit/service/test_native_paper_order_records.py','tests/unit/service/test_native_paper_system_journal.py']:
    held[path]=(root/path).read_bytes()==before(path)
record={'base':base,'scope':'offline extraction and exact allowed call-plumbing evidence; not runtime authority or qualification','extracted_ast_identical':exact,'all_remaining_delivery_definitions_held':held_delivery,'refresh_definitions_held_except_exact_approved_fixture_plumbing':refresh_proof,'approved_direct_wrappers':sorted(wrappers),'shared_runtime_service_imports':service_imports,'peer_class_definition_count':sum(isinstance(n,ast.ClassDef) and n.name=='_CrossingPeer' for path in [delivery,shared] for n in ast.parse((root/path).read_bytes()).body),'financial_and_other_leases_held':held,'source_hashes':{path:hashlib.sha256((root/path).read_bytes()).hexdigest() for path in [shared,delivery,refresh]}}
data=(json.dumps(record,indent=2)+'\n').encode('utf-8');(out/'cross-peer-extraction-proof.json').write_bytes(data);ok=all(exact.values()) and all(held_delivery.values()) and all(refresh_proof.values()) and all(held.values()) and service_imports==['test_native_paper_order_records'] and record['peer_class_definition_count']==1
print(json.dumps({'ok':ok,'sha256':hashlib.sha256(data).hexdigest(),'extracted_ast_identical':exact,'delivery_definitions_held':len(held_delivery),'refresh_definitions_normalized_held':len(refresh_proof),'runtime_service_imports':service_imports}));raise SystemExit(not ok)

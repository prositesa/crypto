import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
BASE='12b5f98f7ed8e187e8e779927dce58d05794ee5e'
def old(path):return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(n):return ast.dump(n,include_attributes=False)
path='src/trader/store/repos/execution.py'
b=ast.parse(old(path));c=ast.parse((WT/path).read_text(encoding='utf-8'))
imports=[n for n in c.body if isinstance(n,ast.ImportFrom)and n.module=='trader_domain.risk_records']
assert len(imports)==1 and sum(a.name=='plain'for a in imports[0].names)==1
imports[0].names=[a for a in imports[0].names if a.name!='plain']
fn=next(n for n in c.body if getattr(n,'name',None)=='_ownership_query_projection')
class Undo(ast.NodeTransformer):
    scalar=0
    effects=0
    def visit_Call(self,node):
        if dump(node)==dump(ast.parse('plain(fill.qty)',mode='eval').body):
            self.scalar+=1
            return ast.parse('plain_object(fill.qty)',mode='eval').body
        return self.generic_visit(node)
    def visit_ListComp(self,node):
        expected=ast.parse("[{'kind': effect.kind.value, 'quantity': plain(effect.quantity)} for effect in effects]",mode='eval').body
        if dump(node)==dump(expected):
            self.effects+=1
            return ast.parse('plain_object(effects)',mode='eval').body
        return self.generic_visit(node)
u=Undo();u.visit(fn)
assert u.scalar==u.effects==1 and dump(c)==dump(b)
test='tests/unit/execution/test_ownership_supplier.py'
assert (WT/test).read_bytes()==old(test)
r={'grade':'MEASURED_NATIVE_CAUSE_TWO_VALUE_CODEC_DELTA_SOURCE_ONLY',
 'before':BASE,'cause_sha256':hashlib.sha256((Q/'CODEC_CAUSE.json').read_bytes()).hexdigest(),
 'source_inverse_exact':True,'exact_changes':['one originalplain import','one scalarqty codec','one exactoriginalproducer effectlist expression'],
 'all_native_tests_bytes_exact':True,'native_after':'UNRUN; oldRED1FAIL0PASS9.34s+27unrun preserved',
 'source_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest(),
 'guard_scope':'All shape/hash/quantity/owner/current Writer/FULL/context/note/fill/outbox/economic/oldaction predicates unchanged. No first reception algorithm/epoch grant.'}
(Q/'CODEC_FIX_PROOF.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r))

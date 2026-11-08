import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
BASE='84afc1a41e21d5a0c55ccf8dbf716ba1ff6a70a1';path='tests/unit/service/test_native_recon_adoption.py'
b=ast.parse(subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path]));c=ast.parse((WT/path).read_text(encoding='utf-8'))
name='test_native_query_fill_causal_join_refuses_individually_audited_inconsistent_data'
fn=next(n for n in c.body if getattr(n,'name',None)==name)
outer=next(n for n in fn.body if isinstance(n,ast.With)).body
capture=next(n for n in outer if isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id=='actual_writer')
assert ast.dump(capture.value)==ast.dump(ast.parse('runtime.core_writer',mode='eval').body)
outer.remove(capture)
class Undo(ast.NodeTransformer):
    count=0
    def visit_Name(self,node):
        if node.id=='actual_writer':
            assert isinstance(node.ctx,ast.Load)
            self.count+=1
            return ast.parse('runtime.core_writer',mode='eval').body
        return node
u=Undo();u.visit(fn)
assert u.count==4 and ast.dump(c,include_attributes=False)==ast.dump(b,include_attributes=False)
assert not subprocess.check_output(['git','-C',str(WT),'diff','--name-only',BASE,'--','src']).strip()
result={'grade':'ACTUAL_NATIVE_FIXTURE_PROPERTY_GETTER_CAUSE_EXACT_CAPTURE_DELTA','before':BASE,'cause_sha256':hashlib.sha256((Q/'OLD8_GETTER_CAUSE.json').read_bytes()).hexdigest(),'whole_module_inverse_exact':True,'all_product_src536_unchanged':True,'delta':'One actualowner capture outsidecallbacks+four exactreferences; alloriginal8 damage/triggercustody/finitecomposed/directprimitive/errors/financial oracles unchanged.','native_before':'CLEANRED1FAIL0PASS9.87s beforedirectprimitive,7UNRUN','native_after':'UNRUN failed1+unrun7; RootUIDisolationhold respected','test_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest()}
(Q/'GETTER_FIX_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'GETTER_FIX_PROOF.json').read_bytes()).hexdigest())

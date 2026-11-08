from __future__ import annotations
import ast,copy,hashlib,json,subprocess
from collections import Counter
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
base='9c8975dc40210aeaac87cf1b3709fd6758f63dd1'
path='tests/unit/service/test_native_system_query_receiver.py'
old_raw=subprocess.check_output(['git','show',base+':'+path],cwd=W)
old=ast.parse(old_raw.decode('utf-8'))
new=ast.parse((W/path).read_text(encoding='utf-8'))
name='test_actual_source_system_trade_fill_close_physical_custody'
oldfn=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==name)
newfn=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==name)
def dump(n): return ast.dump(n,include_attributes=False)
def outside(tree):
    return [dump(n) for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name==name) and not (isinstance(n,ast.ImportFrom) and n.module=='trader_domain.risk_ports')]
assert outside(old)==outside(new)
extra=[n for n in new.body if isinstance(n,ast.ImportFrom) and n.module=='trader_domain.risk_ports']
assert len(extra)==1 and [(n.name,n.asname) for n in extra[0].names]==[('AuditWriteError',None)]
old_asserts=Counter(dump(n) for n in ast.walk(oldfn) if isinstance(n,ast.Assert))
new_asserts=Counter(dump(n) for n in ast.walk(newfn) if isinstance(n,ast.Assert))
assert not (old_asserts-new_asserts)
assert any(isinstance(n,ast.Assert) and ast.unparse(n.test)=='source._physical_pass is None' for n in ast.walk(newfn))
class NonePath(ast.NodeTransformer):
    def visit_AnnAssign(self,node):
        if isinstance(node.target,ast.Name) and node.target.id in {'rollback_failure','cancelled_lease','cancelled_completion'}:
            return None
        return self.generic_visit(node)
    def visit_ImportFrom(self,node):
        if node.module=='trader.sys.service.recon_runtime':
            node.names=[n for n in node.names if n.name!='NativeReconHeldError']
        return node
    def visit_If(self,node):
        node=self.generic_visit(node)
        test=node.test
        decision=None
        if isinstance(test,ast.Compare) and len(test.ops)==len(test.comparators)==1:
            lhs,rhs=test.left,test.comparators[0]
            if isinstance(lhs,ast.Name) and lhs.id=='b2_fault' and isinstance(rhs,ast.Constant):
                if isinstance(test.ops[0],ast.Eq): decision='none'==rhs.value
                elif isinstance(test.ops[0],ast.NotEq): decision='none'!=rhs.value
            elif isinstance(lhs,ast.Name) and lhs.id=='rollback_failure' and isinstance(test.ops[0],ast.Is) and isinstance(rhs,ast.Constant) and rhs.value is None:
                decision=True
        return node if decision is None else node.body if decision else node.orelse
assert dump(NonePath().visit(copy.deepcopy(oldfn)))==dump(NonePath().visit(copy.deepcopy(newfn)))
product_changes=subprocess.check_output(['git','diff','--name-only',base,'--','src'],cwd=W,text=True).splitlines()
assert product_changes==[]
schema='tests/unit/domain/test_native_recon_schema_adapter.py'
assert (W/schema).read_bytes()==subprocess.check_output(['git','show',base+':'+schema],cwd=W)
param=next(d for d in newfn.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize')
assert ast.literal_eval(param.args[0])=='b2_fault'
assert ast.literal_eval(param.args[1])==['none','write-rollback','postcommit-cancel']
packet={'grade':'TEST_ONLY_EXACT_SOURCE_CAUSE_ORACLE_QUALIFICATION_NATIVE2_PENDING','base':base,'test_sha256':hashlib.sha256((W/path).read_bytes()).hexdigest(),'whole_old_test_module_outside_one_test_and_needed_AuditWriteError_import_exact':True,'ALL_original_assertion_ASTs_retained':True,'old_assertion_count':sum(old_asserts.values()),'new_assertion_count':sum(new_asserts.values()),'entire_NONE_executable_path_AST_inverse_exact':True,'all_product_src_blobs_unchanged':True,'schema11_nativePASS_file_bytes_unchanged':True,'only_native_failed_selectors':[path+'::'+name+'[write-rollback]',path+'::'+name+'[postcommit-cancel]'],'no_NONE_or_schema11_replay':True,'native':'2 failed originaloracles retained; no new native until Root source review/currentPG/resource. No product debt/failure clear.'}
(Q/'PHYSICAL_TEST_PROOF.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))

from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-empty-engine-budget-v1'
names=['src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_fresh_bootstrap.py']
source=(W/names[0]).read_bytes();before=(E/(names[0].replace('/','__')+'.BEFORE')).read_bytes()
after_text=source.decode('utf-8').replace('\r\n','\n');before_text=before.decode('utf-8').replace('\r\n','\n')
added='''        for engine in saved.transition.state.engines:
            writer.check_read_budget()
            for order in engine.orders:'''
old='''        for engine in saved.transition.state.engines:
            for order in engine.orders:'''
assert after_text.count(added)==1 and after_text.replace(added,old,1)==before_text
test_raw=(W/names[1]).read_bytes();test=ast.parse(test_raw.decode('utf-8'))
original=ast.parse((E/(names[1].replace('/','__')+'.BEFORE')).read_text(encoding='utf-8'))
class RemoveAddedCall(ast.NodeTransformer):
    count=0
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Await) and isinstance(node.value.value,ast.Call) and isinstance(node.value.value.func,ast.Name) and node.value.value.func.id=='_assert_original_empty_engine_projection_budget':
            assert [n.id for n in node.value.value.args]==['paper','journal','saved'] and not node.value.value.keywords
            self.count+=1;return None
        return self.generic_visit(node)
remove=RemoveAddedCall();inverse=remove.visit(test);assert remove.count==1
kinds=(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)
old_defs={n.name:ast.dump(n,include_attributes=False) for n in original.body if isinstance(n,kinds)}
new_defs={n.name:ast.dump(n,include_attributes=False) for n in inverse.body if isinstance(n,kinds)}
assert all(new_defs.get(k)==v for k,v in old_defs.items())
selector='test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool'
assert selector in old_defs
stamp=datetime.now(timezone.utc).isoformat()
checks={'utc':stamp,'scope':'STATIC_ONLY_RUNTIME_UNRUN','product_exact_inverse':True,'existing_test_AST_inverse':True,'checks':[{'tool':'ruff check','actual_exec_chunk':'f18d24','exit':0,'message':'All checks passed!'},{'tool':'mypy two source files','actual_exec_chunk':'29ae6c','exit':0,'message':'Success: no issues found in 2 source files'},{'tool':'ruff format --check','actual_exec_chunk':'db2833','exit':0,'message':'2 files already formatted'}],'files':{n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in names},'selector':names[1]+'::'+selector,'cases':1}
(E/'STATIC_RESULT.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True).stdout
h=W/'docs/HANDOFF.md';raw=h.read_bytes();s=raw.decode('utf-8')
old_status='Exact product inverse held; statics/defaultPG/changed control UNRUN.'
assert s.count(old_status)==1
s=s.replace(old_status,'Exact product and existing-test AST inverse held; Ruff/format/strict-Mypy2 PASS. Current defaultPG and changed genuine control UNRUN.',1)
assert h.read_bytes()==raw;h.write_bytes(s.encode('utf-8'));assert not git(W,'diff','--cached','--name-only')
paths=names+['AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
git(W,'diff','--check','--',*paths);git(W,'add','--',*paths);git(W,'commit','-m','Check original Writer budget for empty-order Core projection engines')
head=git(W,'rev-parse','HEAD').decode().strip();tree=git(W,'rev-parse','HEAD^{tree}').decode().strip();branch=git(W,'branch','--show-current').decode().strip()
git(W,'push','origin',branch);assert git(W,'ls-remote','origin','refs/heads/'+branch).decode().split()[0]==head
(E/'SOURCE_COMMIT.json').write_text(json.dumps({'utc':stamp,'head':head,'tree':tree,'branch':branch,'files':checks['files'],'status':'STATIC_PASS_CURRENT_PG_AND_CHANGED_GENUINE_CONTROL_UNRUN'},indent=2)+'\n',encoding='utf-8')
print(head,tree,flush=True)

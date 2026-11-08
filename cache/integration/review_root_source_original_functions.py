from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1/audit-api-v1/class-capture-fence-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
head='d8628f1846e575566f3770a601e36cfd61bbf7f0';base='ecb37b90aced5073879c9e0363824428fd0643e0';path='src/trader/sys/service/recon_runtime.py'
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
new=ast.parse((W/path).read_text(encoding='utf-8'));old=ast.parse(git('show',base+':'+path))
aliases={}
for node in new.body:
    if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id.startswith('_SOURCE_ORIGINAL_'):
        assert isinstance(node.value,ast.Attribute) and isinstance(node.value.value,ast.Name) and node.value.value.id=='NativeLocalStateSource'
        aliases[node.targets[0].id]=node.value
assert len(aliases)==29 and len({n.attr for n in aliases.values()})==29
cls=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='NativeLocalStateSource');check=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_check')
used=[n.id for n in ast.walk(check) if isinstance(n,ast.Name) and n.id in aliases];assert len(used)==29 and set(used)==set(aliases)
class Inverse(ast.NodeTransformer):
    def visit_Name(self,node):return copy.deepcopy(aliases[node.id]) if node.id in aliases else node
Inverse().visit(check)
new.body=[n for n in new.body if not (isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in aliases)]
assert ast.dump(new)==ast.dump(old)
test='tests/unit/service/test_native_recon_algo_receiver.py';a=ast.parse(git('show',base+':'+test));b=ast.parse((W/test).read_text(encoding='utf-8'));name='test_original_native_source_refuses_class_replaced_fill_capture_before_any_authority'
oldnodes={n.name:ast.dump(n) for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};newnodes={n.name:ast.dump(n) for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert oldnodes.keys()==newnodes.keys()
assert all(v==newnodes[k] for k,v in oldnodes.items() if k!=name)
fn=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name==name);dec=fn.decorator_list[0];assert isinstance(dec,ast.Call) and ast.literal_eval(dec.args[0])=='method_name'
methods=ast.literal_eval(dec.args[1]);assert len(methods)==29 and set(methods)=={n.attr for n in aliases.values()}
assert 'assert calls == []' in ast.unparse(fn) and 'source._check()' in ast.unparse(fn)
assert not git('diff',base,head,'--','src/trader/store','src/trader/execution/protect.py')
review={'status':'CLOSED0_SOURCE_ORIGINAL_FUNCTIONS_FIXED_DELTA','reviewer':'Root01a187fc nonauthor Reconfix','source':head,'base':base,'findings':[],'independent_whole_product_module_inverse_exact':True,'exact_originals':29,'other_source_methods_and_ctor':'AST exact; guardorder/loop/custody/metadata unchanged','other_test_functions':'AST exact;29 meaningful classswap variants share originalhealthybaseline/financial/cleanup+trapnevercalled','conclusion':'Each expected producer function comes from original trusted module class definition before callerbinding. Later or preCtor classfunction donation cannot change expectedidentity; all29existingmetadatafences retain exactsame order andsameoriginalcaller operations. No new authority/map/helperdispatch/schema/runtimepolicy.','native_after':'UNRUN; currentPG then29classcontrols plusone meaningfullyaffected actualSource SQLhealthy chain-none; no blind115replay','remaining':'Existing86PASS1FAIL ecb retained; fullSource/ARM/defaultstartup/phase acceptance remainsOPEN'}
target=Q/'ROOT_REVIEW.json';assert len(str(target))<260
review['preparation']='Initial long report basename exceeded Windows path limit after all proofs passed; no report/native/acceptance created. Retained script error; short basename within SAME existing evidence directory.'
target.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))

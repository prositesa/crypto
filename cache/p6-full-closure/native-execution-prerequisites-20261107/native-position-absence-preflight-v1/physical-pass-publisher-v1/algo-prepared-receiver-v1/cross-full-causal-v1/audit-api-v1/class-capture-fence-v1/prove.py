"""Prove exact Source expectation and original causal-control deltas without imports."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
BASE='ecb37b90aced5073879c9e0363824428fd0643e0'
PRODUCT='src/trader/sys/service/recon_runtime.py'
TEST='tests/unit/service/test_native_recon_algo_receiver.py'
TARGET='test_original_native_source_refuses_class_replaced_fill_capture_before_any_authority'
proposal=json.loads((Q/'PROP2.json').read_text(encoding='utf-8'))
aliases=proposal['precise_product_delta']['aliases_to_original_methods']
reverse={alias:name for name,alias in aliases.items()}
def sha(data): return hashlib.sha256(data).hexdigest()
def original(path): return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])
def dump(tree): return ast.dump(tree,include_attributes=False)

old=original(PRODUCT)
new=(WT/PRODUCT).read_bytes()
tree=ast.parse(new.decode('utf-8'))
oldtree=ast.parse(old.decode('utf-8'))
removed=[]
kept=[]
for node in tree.body:
    if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in reverse:
        alias=node.targets[0].id
        assert isinstance(node.value,ast.Attribute) and isinstance(node.value.value,ast.Name)
        assert node.value.value.id=='NativeLocalStateSource' and node.value.attr==reverse[alias]
        removed.append(alias)
    else:
        kept.append(node)
tree.body=kept
assert len(removed)==29 and set(removed)==set(reverse)
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeLocalStateSource')
check=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_check')
class RestoreExpectations(ast.NodeTransformer):
    count=0
    def visit_Name(self,node):
        if node.id in reverse:
            self.count+=1
            return ast.Attribute(value=ast.Name(id='NativeLocalStateSource',ctx=ast.Load()),attr=reverse[node.id],ctx=ast.Load())
        return node
restore=RestoreExpectations()
restore.visit(check)
assert restore.count==29
assert dump(tree)==dump(oldtree)

oldtest=original(TEST)
newtest=(WT/TEST).read_bytes()
tree=ast.parse(newtest.decode('utf-8'))
oldtesttree=ast.parse(oldtest.decode('utf-8'))
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==TARGET)
oldnode=next(n for n in oldtesttree.body if isinstance(n,ast.FunctionDef) and n.name==TARGET)
assert len(node.decorator_list)==1
decorator=node.decorator_list[0]
assert isinstance(decorator,ast.Call) and ast.literal_eval(decorator.args[0])=='method_name'
assert ast.literal_eval(decorator.args[1])==list(aliases)
assert node.args.args[-1].arg=='method_name'
node.args.args.pop()
node.decorator_list=[]
node.body[0].value=copy.deepcopy(oldnode.body[0].value)
class RestoreTest(ast.NodeTransformer):
    getattr_count=0
    setattr_count=0
    calls_decl=0
    trap_append=0
    trap_assert=0
    def visit_Call(self,node):
        if isinstance(node.func,ast.Name) and node.func.id=='getattr' and len(node.args)==2 and isinstance(node.args[0],ast.Name) and node.args[0].id=='NativeLocalStateSource' and isinstance(node.args[1],ast.Name) and node.args[1].id=='method_name':
            self.getattr_count+=1
            return ast.Attribute(value=ast.Name(id='NativeLocalStateSource',ctx=ast.Load()),attr='capture_fills',ctx=ast.Load())
        if isinstance(node.func,ast.Attribute) and node.func.attr=='setattr' and isinstance(node.func.value,ast.Name) and node.func.value.id=='changed':
            assert isinstance(node.args[1],ast.Name) and node.args[1].id=='method_name'
            self.setattr_count+=1
            node.args[1]=ast.Constant(value='capture_fills')
        return self.generic_visit(node)
    def visit_AnnAssign(self,node):
        if isinstance(node.target,ast.Name) and node.target.id=='calls':
            assert isinstance(node.value,ast.List) and not node.value.elts
            self.calls_decl+=1
            return None
        return self.generic_visit(node)
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute) and isinstance(node.value.func.value,ast.Name) and node.value.func.value.id=='calls' and node.value.func.attr=='append':
            assert ast.literal_eval(node.value.args[0]) is True
            self.trap_append+=1
            return None
        return self.generic_visit(node)
    def visit_Assert(self,node):
        if isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='calls':
            assert len(node.test.comparators)==1 and isinstance(node.test.comparators[0],ast.List) and not node.test.comparators[0].elts
            self.trap_assert+=1
            return None
        return self.generic_visit(node)
restore_test=RestoreTest()
restore_test.visit(node)
assert (restore_test.getattr_count,restore_test.setattr_count,restore_test.calls_decl,restore_test.trap_append,restore_test.trap_assert)==(3,1,1,1,1)
assert dump(tree)==dump(oldtesttree)

count=0
functions=0
for n in ast.parse(newtest.decode('utf-8')).body:
    if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_'):
        continue
    functions+=1
    variants=1
    for dec in n.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            assert 'request' not in ast.literal_eval(dec.args[0]).split(',')
            assert isinstance(dec.args[1],ast.List|ast.Tuple)
            variants*=len(dec.args[1].elts)
    count+=variants
assert functions==24 and count==115
held=['src/trader/store/repos/recon_runtime.py','src/trader/execution/protection.py']
assert all(original(p)==(WT/p).read_bytes() for p in held)
packet={
    'grade':'ACTUAL_MEASURED_COMMON_CLASS_FENCE_CAUSE_THEN_SOURCE_REMEDY_NATIVE_AFTER_UNRUN',
    'base':BASE,'claim_head':subprocess.check_output(['git','-C',str(WT),'rev-parse','HEAD']).decode().strip(),
    'proposal_sha256':sha((Q/'PROP2.json').read_bytes()),'source_before_sha256':sha(old),'source_after_sha256':sha(new),
    'whole_product_module_inverse_AST_exact':True,
    'product_delta':'Only29expected operands in original_check +29originalclass function captures at module initialization; originalguard/evaluationorder/callees/metadata/owner unchanged. All other original functions includingconstructor/capture_fills exact.',
    'original_expected_operand_count':29,'direct9':proposal['classification']['direct_expected_operands_9'],
    'census20':proposal['classification']['existing_closed_any_census_20'],
    'already_frozen3_unchanged':True,'test_before_sha256':sha(oldtest),'test_after_sha256':sha(newtest),
    'whole_test_module_inverse_AST_exact':True,'other86_control_bodies_exact':True,
    'test_delta':'Only existing nativeclassnegative expands29literal methods; originalpositivebaseline/financial/cleanup/capturecase retained, explicit trapnevercalled. No testmove/rename or newfixture.',
    'literal_total_cases':115,'original_causal_variants':29,'actual_native_after':'ALL29_VARIANTS_UNRUN',
    'meaningful_source_selectors':[TEST+'::'+TARGET+'['+name+']' for name in aliases],
    'reserved_request':False,'other_owned_product_bytes_exact':{p:sha((WT/p).read_bytes()) for p in held},
    'prior_actual_native':'Exactecb RED86passed1failed/87unique, two receipts sameactualinputs; not relabelled.',
    'lesson':59,'next':'Frozennewsource/currentdefaultPG/Rootnonauthorfixedreview before29+healthy actualnative; notblind115 replay or fullSource/phaseacceptance.',
}
(Q/'PROOF.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8',newline='\n')
print('PROOF_SHA',sha((Q/'PROOF.json').read_bytes()))
print('Whole Source/test module inverse exact;115 literal cases,29afterUNRUN')

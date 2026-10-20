"""Static AST preservation only; no candidate/product import or test execution."""
import ast
import copy
from collections import Counter
import difflib
import hashlib
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
PATHS=('tests/unit/risk/test_paper_config_source.py','tests/unit/ctl/test_paper_config_wiring.py','tests/unit/ctl/test_virtual_account_wiring.py')
def dump(n):return ast.dump(n,include_attributes=False)
def pin(raw):return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
class Normalize(ast.NodeTransformer):
    def visit_ImportFrom(self,node):
        if node.module=='typing':
            node.names=[a for a in node.names if a.name not in {'cast','Literal','TYPE_CHECKING'} or (a.name=='Literal' and self.keep_literal)]
        if node.module=='trader.admin.ctl.clock_service' and self.is_new_native:return None
        return node
    def visit_If(self,node):
        if isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING':return None
        return self.generic_visit(node)
    def visit_TypeAlias(self,node):
        if isinstance(node.name,ast.Name) and node.name.id=='ProfileEvent':return None
        return self.generic_visit(node)
    def visit_arg(self,node):
        if isinstance(node.annotation,ast.Name) and node.annotation.id=='ProfileEvent':node.annotation=ast.Name(id='str',ctx=ast.Load())
        return self.generic_visit(node)
    def visit_AnnAssign(self,node):
        if isinstance(node.target,ast.Name) and node.target.id=='rows' and node.value is None:return None
        if isinstance(node.target,ast.Name) and node.target.id=='entered' and node.value is not None:return ast.Assign(targets=[node.target],value=node.value)
        return self.generic_visit(node)
    def visit_Assign(self,node):
        if self.is_new_native and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='original_kind' and isinstance(node.value,ast.Name) and node.value.id=='BinanceClockBundle':node.value=ast.Attribute(value=ast.Name(id='native',ctx=ast.Load()),attr='BinanceClockBundle',ctx=ast.Load())
        return self.generic_visit(node)
    def visit_Assert(self,node):
        if self.is_new_native and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='owner' and len(node.test.ops)==1 and isinstance(node.test.ops[0],ast.IsNot) and len(node.test.comparators)==1 and isinstance(node.test.comparators[0],ast.Constant) and node.test.comparators[0].value is None:
            if dump(node) not in self.original_owner_asserts:return None
        return self.generic_visit(node)
    def visit_Call(self,node):
        if isinstance(node.func,ast.Name) and node.func.id=='cast' and len(node.args)==2:return self.visit(node.args[1])
        if self.is_new_native and isinstance(node.func,ast.Name) and node.func.id=='BinanceReadSettings':node.keywords=[kw for kw in node.keywords if not (kw.arg=='futures_origin' and isinstance(kw.value,ast.Constant) and kw.value.value=='https://genesis.example.invalid')]
        return self.generic_visit(node)
reports=[]
for name in PATHS:
    before=(HERE/(Path(name).name+'.before')).read_bytes(); after=(ROOT/name).read_bytes()
    old,new=ast.parse(before),ast.parse(after)
    oldtests=[n for n in old.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    newtests=[n for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    assert [n.name for n in oldtests]==[n.name for n in newtests],name
    for a,b in zip(oldtests,newtests,strict=True):
        assert [dump(n) for n in a.decorator_list]==[dump(n) for n in b.decorator_list],a.name
    old_asserts=Counter(dump(n) for n in ast.walk(old) if isinstance(n,ast.Assert))
    new_asserts=Counter(dump(n) for n in ast.walk(new) if isinstance(n,ast.Assert))
    assert not(old_asserts-new_asserts),name
    transform=Normalize();transform.is_new_native=name.endswith('/test_paper_config_wiring.py');transform.keep_literal=name.endswith('/test_paper_config_source.py');transform.original_owner_asserts={dump(n) for n in ast.walk(old) if isinstance(n,ast.Assert)}
    normalized=transform.visit(copy.deepcopy(new))
    # Added non-None owner assertion already occurs elsewhere in the native
    # module; remove its one additional occurrence only in the manual-clock test.
    if transform.is_new_native:
        before_function=next(n for n in oldtests if n.name=='test_manual_native_genesis_succeeds_with_unavailable_configuration')
        normalized_function=next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name==before_function.name)
        normalized_function.body=[n for n in normalized_function.body if not(isinstance(n,ast.Assert) and dump(n)=="Assert(test=Compare(left=Name(id='owner', ctx=Load()), ops=[IsNot()], comparators=[Constant(value=None)]))")]
    assert dump(old)==dump(normalized),name
    (HERE/(Path(name).name+'.patch')).write_text(''.join(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile=name,tofile=name)),encoding='utf-8',newline='')
    reports.append({'path':name,'before':pin(before),'after':pin(after),'oldTestNamesAndDecoratorIdsPreserved':True,'originalAssertionNodesPreserved':sum(old_asserts.values()),'addedAssertions':sum((new_asserts-old_asserts).values()),'astEqualAfterExplicitTypeAndFixtureNormalization':True})
report={'schema':'r11-paper-config-actual-test-type-repair-v1','actualEditsOnly':list(PATHS),'files':reports,'normalization':['Type-only import/alias/event-annotation changes.','Erased typing.cast wrappers only; deliberate invalid actor strings/role/episode/list remain identical runtime AST.','Typed local rows/entered declarations only.','Add required nonsecret fixture futures_origin matching prior genesis helper, and direct same actual Bundle import for observer.','Add truthful owner-is-not-None assertion without removing any prior assertion.'],'staticChecks':{'ruffExit':0,'formatCheckExit':0,'strictOwnedMypyFollowImportsSilentExit':0,'mypyScope':'Exactly3 owned test files with imported type interfaces; dependent source diagnostics separately owned by root/peer, not suppressed as whole task acceptance.'},'functionalTestsRun':False,'productRuntimeImportedByReviewer':False}
(HERE/'receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'staticAstOnly':True,'preservedAllOriginalAssertions':True,'files':reports}))

"""Cache-only static preservation proof; parses source without importing it."""
import ast
import copy
from collections import Counter
import difflib
import hashlib
import json
from pathlib import Path
root=Path(__file__).resolve().parent
relative=Path('tests/unit/ctl/test_virtual_account_wiring.py')
project=root.parents[4]
before_path=root/'before'/relative
after_path=root/relative.name
before=before_path.read_bytes()
after=after_path.read_bytes()
tracked=project/relative
assert tracked.read_bytes()==before, 'Actual test changed before candidate adoption'
assert hashlib.sha256(before).hexdigest()=='4883a6eb2ea5f0a7fc478370bde2e66a0ba071206467abb022e2bb663948a061'
old=ast.parse(before.decode(),filename=str(before_path))
new=ast.parse(after.decode(),filename=str(after_path))
def dump(node):return ast.dump(node,include_attributes=False)
def funcs(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
of,nf=funcs(old),funcs(new)
oldtests=[name for name in of if name.startswith('test_')]
newtests=[name for name in nf if name.startswith('test_')]
assert oldtests==newtests
assertions=[]
for name in oldtests:
    a,b=of[name],nf[name]
    assert [dump(n) for n in a.decorator_list]==[dump(n) for n in b.decorator_list],name
    left=Counter(dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert))
    right=Counter(dump(n) for n in ast.walk(b) if isinstance(n,ast.Assert))
    assert left==right,name
    assertions.append({'name':name,'assertionsPreserved':sum(left.values()),'decoratorsAndParameterIdsPreserved':True})
for name in ('_args','_owner'):
    assert dump(of[name])==dump(nf[name]),name
final_name='test_genesis_failure_preserves_actual_prior_clock_install_without_returning_ready'
old_competing=next(n for n in ast.walk(of[final_name]) if isinstance(n,ast.FunctionDef) and n.name=='competing_reduction')
new_competing=next(n for n in ast.walk(nf[final_name]) if isinstance(n,ast.FunctionDef) and n.name=='competing_reduction')
assert dump(old_competing)==dump(new_competing)
class InstrumentationOnly(ast.NodeTransformer):
    def visit_arg(self,node):
        if node.arg=='observed_bundles':
            return ast.arg(arg='monkeypatch',annotation=ast.Attribute(value=ast.Name(id='pytest',ctx=ast.Load()),attr='MonkeyPatch',ctx=ast.Load()))
        return self.generic_visit(node)
    def visit_Assign(self,node):
        if len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='created' and isinstance(node.value,ast.Name) and node.value.id=='observed_bundles':
            return ast.Assign(targets=node.targets,value=ast.Call(func=ast.Name(id='_observe_bundles',ctx=ast.Load()),args=[ast.Name(id='monkeypatch',ctx=ast.Load())],keywords=[]))
        return self.generic_visit(node)
normalized=copy.deepcopy(new)
normalized.body=[n for n in normalized.body if not (isinstance(n,ast.Import) and any(a.name=='sys' for a in n.names)) and not (isinstance(n,ast.ImportFrom) and n.module=='collections.abc')]
normalized.body=[copy.deepcopy(of['_observe_bundles']) if isinstance(n,ast.FunctionDef) and n.name=='observed_bundles' else copy.deepcopy(of[final_name]) if isinstance(n,ast.FunctionDef) and n.name==final_name else InstrumentationOnly().visit(n) for n in normalized.body]
assert dump(normalized)==dump(old), 'Change outside declared instrumentation'
patch=''.join(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile=str(relative),tofile=str(relative)))
(root/'existing-native-instrumentation.patch').write_text(patch,encoding='utf-8',newline='')
def pin(path):
    data=path.read_bytes();return {'path':str(path),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
report={'schema':'r11-existing-native-test-observation-preservation-v1','status':'CACHE_ONLY_NOT_ADOPTED_NOT_IMPORTED_NOT_RUN','trackedBeforeUnchanged':True,'before':pin(before_path),'candidate':pin(after_path),'patch':pin(root/'existing-native-instrumentation.patch'),'oldTestNamesAndDecoratorParameterIdsPreserved':True,'oldTestFunctions':assertions,'oldAssertionNodes':sum(row['assertionsPreserved'] for row in assertions),'economicFixtureArgsAndOwnerAstExact':True,'competingReductionNestedFunctionAstExact':True,'completeModuleAstExactAfterDeclaredInstrumentationNormalization':True,'normalization':['Remove new sys and collections.abc.Iterator imports.','Restore original constructor-observation helper in place of yield/finally observational fixture.','Normalize only new observed_bundles fixture arguments and created assignments to original monkeypatch/helper setup.','Restore final genesis-failure test body as explicit instrumentation exception; its every original assertion and genuine competing_reduction function are independently exact.'],'instrumentationBehavior':['Observe exact original Bundle.__init__.__code__ return event without replacing class or methods.','Record only exact original Bundle instances whose actual instance dictionary _ready is True, retaining success-only append semantics.','Delegate prior profiler and restore it in finally for both constructor fixture and original initialize call observer.','Genesis failure hook sets the existing GenesisClock.callback on genuine original initialize code call; original initialize/commit remain unmodified.'],'functionalTestsRun':False,'candidateSourceImported':False}
(root/'existing-native-instrumentation-preservation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'staticPreservationOnly':True,'originalTests':len(oldtests),'assertionsPreserved':report['oldAssertionNodes'],'actualTrackedUnchanged':True,'candidate':report['candidate']}))

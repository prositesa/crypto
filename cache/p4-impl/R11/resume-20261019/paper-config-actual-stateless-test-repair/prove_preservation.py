"""Static preservation and pins only; no product import or tests."""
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
def pin(b):return {'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
new_names={'test_composition_identity_substitution_after_preparation_cannot_activate','test_postprepare_cutset_replacement_cannot_hide_actual_field_substitution'}
donor='test_actual_load_registration_rejects_fake_native_producer_or_lambda_validator'
class StripComposition(ast.NodeTransformer):
    def visit_Call(self,n):
        if isinstance(n.func,ast.Attribute) and n.func.attr=='_NativePaperConfigLoad':n.keywords=[k for k in n.keywords if k.arg!='composition']
        return self.generic_visit(n)
rows=[]
for name in PATHS:
    before=(HERE/(Path(name).name+'.before')).read_bytes();after=(ROOT/name).read_bytes()
    old,new=ast.parse(before),ast.parse(after)
    old_tests={n.name:n for n in old.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
    new_tests={n.name:n for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
    assert not(old_tests.keys()-new_tests.keys())
    for key,a in old_tests.items():
        b=new_tests[key]
        if key==donor:
            da,db=a.decorator_list[0],b.decorator_list[0]
            assert dump(da.func)==dump(db.func) and dump(da.args[0])==dump(db.args[0])
            assert isinstance(da.args[1],ast.List) and isinstance(db.args[1],ast.List)
            assert [dump(x) for x in da.args[1].elts]==[dump(x) for x in db.args[1].elts[:len(da.args[1].elts)]]
            assert len(db.args[1].elts)==len(da.args[1].elts)+1
        else:assert [dump(x) for x in a.decorator_list]==[dump(x) for x in b.decorator_list]
        left=Counter(dump(x) for x in ast.walk(a) if isinstance(x,ast.Assert));right=Counter(dump(x) for x in ast.walk(b) if isinstance(x,ast.Assert));assert not(left-right),key
    normalized=copy.deepcopy(new)
    if name.endswith('/test_paper_config_source.py'):normalized=StripComposition().visit(normalized)
    elif name.endswith('/test_paper_config_wiring.py'):
        normalized.body=[copy.deepcopy(old_tests[donor]) if isinstance(n,ast.FunctionDef) and n.name==donor else n for n in normalized.body if not(isinstance(n,ast.FunctionDef) and n.name in new_names)]
        for n in normalized.body:
            if isinstance(n,ast.ImportFrom) and n.module=='dataclasses':n.names=[x for x in n.names if x.name!='replace']
    assert dump(old)==dump(normalized),name
    assertions=sum(isinstance(n,ast.Assert) for n in ast.walk(old))
    (HERE/(Path(name).name+'.patch')).write_text(''.join(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile=name,tofile=name)),encoding='utf-8',newline='')
    rows.append({'path':name,'before':pin(before),'after':pin(after),'allOriginalAssertionsPreserved':assertions,'oldTestNamesAndParameterIdsPreserved':True,'newTestFunctions':sorted(new_tests.keys()-old_tests.keys()),'astExactAfterDeclaredCompositionControlsNormalization':True})
report={'schema':'r11-paper-config-actual-stateless-test-adaptation-v1','files':rows,'scope':['Common forged producer load now includes structurally valid but unauthorized neutral immutable seal, no admin import or positive authority.','Existing genuine native load donor control adds one cloned-composition parameter; equal immutable fields must not grant canonical identity.','Two bounded new control functions cover post-preparation module-constant/load-record composition identity substitution and empty/reduced cutset tables combined with actual native field descriptor substitution.','Old native account module remains byte-exact after prior type repair.'],'staticChecks':{'ruffExit':0,'formatCheckExit':0,'strictOwnedMypyFollowImportsSilentExit':0},'functionalTestsRun':False,'sourceGapsReported':['Post-preparation clone of load composition identity must compare against independently held canonical seal.','Post-preparation replaced cutset pointers must not erase native field/class guard checks; peer implements independent all-field binding snapshot.'],'checksRequiredAfterSourceFreeze':'Root combined strict8 statics and actual focused functional execution; static-only results do not prove runtime expectations.'}
(HERE/'receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'staticPreservationOnly':True,'files':rows}))

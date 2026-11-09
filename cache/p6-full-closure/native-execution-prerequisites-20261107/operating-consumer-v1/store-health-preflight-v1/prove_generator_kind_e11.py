from pathlib import Path
import ast
import copy
import hashlib
import io
import json
import subprocess
import tarfile
from inspect import CO_ASYNC_GENERATOR, CO_COROUTINE, CO_GENERATOR
from types import CodeType

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-store-health'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
D=Q/'generator-donor-remedy-v1'
BASE='4da330f45aa9f31a61938276ac22e4f02f9303e7'
CLAIM='3507a1fea9d68e640fff5603cb4fc938f28d3223'
TEST='tests/unit/store/test_native_store_health.py'
NAME='test_changed_producer_or_observer_code_never_becomes_a_health_source'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==CLAIM
raw=subprocess.check_output(['git','archive','--format=tar',BASE],cwd=W)
with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
    before={m.name:archive.extractfile(m).read() for m in archive if m.isfile()}
current={rel:(W/rel).read_bytes() for rel in before}
other=[rel for rel in before if rel not in {TEST,'AGENTS.md','docs/HANDOFF.md'}]
assert all(current[rel]==before[rel] for rel in other)
assert all(current[rel]==before[rel] for rel in before if rel.startswith('src/'))
old=ast.parse(before[TEST].decode('utf-8'))
tree=ast.parse(current[TEST].decode('utf-8'))
def named(tree,name):
    found=[node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name==name]
    assert len(found)==1,(name,len(found))
    return found[0]
def norm(node):
    return ast.dump(node,include_attributes=False)
original=named(old,NAME)
changed=named(tree,NAME)
old_donor=next(node for node in ast.walk(original) if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='donor' for target in node.targets))
donor=next(node for node in ast.walk(changed) if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='donor' for target in node.targets))
assert isinstance(donor.value,ast.IfExp) and ast.unparse(donor.value.test)=="node == 'transaction_body'"
assert isinstance(donor.value.body,ast.Name) and donor.value.body.id=='_generator_donor'
assert norm(donor.value.orelse)==norm(old_donor.value)
removed=0
for parent in ast.walk(changed):
    for field,value in ast.iter_fields(parent):
        if not isinstance(value,list):
            continue
        replacement=[]
        for node in value:
            if node is donor:
                replacement.append(copy.deepcopy(old_donor))
            elif isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='kind_mask' for target in node.targets):
                removed+=1
            elif isinstance(node,ast.Assert) and 'co_flags' in ast.unparse(node.test):
                removed+=1
            else:
                replacement.append(node)
        setattr(parent,field,replacement)
assert removed==2
gen=named(tree,'_generator_donor')
assert len(gen.body)==2 and isinstance(gen.body[1],ast.Expr) and isinstance(gen.body[1].value,ast.Yield)
tree.body.remove(gen)
imports=[node for node in tree.body if isinstance(node,ast.ImportFrom) and node.module=='inspect']
assert len(imports)==1 and {a.name for a in imports[0].names}=={'CO_ASYNC_GENERATOR','CO_COROUTINE','CO_GENERATOR'}
tree.body.remove(imports[0])
assert norm(tree)==norm(old),'whole test module inverse'

def compile_metadata(node):
    # Compile only; neither the resulting module nor any product/test body executes.
    module=ast.Module(body=[copy.deepcopy(node)],type_ignores=[])
    compiled=compile(ast.fix_missing_locations(module),'<generator-kind-metadata>','exec',dont_inherit=True)
    return next(value for value in compiled.co_consts if isinstance(value,CodeType) and value.co_name==node.name)
connection=ast.parse(before['src/trader/store/connection.py'].decode('utf-8'))
kind=next(node for node in connection.body if isinstance(node,ast.ClassDef) and node.name=='WriterConnection')
transaction=next(node for node in kind.body if isinstance(node,ast.FunctionDef) and node.name=='transaction')
new_gen=named(ast.parse(current[TEST].decode('utf-8')),'_generator_donor')
target_code,donor_code=compile_metadata(transaction),compile_metadata(new_gen)
mask=CO_GENERATOR|CO_COROUTINE|CO_ASYNC_GENERATOR
assert target_code.co_flags&mask==donor_code.co_flags&mask==CO_GENERATOR
assert len(target_code.co_freevars)==len(donor_code.co_freevars)==0

receipt=json.loads((D/'ROOT-STORE-HEALTH38-4DA-ARM.json').read_text(encoding='utf-8'))
selectors=json.loads((Q/'NEW_SELECTORS_E11.json').read_text(encoding='utf-8'))
command=receipt['command']; actual=command[command.index('--')+1:]
assert actual==['-x',*selectors]
assert len(selectors)==38 and '[transaction_body]' in selectors[17]
remaining=selectors[17:]
assert len(remaining)==21
(D/'RETRY21_SELECTORS.json').write_text(json.dumps(remaining,indent=2)+'\n',encoding='utf-8')
(D/'RETRY21_SELECTORS.txt').write_text('\n'.join(remaining)+'\n',encoding='utf-8')
out={'grade':'SOURCE_TEST_ONLY_MEASURED_FIXTURE_REMEDY_ALL_NATIVE_AFTER_UNRUN','base':BASE,'claim':CLAIM,'whole_test_module_inverse':'EXACT_after_only_new_generator/import_and_one_donor_choice_plus2CodeKind_preflight_statements','all7_product_files_byte_exact_4da':True,'all_other_original_tracked_files_byte_exact':len(other),'test_sha256':hashlib.sha256(current[TEST]).hexdigest(),'host_compile_only_metadata':{'target_kind_bits':target_code.co_flags&mask,'donor_kind_bits':donor_code.co_flags&mask,'target_freevars':len(target_code.co_freevars),'donor_freevars':len(donor_code.co_freevars),'no_module_or_body_execution':True,'native':'ActualPy3.14.8 compatibility assertion before assignment remains required; HOST compile is not native acceptance'},'preserved_native':{'label':receipt['label'],'passed':17,'failed_fixture_before_subject':1,'uncollected':20,'identity':receipt['identity']},'next_scope':'ONLY failed1+uncollected20=21; no17pass/old44/104 replay','selectors':remaining,'flags_and_closure':'Existing closure-count check retained; new generator/plain/coroutine/async-generator mask comparison precedes actual Code assignment; no warning filter/skip/oracle/payload/budget/guard change','checks':'Changedtest Ruff/format/strictmypy GREEN; currentPG afterfreeze pending','new_rule':'Existing lesson59 extended for matching Code-kind/closure before hostile Code replacement; no duplicate canonical number','no_author_native':True}
p=D/'SOURCE_PROOF.json'
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_proof_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'test_sha256':out['test_sha256'],'retry':len(remaining),'product':'ALL_EXACT4DA'}))

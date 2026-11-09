from pathlib import Path
import ast
import copy
import hashlib
import io
import json
import subprocess
import tarfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-machine-custody'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/machine-custody-v1'
BASE = '4f19a2788f41c5692c4875a6835c607d98a1ad40'
HEAD = '79ea08fbd020260eade70e3864c4a2ef95970897'

def archive(ref):
    raw = subprocess.check_output(['git','archive','--format=tar',ref],cwd=W)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {member.name:archive.extractfile(member).read() for member in archive if member.isfile()}

def norm(node):
    return ast.dump(node,include_attributes=False)

def named(tree,name):
    found=[node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name==name]
    assert len(found)==1,(name,len(found))
    return found[0]

def witness_assignment(node):
    return isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Subscript) and isinstance(node.targets[0].value,ast.Name) and node.targets[0].value.id=='_NATIVE_PAPER_MACHINE_INSTALLATIONS'

before,after=archive(BASE),archive(HEAD)
native='src/trader/risk/native_paper.py'
old=ast.parse(before[native].decode('utf-8'))
tree=ast.parse(after[native].decode('utf-8'))
owner=named(tree,'NativePaperRiskRepository')
ctor=next(node for node in owner.body if isinstance(node,ast.FunctionDef) and node.name=='__init__')
assert isinstance(ctor.body[-2],ast.Assign) and ast.unparse(ctor.body[-2])=='machine = capture.machine'
assert isinstance(ctor.body[-1],ast.If) and len(ctor.body[-1].body)==1 and witness_assignment(ctor.body[-1].body[0])
del ctor.body[-2:]
removed=0
for name in ['_account_physical','_account_journal_physical','capture_source_async']:
    function=named(tree,name)
    for parent in ast.walk(function):
        for field,value in ast.iter_fields(parent):
            if isinstance(value,list):
                removed+=sum(witness_assignment(item) for item in value)
                setattr(parent,field,[item for item in value if not witness_assignment(item)])
assert removed==3
getter=named(tree,'machine_snapshot')
old_getter=named(old,'machine_snapshot')
get_value=next(node for node in getter.body if isinstance(node,ast.Assign) and ast.unparse(node.targets[0])=='value')
old_value=next(node for node in old_getter.body if isinstance(node,ast.Assign) and ast.unparse(node.targets[0])=='value')
getter.body[getter.body.index(get_value)]=copy.deepcopy(old_value)
index=next(index for index,node in enumerate(getter.body) if isinstance(node,ast.Assign) and ast.unparse(node.targets[0])=='installed')
assert isinstance(getter.body[index+1],ast.If) and '_NATIVE_PAPER_MACHINE_INSTALLATIONS' in ast.unparse(getter.body[index])
del getter.body[index:index+2]
tree.body=[node for node in tree.body if not (isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id=='_NATIVE_PAPER_MACHINE_INSTALLATIONS')]
role=next(node for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='_NATIVE_PAPER_READ_ORIGINALS' for target in node.targets))
for node in ast.walk(role):
    if isinstance(node,ast.Tuple) and [item.value for item in node.elts if isinstance(item,ast.Constant)]==['read','capture_source_async','_capture_root','__init__','_account_physical']:
        node.elts=node.elts[:3]
check=next(node for node in tree.body if isinstance(node,ast.If) and 'row[0]' in ast.unparse(node.test) and '_NATIVE_PAPER_READ_ORIGINALS' in ast.unparse(node.test))
for node in ast.walk(check.test):
    if isinstance(node,ast.Tuple) and [item.value for item in node.elts if isinstance(item,ast.Constant)]==['read','capture_source_async','_capture_root','__init__','_account_physical']:
        node.elts=node.elts[:3]
complete=named(tree,'_complete_native_paper_journal_issuer')
removed=0
for node in ast.walk(complete):
    if isinstance(node,ast.Tuple):
        kept=[item for item in node.elts if not (isinstance(item,ast.Constant) and item.value=='_snapshot')]
        removed+=len(node.elts)-len(kept)
        node.elts=kept
assert removed==1
assert norm(tree)==norm(old),'native whole inverse'

actor='src/trader/sys/service/paper_order_records.py'
old=ast.parse(before[actor].decode('utf-8'))
tree=ast.parse(after[actor].decode('utf-8'))
for node in tree.body:
    if isinstance(node,ast.ImportFrom) and node.module=='trader.risk.native_paper':
        node.names=[alias for alias in node.names if alias.name not in {'_JOURNAL_ISSUER_CHECK','_JOURNAL_ISSUER_CLASS','_journal_issuer_definition'}]
for name in ['load_keys','record','order','dispatch_state']:
    fn=named(tree,name)
    assert ast.unparse(fn.body[0])=='_journal_issuer_definition()'
    assert isinstance(fn.body[1],ast.If) and 'CANONICAL_SNAPSHOT_ISSUER_REQUIRED' in ast.unparse(fn.body[1])
    assert ast.unparse(fn.body[2])=='_JOURNAL_ISSUER_CHECK(_NATIVE_PAPER_JOURNAL_ISSUER)'
    del fn.body[:3]
assert norm(tree)==norm(old),'actor whole inverse'
changed={rel for rel in before if after.get(rel)!=before[rel]}
assert changed=={native,actor,'AGENTS.md','docs/HANDOFF.md'},changed
new=sorted(set(after)-set(before))
assert new==['tests/unit/service/test_native_paper_machine_custody.py'],new
out={'grade':'INDEPENDENT_SAME_FINDING_FIXED_DELTA_INVERSE_ONLY','head':HEAD,'base':BASE,'native_whole_module_inverse':'EXACT_after_only_declared4installwitness/getter/privateWeakMap/finite2Codepins/snapshotrole','actor_whole_module_inverse':'EXACT_after_only3imports_and3precallstatements_in4syncgetters','other_original_files_byte_exact':len(before)-len(changed),'new_whole_test':new[0],'source_sha256':{rel:hashlib.sha256(after[rel]).hexdigest() for rel in [native,actor,*new]},'known_role_consumers':'paper_plans and actor/repository iterate READ originals, no fixed3-entry cardinality/index assumption; issuer positional request/current indices0/1 retained by appending snapshot at end','native':'ALL_NEW_AND_GENUINE_CHAIN_UNRUN','no_imports_or_execution':True}
p=Q/'E11_INDEPENDENT_CUSTODY_INVERSE.json'
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))

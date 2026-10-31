import ast
import copy
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE=Path(__file__).parent
OUT=CACHE/'test-only-pre-repair'
OUT.mkdir(exist_ok=True)
REL='tests/unit/deploy/test_brain_version_cold_start.py'
def sha(data):return hashlib.sha256(data).hexdigest()
def run(row):
    name,args=row
    result=subprocess.run(args,cwd=ROOT,capture_output=True,check=False)
    data=result.stdout+result.stderr
    (OUT/(name+'.log')).write_bytes(data)
    return {'name':name,'command':args,'exit':result.returncode,'output':data.decode('utf-8',errors='replace')}
commands=[
 ('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check','--cache-dir',str(OUT/'ruff'),REL]),
 ('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check','--cache-dir',str(OUT/'ruff'),REL]),
 ('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--follow-imports=silent','--cache-dir',str(OUT/'mypy'),REL]),
]
if '--proof-only'in sys.argv:
    assert (OUT/'source.py').read_bytes()==(ROOT/REL).read_bytes()
    results=json.loads((OUT/'static.json').read_text(encoding='utf-8'))
else:
    with ThreadPoolExecutor(max_workers=3)as pool:results=list(pool.map(run,commands))
    (OUT/'static.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8',newline='\n')
for r in results:print(r['name'],r['exit'],r['output'].strip())
assert all(r['exit']==0 for r in results)
before=(CACHE/'fixture-repair/source.py').read_bytes()
after=(ROOT/REL).read_bytes()
old,new=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'))
def nodes(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
original,current=nodes(old),nodes(new)
changed=[n for n in original if ast.dump(original[n],include_attributes=False)!=ast.dump(current[n],include_attributes=False)]
assert changed==['test_withdrawal_post_unlink_requires_custody_and_full_new_snapshot_stability'],changed
added=sorted(set(current)-set(original))
new_tests=[n for n in added if n.startswith('test_')]
assert len(new_tests)==4,new_tests
assert len(added)==9,added
ctime_name=changed[0]
repaired=copy.deepcopy(current[ctime_name])
oldread=next(n for n in original[ctime_name].body if isinstance(n,ast.FunctionDef)and n.name=='read')
newread=next(n for n in repaired.body if isinstance(n,ast.FunctionDef)and n.name=='read')
oldif=next(n for n in oldread.body if isinstance(n,ast.If))
newif=next(n for n in newread.body if isinstance(n,ast.If))
assert isinstance(newif.body[2],ast.While)
assert ast.dump(newif.body[-2],include_attributes=False)==ast.dump(oldif.body[-2],include_attributes=False)
assert ast.dump(newif.body[-1],include_attributes=False)==ast.dump(oldif.body[-1],include_attributes=False)
newif.body=copy.deepcopy(oldif.body)
assert ast.dump(repaired,include_attributes=False)==ast.dump(original[ctime_name],include_attributes=False)
filtered=copy.deepcopy(new)
filtered.body=[n for n in filtered.body if not((isinstance(n,(ast.FunctionDef,ast.ClassDef))and n.name in added)or(isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='_PUBLICATION_WRITER'for t in n.targets)))]
for index,node in enumerate(filtered.body):
    if isinstance(node,ast.FunctionDef)and node.name==ctime_name:
        filtered.body[index]=copy.deepcopy(original[ctime_name])
    if isinstance(node,ast.If)and isinstance(node.test,ast.Name)and node.test.id=='TYPE_CHECKING':
        for child in node.body:
            if isinstance(child,ast.ImportFrom)and child.module=='collections.abc':
                child.names=[alias for alias in child.names if alias.name!='Callable']
assert ast.dump(filtered,include_attributes=False)==ast.dump(old,include_attributes=False)
assert new.body.index(current['ProjectionOwner'])>new.body.index(current['DataOwner'])
selectors=[]
for name in new_tests:
    cases=None
    for decorator in current[name].decorator_list:
        if isinstance(decorator,ast.Call)and isinstance(decorator.func,ast.Attribute)and decorator.func.attr=='parametrize':
            names=ast.literal_eval(decorator.args[0]);assert names!='request'
            cases=ast.literal_eval(decorator.args[1])
    selectors.extend([REL+'::'+name]if cases is None else [REL+'::'+name+'['+str(case)+']'for case in cases])
assert len(selectors)==7
for node in ast.walk(new):
    if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=='parametrize':
        names=ast.literal_eval(node.args[0]);assert 'request'not in(names.replace(' ','').split(',')if isinstance(names,str)else names)
assert b'\r'not in after
for relative in ('deploy/router/supervisor.py','deploy/router/brain_startup_coordinator.py'):
    assert (ROOT/relative).read_bytes()==(CACHE/'preimages'/relative).read_bytes()
(OUT/'source.py').write_bytes(after)
proof={'source_before_sha256':sha(before),'source_after_sha256':sha(after),'existing_changed_function':changed,'ctime_delta':'Only nested post-read mutation hook bounded real NativeClock/select/utime loop. Original actualctime-change assertion/mode/mtime/payload/Held AST exact.','new_nodes':added,'new_test_count':7,'new_selectors':selectors,'failed_ctime_selector':REL+'::'+ctime_name+'[post-read-ctime]','reserved_request_clear':True,'old_other_29_test_functions_AST_exact':True,'whole_old_module_AST_held_except_declared_ctime_new_nodes_Callable_import_actual_writer_alias':True,'native_class_order_valid':True,'Kernel_and_coordinator_preimages_held':True,'native_executed':False}
(OUT/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(proof))

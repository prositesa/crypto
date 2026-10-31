import ast
import difflib
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE=Path(__file__).parent
FILES=['deploy/router/supervisor.py','tests/unit/deploy/test_brain_version_cold_start.py']
def sha(data):return hashlib.sha256(data).hexdigest()
def run(row):
    name,args=row
    result=subprocess.run(args,cwd=ROOT,capture_output=True,check=False)
    raw=result.stdout+result.stderr;(CACHE/(name+'.log')).write_bytes(raw)
    return {'name':name,'command':args,'exit':result.returncode,'output':raw.decode('utf-8',errors='replace')}
commands=[
 ('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check','--cache-dir',str(CACHE/'ruff'),*FILES]),
 ('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check','--cache-dir',str(CACHE/'ruff'),*FILES]),
 ('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--follow-imports=silent','--cache-dir',str(CACHE/'mypy'),*FILES]),
]
with ThreadPoolExecutor(max_workers=3)as pool:results=list(pool.map(run,commands))
(CACHE/'static.json').write_text(json.dumps({'source_pins':{p:sha((ROOT/p).read_bytes())for p in FILES},'results':results},indent=2)+'\n',encoding='utf-8',newline='\n')
for r in results:print(r['name'],r['exit'],r['output'].strip())
assert all(r['exit']==0 for r in results)
def definitions(tree):
    result={}
    for node in tree.body:
        if isinstance(node,ast.FunctionDef):result[node.name]=node
        if isinstance(node,ast.ClassDef):
            for child in node.body:
                if isinstance(child,ast.FunctionDef):result[node.name+'.'+child.name]=child
    return result
proof={}
for relative in FILES:
    before=(CACHE/'preimages'/relative).read_bytes();after=(ROOT/relative).read_bytes()
    old,new=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'))
    original,current=definitions(old),definitions(new)
    changed=sorted(n for n in original if ast.dump(original[n],include_attributes=False)!=ast.dump(current[n],include_attributes=False))
    added=sorted(set(current)-set(original))
    if relative.endswith('supervisor.py'):
        assert changed==['Supervisor.__init__','Supervisor._installation_begin','Supervisor._installation_finish','Supervisor._installation_invalidate','Supervisor._installation_tick','Supervisor.close'],changed
        assert not added
        for name in ('Supervisor._require_installation','Supervisor._installation_due','Supervisor._installation_cancel','Supervisor._installation_poll','Supervisor._reap','Supervisor._invalidate_helper','Supervisor._abort','Supervisor.stop'):
            assert ast.dump(original[name],include_attributes=False)==ast.dump(current[name],include_attributes=False),name
        role=next(n for n in new.body if isinstance(n,ast.ClassDef)and n.name=='Supervisor')
        oldrole=next(n for n in old.body if isinstance(n,ast.ClassDef)and n.name=='Supervisor')
        oldmethod={n.name:n for n in oldrole.body if isinstance(n,ast.FunctionDef)}
        for index,node in enumerate(role.body):
            if isinstance(node,ast.FunctionDef)and 'Supervisor.'+node.name in changed:role.body[index]=oldmethod[node.name]
        assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
    else:
        assert changed==['_fresh_projection_generation'],changed
        assert added==['test_unknown_then_withdrawn_publication_recovers_only_after_new_accepted_measurement'],added
        assert all(ast.dump(original[n],include_attributes=False)==ast.dump(current[n],include_attributes=False)for n in original if n.startswith('test_'))
        for index,node in enumerate(new.body):
            if isinstance(node,ast.FunctionDef)and node.name=='_fresh_projection_generation':new.body[index]=original[node.name]
        new.body=[n for n in new.body if not(isinstance(n,ast.FunctionDef)and n.name in added)]
        assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
    assert b'\r'not in after
    target=CACHE/'frozen-source'/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(after)
    (CACHE/(Path(relative).name+'.patch')).write_text(''.join(difflib.unified_diff(before.decode('utf-8').splitlines(keepends=True),after.decode('utf-8').splitlines(keepends=True),fromfile=relative+'.before',tofile=relative)),encoding='utf-8',newline='\n')
    proof[relative]={'before_sha256':sha(before),'after_sha256':sha(after),'changed_functions':changed,'added_functions':added}
assert (ROOT/'deploy/router/brain_startup_coordinator.py').read_bytes()==(CACHE/'preimages/deploy/router/brain_startup_coordinator.py').read_bytes()
tree=ast.parse((ROOT/FILES[1]).read_text(encoding='utf-8'))
for node in ast.walk(tree):
    if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=='parametrize':
        value=ast.literal_eval(node.args[0]);assert'request'not in(value.replace(' ','').split(',')if isinstance(value,str)else value)
payload={'source_pins_and_scope':proof,'all_causal_test_functions_and_assertions_AST_exact':True,'admission_and_retry_methods_AST_exact':True,'all_source_outside_sixKernel_methods_AST_exact':True,'all_test_outside_onehelper_and_oneNEWfunction_AST_exact':True,'coordinator135_bytes_held':True,'reserved_request_clear':True,'pytest_imported_for_preflight':False,'native_executed':False}
(CACHE/'source-proof.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(payload))

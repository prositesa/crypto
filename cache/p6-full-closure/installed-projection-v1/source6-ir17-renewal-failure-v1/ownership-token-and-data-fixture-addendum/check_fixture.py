import ast
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE=Path(__file__).parent
OUT=CACHE/'fixture-repair'
OUT.mkdir(exist_ok=True)
REL='tests/unit/deploy/test_brain_version_cold_start.py'
def sha(data):return hashlib.sha256(data).hexdigest()
def run(row):
    name,args=row
    result=subprocess.run(args,cwd=ROOT,capture_output=True,check=False)
    (OUT/(name+'.log')).write_bytes(result.stdout+result.stderr)
    return {'name':name,'command':args,'exit':result.returncode,'output':(result.stdout+result.stderr).decode('utf-8',errors='replace')}
commands=[
 ('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check','--cache-dir',str(OUT/'ruff'),REL]),
 ('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check','--cache-dir',str(OUT/'ruff'),REL]),
 ('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--follow-imports=silent','--cache-dir',str(OUT/'mypy'),REL]),
]
with ThreadPoolExecutor(max_workers=3)as pool:results=list(pool.map(run,commands))
(OUT/'static.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8',newline='\n')
for r in results:print(r['name'],r['exit'],r['output'].strip())
assert all(r['exit']==0 for r in results)
before=(CACHE/'preimages'/REL).read_bytes()
after=(ROOT/REL).read_bytes()
old,new=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'))
oldfunc={n.name:ast.dump(n,include_attributes=False)for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newfunc={n.name:ast.dump(n,include_attributes=False)for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
changed=[n for n in oldfunc if oldfunc[n]!=newfunc[n]]
assert changed==['_publication_data_profile']
assert set(oldfunc)==set(newfunc)
assert b'\r'not in after
for relative in ('deploy/router/supervisor.py','deploy/router/brain_startup_coordinator.py'):
    assert (ROOT/relative).read_bytes()==(CACHE/'preimages'/relative).read_bytes()
(OUT/'source.py').write_bytes(after)
proof={'before_sha256':sha(before),'after_sha256':sha(after),'only_changed_function':changed,'all_30_test_functions_and_payloads_AST_exact':True,'all_production_preimages_held':True,'privileged_port':'Only coor.os.fchown DATA mapping exact requested0:0 to actual measured tester uid/gid through nativefchown. Other attributes dynamically delegate real os, so live fd/fsync/read spies still operate and Kernel.os is untouched. Nativefstat inode/uid/gid facts unchanged; no fake Root ownership.','native_executed':False}
(OUT/'READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(proof))

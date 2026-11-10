import ast
import hashlib
import json
import subprocess
from pathlib import Path
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1')
b=Path(__file__).parent
base='bcfdeb5b693ce5e25fe0ed7d8bd30f6b1b6510b3'
paths=['tests/unit/deploy/test_si9_route_b_controls.py','tests/unit/scaffold/test_linux_gate_router.py']
changed={}
for p in paths:
    old=ast.parse(subprocess.check_output(['git','show',base+':'+p],cwd=w).decode('utf-8'))
    new=ast.parse((w/p).read_text(encoding='utf-8'))
    nodes=lambda t:{n.name:ast.dump(n,include_attributes=False) for n in ast.walk(t) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    o,n=nodes(old),nodes(new)
    changed[p]=[k for k in o if o[k]!=n[k]]
    if p==paths[0]:
        assert not [k for k in changed[p] if k.startswith(('_si9b_','_root_si9b_'))]
assert len(changed[paths[0]])==5
print(changed)
assert len(changed[paths[1]])==3  # Includes the changed nested reader callback.
control='scripts/linux_si9_root_control.py'
assert (w/control).read_bytes()==subprocess.check_output(['git','show',base+':'+control],cwd=w)
packet={'format':'uid.routeb.current-failed-fixture-remedy.v1','base':base,'status':'STATIC2_GREEN_HOST_FAILED_DATA11_RETURNED_STEP4_MEASUREMENT_UNRUN','changed_old_functions':changed,'all_other_old_function_ast_exact':True,'native_oracle_functions_and_control_bytes_exact':True,'native_ast_pin_unchanged':'da70b272791527374912b3661323a2d2b118e1e801da5c1c1b6d73d0451660f5','assertions135_native_unchanged':True,'file_hashes':{p:hashlib.sha256((w/p).read_bytes()).hexdigest() for p in paths},'static':{'ruff2':0,'format2':0,'mypy2':0},'HOST':'11 previously failed DATA functions/parameters only; original AST bodies extracted, no tests/conftest import; no native or7136 replay','step4':'Bounded scalar soft/hard/open_count before original bootstrap; original stdout/stderr now owned pipe; original first-status/state pins/limits/selftest unchanged; actual FD_HEADROOM cause UNKNOWN','preparation_failures':['DATA loader initially omitted compilation then_ACTS; fixed loader only.','Exact-one occurrence assumption invalid for fresh two dirs and data-volume insertion intentionally retaining old text; fixed exact one replacement witness, original damage payload unchanged.','Ruff print policy corrected to owned UTF8 stream.write, no waiver.'],'next':'Root focused failed fixture subset then2 Step4 measurement only; KIT/source metadata precise rebind after new commit, no automatic operator readiness.'}
(b/'UID_CURRENT_FIX_SOURCE_PACKET.json').write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(b/'UID_CURRENT_FIX_SOURCE.patch').write_bytes(subprocess.check_output(['git','diff','--',*paths],cwd=w))
print(json.dumps(packet,indent=2))

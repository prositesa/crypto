from pathlib import Path
import ast
import json
import os
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-market-quantity'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/market-lot-fidelity-v1'
P=R/'.venv/Scripts/python.exe'
files=['src/trader_domain/venue_profile.py','src/trader_domain/venue_core.py','tests/unit/sim/test_venue_profile.py','tests/unit/sim/test_venue_core.py']
env=dict(os.environ);env['MYPYPATH']=str(W/'src')
records=[]
for label,args in [('format',['-m','ruff','format',*[str(W/f) for f in files]]),('ruff',['-m','ruff','check',*[str(W/f) for f in files]]),('mypy',['-m','mypy','--config-file',str(W/'pyproject.toml'),*[str(W/f) for f in files]])]:
 run=subprocess.run([str(P),'-I','-B','-X','utf8',*args],cwd=R,env=env,capture_output=True,encoding='utf-8',errors='replace');(Q/f'HOST_{label}.log').write_text(run.stdout+run.stderr,encoding='utf-8');records.append({'label':label,'exit':run.returncode,'MYPYPATH':env['MYPYPATH']});print(run.stdout+run.stderr,flush=True)
 (Q/'HOST_STATIC.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
 if run.returncode:raise SystemExit(run.returncode)
selectors=[];count=0
for name in files[2:]:
 old=ast.parse((Q/('ORIGINAL_'+Path(name).name)).read_text(encoding='utf-8'));new=ast.parse((W/name).read_text(encoding='utf-8'));originals={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
 for node in new.body:
  if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in originals:assert ast.dump(node,include_attributes=False)==originals[node.name],node.name
  if isinstance(node,ast.FunctionDef) and node.name.startswith('test_') and node.name not in originals:
   selectors.append(str(W/name)+'::'+node.name);cases=1
   for deco in node.decorator_list:
    if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
     names=ast.literal_eval(deco.args[0]);names=names.split(',') if isinstance(names,str) else names;assert 'request' not in [n.strip() for n in names];cases*=len(ast.literal_eval(deco.args[1]))
   count+=cases
assert count==15,count
(Q/'SELECTORS.json').write_text(json.dumps({'selectors':selectors,'cases':count,'host':'Windows3.14.6 DIAGNOSTIC ONLY; targetLinux/nativeARM/gates stillUNRUN'},indent=2)+'\n',encoding='utf-8')
# Run only pure immutable profile/matching logic through the locked development
# environment, with the task source explicitly first. No service/production role.
sys.path[:0]=[str(W/'src'),str(W)]
import pytest
import trader_domain.venue_profile as module
assert Path(module.__file__).resolve()==(W/'src/trader_domain/venue_profile.py').resolve()
print('HOST_ONLY_NEW15_WINDOWS_PYTHON '+sys.version,flush=True)
exit_code=pytest.main(['-q','-c',str(W/'pyproject.toml'),'--rootdir',str(W),'-x',*selectors]);(Q/'HOST_NEW15_EXIT.json').write_text(json.dumps({'exit':int(exit_code),'cases_requested':15,'acceptance':'HOST_DIAGNOSTIC_NOT_NATIVE_LINUX_GATE_OR_PHASE'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(exit_code)

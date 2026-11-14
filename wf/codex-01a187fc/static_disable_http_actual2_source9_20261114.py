"""Exact9 static tools only; no product/test import or runtime qualification."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = H / 'disable-http-actual2-integration-claim-v1'
E = H / 'disable-http-actual2-integration-author-v1'
N = E / 'static-source9-001'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
claim = json.loads((C / 'CLAIM.json').read_bytes())
pins = {p:v['sha256'] for p,v in claim['forecast']['prospective_source9_metadata_and_pins'].items()}
paths = list(pins)
assert len(paths) == 9
inputs = json.loads((C / 'INPUT_QUALIFICATION.json').read_bytes())
fixed = {p:v['prospective_sha256'] for p,v in inputs.items() if p not in pins}
assert 'deploy/router/bootstrap.toml' not in fixed
assert {p:sha((W/p).read_bytes()) for p in pins} == pins
assert {p:sha((W/p).read_bytes()) for p in fixed} == fixed
tools = {name: R / ('.venv/Scripts/' + name + '.exe') for name in ('ruff','mypy')}
tool_pins = {name:sha(path.read_bytes()) for name,path in tools.items()}
assert not N.exists()
N.mkdir()
commands = {
    'ruff':[str(tools['ruff']),'check','--no-cache',*paths],
    'format':[str(tools['ruff']),'format','--check',*paths],
    'mypy':[str(tools['mypy']),'--strict','--cache-dir',str(E/'mypy-source9'),*paths],
}
env = dict(os.environ, MYPYPATH=str(W/'src'), PYTHONDONTWRITEBYTECODE='1')
def run(item):
    name, command = item
    child = subprocess.Popen(command,cwd=W,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    out,err = child.communicate()
    (N/(name+'.stdout')).write_bytes(out)
    (N/(name+'.stderr')).write_bytes(err)
    return name, {'command':command,'pid':child.pid,'exit':child.returncode,
                  'stdout_sha256':sha(out),'stderr_sha256':sha(err),
                  'output':out.decode('utf-8',errors='replace')+err.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool:
    checks = dict(pool.map(run,commands.items()))
assert {p:sha((W/p).read_bytes()) for p in pins} == pins
assert {p:sha((W/p).read_bytes()) for p in fixed} == fixed
assert {name:sha(path.read_bytes()) for name,path in tools.items()} == tool_pins
result = {'source9':pins,'fixed_dependencies':fixed,'before_after_exact':True,
          'tool_paths':{k:str(v) for k,v in tools.items()},'tool_sha256':tool_pins,
          'cwd':str(W),'MYPYPATH':str(W/'src'),'product_test_imports_runtime':False,'checks':checks,
          'status':'PASS_STATIC_ONLY' if all(x['exit']==0 for x in checks.values()) else 'RED_STATIC_STOP'}
(N/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'result_sha256':sha((N/'RESULT.json').read_bytes()),'status':result['status'],
                  'checks':{k:{'exit':v['exit'],'output':v['output']} for k,v in checks.items()},
                  'fixed_inputs':len(fixed)},indent=2))
raise SystemExit(0 if all(x['exit']==0 for x in checks.values()) else 1)

from pathlib import Path
import subprocess,os,hashlib,json,ast
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings';Q=Path(__file__).parent;BASE='3fb5a2f7d97ce8ca5520c63069d41cc23fb8797e'
FILES=['src/trader/sys/service/paper_runtime.py','tests/unit/service/test_native_paper_system_settings.py']
def run(*a,env=None):return subprocess.run(a,cwd=W,env=env,capture_output=True,check=True).stdout
assert run('git','rev-parse','HEAD').decode().strip()==BASE
env=dict(os.environ,MYPYPATH=str(W/'src'));checks=[]
for label,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*FILES]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*FILES]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),*FILES,'--follow-imports=silent'])]:
 raw=run(*args,env=env);(Q/f'WORKER_ENTRY_{label}.log').write_bytes(raw);checks.append({'exit':0,'argv':args,'sha256':hashlib.sha256(raw).hexdigest()})
def fns(s):
 out={}
 def walk(body,p=''):
  for n in body:
   if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
    k=p+n.name
    if not isinstance(n,ast.ClassDef):out[k]=ast.dump(n,include_attributes=False)
    walk(n.body,k+'.')
 walk(ast.parse(s).body);return out
changes={}
for rel in FILES:
 b=fns(run('git','show',f'{BASE}:{rel}').decode('utf-8'));a=fns((W/rel).read_text(encoding='utf-8'));changes[rel]=[n for n in b if b[n]!=a[n]]
assert changes[FILES[0]]==['NativePaperRuntime._check_system_workers']
assert changes[FILES[1]]==['test_actual_worker_completion_refuses_after_binding_and_restores','test_actual_worker_completion_refuses_after_binding_and_restores.scenario']
p=W/'docs/HANDOFF.md';t=p.read_text(encoding='utf-8');line=next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
t=t.replace(line,line+' NewRuntime worker entry now calls the defining-issued metadata check BEFORE Event/worker-role use; postbinding controls invoke that actual consumer entry rather than checker alone. Static2GREEN; no other product/testnode change/native.',1);p.write_text(t,encoding='utf-8',newline='\n')
run('git','add',*FILES,'docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','Check defining worker completion before native execution entry');run('git','push','origin','codex/p5-native-paper-system-settings')
v={'head':run('git','rev-parse','HEAD').decode().strip(),'base':BASE,'changed':changes,'checks':checks,'native':0,'grade':'SOURCE_ENTRY_FIX_PENDING_ACTUAL_CONTEXT_SUPPLIER_NOT_READY'}
raw=(json.dumps(v,indent=2)+'\n').encode();(Q/'WORKER_ENTRY_SOURCE.json').write_bytes(raw);print(json.dumps({'head':v['head'],'sha256':hashlib.sha256(raw).hexdigest()}))

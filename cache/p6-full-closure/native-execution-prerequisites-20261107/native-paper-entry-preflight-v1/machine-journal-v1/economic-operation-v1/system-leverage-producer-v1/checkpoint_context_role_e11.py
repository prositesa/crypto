from pathlib import Path
import subprocess,os,ast,json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings';Q=Path(__file__).parent
BASE='3c09628d9e0be33af652d1b63c1c33db3f396b73';rel='src/trader/risk/native_paper.py'
def run(*args,env=None):
 p=subprocess.run(args,cwd=W,env=env,capture_output=True,check=True);return p.stdout
def funcs(raw):
 s=raw.decode('utf-8');out={}
 def walk(body,pre=''):
  for n in body:
   if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
    key=pre+n.name
    if not isinstance(n,ast.ClassDef):out[key]=ast.dump(n,include_attributes=False)
    walk(n.body,key+'.')
 walk(ast.parse(s).body);return out
assert run('git','rev-parse','HEAD').decode().strip()==BASE
b,a=funcs(run('git','show',f'{BASE}:{rel}')),funcs((W/rel).read_bytes());changed=[n for n in b if b[n]!=a[n]]
assert changed==['_NativePaperIssuer.canonical','_make_native_paper_issuer'],changed
env=dict(os.environ,MYPYPATH=str(W/'src'));checks=[]
for label,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',rel]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',rel]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),rel,'--follow-imports=silent'])]:
 raw=run(*args,env=env);p=Q/f'CONTEXT_ROLE_{label}.log';p.write_bytes(raw);checks.append({'argv':args,'exit':0,'sha256':hashlib.sha256(raw).hexdigest()})
p=W/'docs/HANDOFF.md';t=p.read_text(encoding='utf-8');line=next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
t=t.replace(line,line+' Context defining-role Risk cofactor nowauthored: only actual _native_system_context module role added to existing issuer.economic; codewitness retains originalCode/closuretuple/cellCONTENTS refs and authenticates before invocation. Native import/currentPG intentionally waits UID actualwrapper supplier; no fake type stub or fallback.',1);p.write_text(t,encoding='utf-8',newline='\n')
p=W/'AGENTS.md';p.write_text(p.read_text(encoding='utf-8')+'\nA closed function role must preserve original closure cell contents as well as\nCode/globals and cell identities. Transporting Context is not execution authority;\nactual original Work/physical Future/thread ownership must still hold before SQL.\n',encoding='utf-8',newline='\n')
run('git','add',rel,'docs/HANDOFF.md','AGENTS.md');run('git','diff','--cached','--check');run('git','commit','-m','Qualify closed SYSTEM Context wrapper in original native issuer')
run('git','push','origin','codex/p5-native-paper-system-settings')
v={'head':run('git','rev-parse','HEAD').decode().strip(),'base':BASE,'grade':'SOURCE_ROLE_COFACTOR_WAITING_ACTUAL_UID_CONTEXT_SUPPLIER_NOT_READY','only_changed_old':changed,'other_old_functions_AST_exact':len(b)-len(changed),'sha256':hashlib.sha256((W/rel).read_bytes()).hexdigest(),'checks':checks,'native':0}
raw=(json.dumps(v,indent=2)+'\n').encode();(Q/'CONTEXT_ROLE_SOURCE_WIP.json').write_bytes(raw);print(json.dumps({'head':v['head'],'proof_sha256':hashlib.sha256(raw).hexdigest()}))

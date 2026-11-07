from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'; Q=Path(__file__).parent
# Previous preparation stopped at a literal assertion, before any native run.
(Q/'PRE_NATIVE_PARTIAL_FAILURE.json').write_text(json.dumps({'phase':'author_preflight','native_launched':False,'findings':['wrapper phrase is a tuple member, not a standalone assertion','C:/Python314 has no ruff; use canonical existing venv tools','extra closing parenthesis in new STATUS canonical fixture repaired before import']},indent=2)+'\n',encoding='utf-8')
p=W/'tests/unit/deploy/test_brain_version_startup.py'; t=p.read_text(encoding='utf-8')
old='owner.resolve(startup._canonical(json.loads(_version(kind="STATUS", model="sonnet")))))'; assert t.count(old)==1
p.write_text(t.replace(old,'owner.resolve(startup._canonical(json.loads(_version(kind="STATUS", model="sonnet"))))',1),encoding='utf-8',newline='\n')
p=W/'tests/unit/deploy/test_wrappers_static.py'; t=p.read_text(encoding='utf-8'); old='"No new image build",'; assert t.count(old)==1
p.write_text(t.replace(old,'"not built or accepted",',1),encoding='utf-8',newline='\n')
pins=[]
for name in ['test_image_context.py','test_brain_clock_daemon_relay.py','test_brain_status_cancel_native.py']:
 p=W/'tests/unit/deploy'/name; t=p.read_text(encoding='utf-8')
 for node in ast.walk(ast.parse(t)):
  if isinstance(node,ast.Dict):
   for k,v in zip(node.keys,node.values,strict=True):
    if isinstance(k,ast.Constant) and isinstance(k.value,str) and k.value.endswith('.py') and isinstance(v,ast.Constant) and isinstance(v.value,str) and len(v.value)==64:
     source=W/'deploy/router'/k.value
     if source.exists():
      actual=hashlib.sha256(source.read_bytes()).hexdigest()
      if actual!=v.value:
       assert t.count(v.value)==1
       t=t.replace(v.value,actual,1); pins.append({'test':name,'source':k.value,'before':v.value,'after':actual})
 p.write_text(t,encoding='utf-8',newline='\n')
(Q/'PIN_SOURCE_QUALIFICATION.json').write_text(json.dumps({'pin_changes':pins,'authority':'exact current committed sources only; no source mutation, native selftest acceptance or software approval','preexisting_parent_sources':'spawn_helper/home/account_operations preexisting a5c2; child150 coordinator/probe/root_policy reviewed source'},indent=2)+'\n',encoding='utf-8')
paths=['tests/unit/deploy/test_brain_root_policy.py','tests/unit/deploy/test_brain_spawn_helper.py','tests/unit/deploy/test_brain_version_startup.py','tests/unit/deploy/test_wrappers_static.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_status_cancel_native.py','tests/architecture/test_status_current_scope.py']
for name in paths: ast.parse((W/name).read_text(encoding='utf-8'))
results=[]
for argv in [[str(R/'.venv/Scripts/ruff.exe'),'format',*paths],[str(R/'.venv/Scripts/ruff.exe'),'check',*paths],[str(R/'.venv/Scripts/mypy.exe'),'--strict',*paths]]:
 p=subprocess.run(argv,cwd=W,text=True,encoding='utf-8',capture_output=True)
 results.append({'argv':argv,'exit':p.returncode,'output':p.stdout+p.stderr})
 (Q/'STATIC_V1.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
 print(p.stdout,p.stderr)
 if p.returncode: raise SystemExit(p.returncode)
print('static qualified; native UNRUN')

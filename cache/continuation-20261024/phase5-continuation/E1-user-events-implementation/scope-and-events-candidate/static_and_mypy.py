from pathlib import Path
import ast,hashlib,json,subprocess,os,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/codex-p5-e1-vocabulary';B=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate'
p='tests/architecture/test_tripwires.py';f=B/'source'/p;raw=f.read_text(encoding='utf-8');old='all((isinstance(n, ast.Constant) and isinstance(n.value, str) for n in values.elts))';new='all(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in values.elts)';assert raw.count(old)==1
s=raw.replace(old,new);assert ast.dump(ast.parse(raw))==ast.dump(ast.parse(s));f.write_text(s,encoding='utf-8',newline='\n');ruff=R/'.venv/Scripts/ruff.exe'
fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=f.read_bytes(),capture_output=True,cwd=R);assert fmt.returncode==0;f.write_bytes(fmt.stdout)
check=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=R)
static={'path':p,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'ruff_exit':check.returncode,'format_exit':fmt.returncode,'log':(check.stdout+check.stderr).decode(),'scope_source_green_reused':True};(B/'proof/static-r3.json').write_text(json.dumps(static,indent=2)+'\n',encoding='utf-8');assert check.returncode==0,static
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
paths=['tests/architecture/rules/scope.py',p]
context=paths+['pyproject.toml','tests/architecture/rules/sources.py','tests/architecture/rules/imports.py','tests/conftest.py','src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py']
before={p:sha(W/p) for p in context};cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-m','mypy','--config-file',str(W/'pyproject.toml'),'--cache-dir',str(B/'proof/mypy-cache')]
for p in paths:cmd+=['--shadow-file',str(W/p),str(B/'source'/p)]
cmd += [str(W/p) for p in paths]
request={'argv':cmd,'cwd':str(W),'context_pins_before':before,'source_only_typed_analysis':True,'no_product_imports_tests_native':True,'no_mirror':True};(B/'proof/mypy-request.json').write_text(json.dumps(request,indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();env['PYTHONPYCACHEPREFIX']=str(B/'proof/pycache');start=time.monotonic_ns();r=subprocess.run(cmd,cwd=W,env=env,capture_output=True);rawlog=r.stdout+r.stderr;(B/'proof/mypy.log').write_bytes(rawlog)
after={p:sha(W/p) for p in context};assert before==after
res={'exit':r.returncode,'elapsed_ns':time.monotonic_ns()-start,'log_sha256':hashlib.sha256(rawlog).hexdigest(),'context_8pins_unchanged':True,'shadow_only':paths,'log':rawlog.decode(errors='replace')};(B/'proof/mypy-result.json').write_text(json.dumps(res,indent=2)+'\n',encoding='utf-8');print(json.dumps({'static':static,'mypy':res},indent=2))

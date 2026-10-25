from pathlib import Path
import ast,hashlib,json,os,subprocess,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/codex-p5-e1-vocabulary';B=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate'
p='tests/architecture/test_tripwires.py';f=B/'source'/p;s=f.read_text(encoding='utf-8')
(B/'proof/pre-type-r2-tripwires.py').write_text(s,encoding='utf-8');(B/'proof/mypy-r1.log').write_bytes((B/'proof/mypy.log').read_bytes());(B/'proof/mypy-r1-result.json').write_bytes((B/'proof/mypy-result.json').read_bytes());(B/'proof/mypy-r1-request.json').write_bytes((B/'proof/mypy-request.json').read_bytes())
needle='        if isinstance(n, ast.TypeAlias)\n        and isinstance(n.name, ast.Name)\n        and n.name.id == "UserEvent"\n';assert s.count(needle)==2
s=s.replace(needle,'        if isinstance(n, ast.TypeAlias) and n.name.id == "UserEvent"\n')
f.write_text(s,encoding='utf-8',newline='\n');ruff=R/'.venv/Scripts/ruff.exe'
fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=f.read_bytes(),capture_output=True,cwd=R);assert fmt.returncode==0;f.write_bytes(fmt.stdout)
check=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=R)
static={'path':p,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'ruff_exit':check.returncode,'format_exit':fmt.returncode,'log':(check.stdout+check.stderr).decode(),'scope_source_green_reused':True,'type_refinement':'TypeAlias.name is native ast.Name in actual Python AST; redundant isinstance removed twice, no casts/ignores'};(B/'proof/static-r4.json').write_text(json.dumps(static,indent=2)+'\n',encoding='utf-8');assert check.returncode==0,static
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();paths=['tests/architecture/rules/scope.py',p]
context=paths+['pyproject.toml','tests/architecture/rules/sources.py','tests/architecture/rules/imports.py','tests/conftest.py','src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py'];before={p:sha(W/p) for p in context}
cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-m','mypy','--config-file',str(W/'pyproject.toml'),'--cache-dir',str(B/'proof/mypy-cache-r2')]
for p in paths:cmd+=['--shadow-file',str(W/p),str(B/'source'/p)]
cmd += [str(W/p) for p in paths];request={'argv':cmd,'cwd':str(W),'context_pins_before':before,'no_product_imports_tests_native':True,'no_mirror':True};(B/'proof/mypy-request.json').write_text(json.dumps(request,indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();env['PYTHONPYCACHEPREFIX']=str(B/'proof/pycache-r2');start=time.monotonic_ns();r=subprocess.run(cmd,cwd=W,env=env,capture_output=True);log=r.stdout+r.stderr;(B/'proof/mypy.log').write_bytes(log);assert before=={p:sha(W/p) for p in context}
res={'exit':r.returncode,'elapsed_ns':time.monotonic_ns()-start,'log_sha256':hashlib.sha256(log).hexdigest(),'context_8pins_unchanged':True,'shadow_only':paths,'log':log.decode(errors='replace')};(B/'proof/mypy-result.json').write_text(json.dumps(res,indent=2)+'\n',encoding='utf-8');print(json.dumps({'static':static,'mypy':res},indent=2))

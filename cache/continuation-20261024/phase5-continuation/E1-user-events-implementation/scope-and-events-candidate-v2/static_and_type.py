from pathlib import Path
import ast,hashlib,json,subprocess,os,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/codex-p5-e1-vocabulary';B=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate-v2'
p='tests/architecture/test_tripwires.py';f=B/'source'/p;s=f.read_text(encoding='utf-8');(B/'proof/pre-style-tripwires.py').write_text(s,encoding='utf-8')
lines=s.splitlines(keepends=True);tree=ast.parse(s);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_e1_expiry_fault');edits=[]
for n in ast.walk(fn):
 if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.lineno==n.end_lineno and len(lines[n.lineno-1].rstrip())>100 and len(n.value.splitlines(keepends=True))>1:
  pieces=n.value.splitlines(keepends=True);new='(\n'+''.join(' '*(n.col_offset+4)+repr(v)+'\n' for v in pieces)+' '*n.col_offset+')';edits.append((n.lineno-1,n.col_offset,n.end_col_offset,new))
for row,lo,hi,new in sorted(edits,reverse=True):lines[row]=lines[row][:lo]+new+lines[row][hi:]
new=''.join(lines);assert ast.dump(ast.parse(s))==ast.dump(ast.parse(new));f.write_text(new,encoding='utf-8',newline='\n')
ruff=R/'.venv/Scripts/ruff.exe';fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=f.read_bytes(),capture_output=True,cwd=R);assert fmt.returncode==0;f.write_bytes(fmt.stdout)
r=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=R);stat={'path':p,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'format_exit':fmt.returncode,'ruff_exit':r.returncode,'log':(r.stdout+r.stderr).decode(),'split_constants_ast_exact':len(edits)};(B/'proof/static-r2.json').write_text(json.dumps(stat,indent=2)+'\n',encoding='utf-8');assert r.returncode==0,stat
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();paths=['tests/architecture/rules/scope.py',p];context=paths+['pyproject.toml','tests/architecture/rules/sources.py','tests/architecture/rules/imports.py','tests/conftest.py','src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py'];before={p:sha(W/p) for p in context}
cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-m','mypy','--config-file',str(W/'pyproject.toml'),'--cache-dir',str(B/'proof/mypy-cache')]
for p in paths:cmd+=['--shadow-file',str(W/p),str(B/'source'/p)]
cmd += [str(W/'tests/architecture/test_tripwires.py')];req={'argv':cmd,'cwd':str(W),'context_pins_before':before,'target_only_changed_tripwires':True,'coherent_both_shadowfiles':True,'no_mirror_product_imports_native':True};(B/'proof/mypy-request.json').write_text(json.dumps(req,indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();env['PYTHONPYCACHEPREFIX']=str(B/'proof/pycache');start=time.monotonic_ns();r=subprocess.run(cmd,cwd=W,env=env,capture_output=True);log=r.stdout+r.stderr;(B/'proof/mypy.log').write_bytes(log);assert before=={p:sha(W/p) for p in context};res={'exit':r.returncode,'elapsed_ns':time.monotonic_ns()-start,'log_sha256':hashlib.sha256(log).hexdigest(),'context_pins_unchanged':True,'log':log.decode(errors='replace')};(B/'proof/mypy-result.json').write_text(json.dumps(res,indent=2)+'\n',encoding='utf-8');print(json.dumps({'static':stat,'mypy':res},indent=2))

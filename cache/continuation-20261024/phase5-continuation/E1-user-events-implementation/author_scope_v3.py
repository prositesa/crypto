from pathlib import Path
import ast,hashlib,json,subprocess,os,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/kimi-p6-chatgpt'
E=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation';V2=E/'scope-and-events-candidate-v2';B=E/'scope-and-events-candidate-v3'
assert hashlib.sha256((V2/'proof/source-ready.json').read_bytes()).hexdigest()=='50f26799cb8d55172733b6bf0092cd3caadf902bb42c49178b62cf59215f77cf'
for p in ('tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'):
 for sub in ('preimages','source'):(B/sub/Path(p).parent).mkdir(parents=True,exist_ok=True)
 (B/'preimages'/p).write_bytes((V2/'source'/p).read_bytes());(B/'source'/p).write_bytes((V2/'source'/p).read_bytes())
(B/'proof').mkdir(parents=True,exist_ok=True)
p='tests/architecture/test_tripwires.py';f=B/'source'/p;s=f.read_text(encoding='utf-8')
needle='''    """Definition-time expressions only; frozen legal validator bodies remain unexamined."""
''';assert s.count(needle)==1
s=s.replace(needle,needle+'''    allowed = {
        "_detach_key", "_scope_matches_key", "_position_scopes_match", "_symbol_scope_matches",
        "_detach_close_info", "_no_invented_native_times",
    }
    assert method.name in allowed, "only frozen validator names; no definition-time class hooks"
''')
needle='''    class_changes = {
''';assert s.count(needle)==1
s=s.replace(needle,needle+'''        "class-init-subclass-hook": (
            "class _InstrumentRecord(_EventRecord):",
            "class _InstrumentRecord(_EventRecord):\\n"
            "    def __init_subclass__(cls):\\n"
            '        globals()["Field"] = lambda *args, **kwargs: None',
        ),
''')
needle='        "class-global-field",\n';assert s.count(needle)==1;s=s.replace(needle,'        "class-init-subclass-hook",\n'+needle)
ast.parse(s);f.write_text(s,encoding='utf-8',newline='\n');ruff=R/'.venv/Scripts/ruff.exe'
fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=f.read_bytes(),capture_output=True,cwd=R);assert fmt.returncode==0;assert ast.dump(ast.parse(s))==ast.dump(ast.parse(fmt.stdout));f.write_bytes(fmt.stdout)
r=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=R);stat={'path':p,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'format_exit':fmt.returncode,'ruff_exit':r.returncode,'log':(r.stdout+r.stderr).decode(),'scope_and_table_V2_unchanged_reused':True};(B/'proof/static.json').write_text(json.dumps(stat,indent=2)+'\n',encoding='utf-8');assert r.returncode==0,stat
# Actual PR15, not the PR13 inspection worktree.
W=R/'.claude/worktrees/codex-p5-e1-vocabulary';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();paths=['tests/architecture/rules/scope.py',p];context=paths+['pyproject.toml','tests/architecture/rules/sources.py','tests/architecture/rules/imports.py','tests/conftest.py','src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py'];before={p:sha(W/p) for p in context}
cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-m','mypy','--config-file',str(W/'pyproject.toml'),'--cache-dir',str(B/'proof/mypy-cache')]
for p in paths:cmd+=['--shadow-file',str(W/p),str(B/'source'/p)]
cmd += [str(W/'tests/architecture/test_tripwires.py')];req={'argv':cmd,'cwd':str(W),'context_pins_before':before,'target_only_changed_tripwires':True,'coherent_both_shadowfiles':True,'no_mirror_product_imports_native':True};(B/'proof/mypy-request.json').write_text(json.dumps(req,indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();env['PYTHONPYCACHEPREFIX']=str(B/'proof/pycache');start=time.monotonic_ns();r=subprocess.run(cmd,cwd=W,env=env,capture_output=True);log=r.stdout+r.stderr;(B/'proof/mypy.log').write_bytes(log);assert before=={p:sha(W/p) for p in context};res={'exit':r.returncode,'elapsed_ns':time.monotonic_ns()-start,'log_sha256':hashlib.sha256(log).hexdigest(),'context_pins_unchanged':True,'log':log.decode(errors='replace')};(B/'proof/mypy-result.json').write_text(json.dumps(res,indent=2)+'\n',encoding='utf-8');print(json.dumps({'static':stat,'mypy':res},indent=2))

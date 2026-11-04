import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');O=pathlib.Path(__file__).parent
roots=[(pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO'),['src/trader/sys/service/control_fallback_files.py','tests/unit/service/test_control_fallback_files.py'],'goal2'),(pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO'),['src/trader/sys/service/control_fallback.py','tests/unit/service/test_control_fallback.py','tests/unit/service/test_control_fallback_temp_failure.py'],'goal3')]
result={};exe=str(B/'.venv/Scripts/python.exe')
for root,paths,tag in roots:
    for path in paths:
        p=root/path;s=p.read_text(encoding='utf-8');c=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=root,input=s.encode('utf-8'),capture_output=True,check=True)
        assert ast.dump(ast.parse(s))==ast.dump(ast.parse(c.stdout.decode('utf-8')));p.write_bytes(c.stdout)
    for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/(tag+'-mypy')),*paths])]:
        c=subprocess.run([exe,'-I','-B','-m',*args],cwd=root,capture_output=True);raw=c.stdout+c.stderr
        (O/f'{tag}-{name}-second.log').write_bytes(raw)
        result[f'{tag}-{name}']={'exit':c.returncode,'sha256':hashlib.sha256(raw).hexdigest()}
        (O/'STATIC-SECOND.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(tag,name,c.returncode,raw.decode('utf-8',errors='replace')[:4000],flush=True)
        if c.returncode:raise SystemExit(c.returncode)

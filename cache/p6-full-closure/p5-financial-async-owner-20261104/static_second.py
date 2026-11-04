from pathlib import Path
import ast, json, os, subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/p6-full-closure/p5-financial-async-owner-20261104'
python=str(root/'.venv/Scripts/python.exe')
names=['src/trader/sys/service/financial_owner.py','tests/unit/service/test_financial_owner.py']
results=[]
for name in names:
    path=out/'files'/name
    raw=path.read_bytes()
    command=[python,'-I','-m','ruff','format','--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',name,'-']
    result=subprocess.run(command,input=raw,capture_output=True,check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8')))==ast.dump(ast.parse(result.stdout.decode('utf-8')))
    path.write_bytes(result.stdout)
    for mode in [('check',),('format','--check')]:
        command=[python,'-I','-m','ruff',*mode,'--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',name,'-']
        result=subprocess.run(command,input=path.read_bytes(),capture_output=True,check=False)
        results.append({'name':name,'mode':mode,'exit':result.returncode,'stdout':result.stdout.decode('utf-8'),'stderr':result.stderr.decode('utf-8')})
(out/'ruff-second.json').write_bytes((json.dumps(results,indent=2)+'\n').encode('utf-8'))
print(json.dumps(results))
env=dict(os.environ)
env['MYPYPATH']=';'.join(str(path) for path in (out/'files/src',out/'files',root/'src',root))
command=[python,'-I','-B','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(root/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache-second')]
for name in ['src/trader/config/keys.py','src/trader/config/deferred.py']:
    command+=['--shadow-file',str(root/name),str(out/'dependency-files'/name)]
command += [str(out/'files'/name) for name in names]
result=subprocess.run(command,cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',check=False)
(out/'mypy-second.log').write_bytes((result.stdout+result.stderr).encode('utf-8'))
(out/'mypy-second.json').write_bytes((json.dumps({'argv':command,'MYPYPATH':env['MYPYPATH'],'exit':result.returncode},indent=2)+'\n').encode('utf-8'))
print(json.dumps({'mypy_exit':result.returncode,'tail':(result.stdout+result.stderr)[-4000:]}))

from pathlib import Path
import ast,json,os,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-e11-config-controls-20261104';python=str(root/'.venv/Scripts/python.exe')
names=['src/trader/config/keys.py','src/trader/config/deferred.py','src/trader/config/registry.py','src/trader/config/consistency.py','tests/unit/config/test_e11_control_keys.py','tests/unit/config/test_properties.py']
results=[]
for name in names:
    path=out/'files'/name;raw=path.read_bytes();ast.parse(raw.decode('utf-8'))
    argv=[python,'-I','-m','ruff','format','--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',name,'-'];done=subprocess.run(argv,input=raw,capture_output=True,check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8')))==ast.dump(ast.parse(done.stdout.decode('utf-8')));path.write_bytes(done.stdout)
    for mode in [('check',),('format','--check')]:
        argv=[python,'-I','-m','ruff',*mode,'--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',name,'-'];done=subprocess.run(argv,input=path.read_bytes(),capture_output=True,check=False)
        results.append({'file':name,'mode':mode,'exit':done.returncode,'stdout':done.stdout.decode('utf-8'),'stderr':done.stderr.decode('utf-8')})
(out/'ruff-second.json').write_bytes((json.dumps(results,indent=2)+'\n').encode('utf-8'));print(json.dumps(results))
env=dict(os.environ);env['MYPYPATH']=';'.join(str(x) for x in (out/'files/src',out/'files',root/'src',root))
argv=[python,'-I','-B','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(root/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache-second')]
for name in names[:4]:argv+=['--shadow-file',str(root/name),str(out/'files'/name)]
argv += [str(out/'files'/name) for name in names]
done=subprocess.run(argv,cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',check=False)
(out/'mypy-second.log').write_bytes((done.stdout+done.stderr).encode('utf-8'));(out/'mypy-second.json').write_bytes((json.dumps({'argv':argv,'MYPYPATH':env['MYPYPATH'],'exit':done.returncode},indent=2)+'\n').encode('utf-8'));print(json.dumps({'mypy_exit':done.returncode,'output':done.stdout+done.stderr}))

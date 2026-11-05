"""Host AST/static-only intended PR48 source projection; no product imports."""
from pathlib import Path
import ast
import io
import json
import os
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO');out=Path(__file__).parent/'high3-repair/v2'
python=str(root/'.venv/Scripts/python.exe')
projection=out/'static-inputs'
if not projection.exists():
    raw=subprocess.check_output(['git','archive','--format=zip','4c1386f1','--','src','tests','pyproject.toml'],cwd=root)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:z.extractall(projection)
names=[p.relative_to(out/'files').as_posix() for p in (out/'files').rglob('*.py')]
assert len(names)==7
results=[]
for rel in names:
    p=out/'files'/rel;raw=p.read_bytes()
    before=out/'before-format'/rel;before.parent.mkdir(parents=True,exist_ok=True)
    if not before.exists():before.write_bytes(raw)
    imports=subprocess.run([python,'-I','-m','ruff','check','--select','I','--fix','--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=raw,capture_output=True,check=True)
    raw=imports.stdout
    args=[python,'-I','-m','ruff','format','--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-']
    done=subprocess.run(args,input=raw,capture_output=True,check=True)
    assert ast.dump(ast.parse(raw))==ast.dump(ast.parse(done.stdout));p.write_bytes(done.stdout)
    for mode in [('check',),('format','--check')]:
        done=subprocess.run([python,'-I','-m','ruff',*mode,'--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=p.read_bytes(),capture_output=True)
        results.append({'path':rel,'mode':mode,'exit':done.returncode,'output':(done.stdout+done.stderr).decode()})
    target=projection/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
(out/'ruff.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print(json.dumps([r for r in results if r['exit']],indent=2))
if any(r['exit'] for r in results):raise SystemExit(1)
env=dict(os.environ);env['MYPYPATH']=str(projection/'src')+';'+str(projection)
argv=[python,'-I','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(projection/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache'),*[str(projection/r) for r in names]]
done=subprocess.run(argv,cwd=projection,env=env,capture_output=True)
(out/'mypy.json').write_text(json.dumps({'argv':argv,'exit':done.returncode},indent=2),encoding='utf-8');(out/'mypy.log').write_bytes(done.stdout+done.stderr)
print((done.stdout+done.stderr).decode());raise SystemExit(done.returncode)

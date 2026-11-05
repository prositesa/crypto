"""Only whole claimed fixture on exact29c source; host AST/static, no execution."""
from pathlib import Path
import ast
import io
import json
import os
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
out=Path(__file__).parent/'high3-repair/admin-binding-fixture-remedy'
projection=out/'static-29c'
python=str(root/'.venv/Scripts/python.exe')
if not projection.exists():
    raw=subprocess.check_output(['git','archive','--format=zip','29c8b773b','--','src','tests','pyproject.toml'],cwd=root)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:z.extractall(projection)
rel='tests/unit/service/test_safety_admin_binding.py';p=out/'files'/rel;raw=p.read_bytes()
done=subprocess.run([python,'-I','-m','ruff','format','--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=raw,capture_output=True,check=True)
assert ast.dump(ast.parse(raw))==ast.dump(ast.parse(done.stdout));p.write_bytes(done.stdout)
results=[]
for mode in [('check',),('format','--check')]:
    d=subprocess.run([python,'-I','-m','ruff',*mode,'--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=p.read_bytes(),capture_output=True)
    results.append({'mode':mode,'exit':d.returncode,'output':(d.stdout+d.stderr).decode()})
(out/'ruff.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(results))
assert all(r['exit']==0 for r in results)
target=projection/rel;target.write_bytes(p.read_bytes())
env=dict(os.environ);env['MYPYPATH']=str(projection/'src')+';'+str(projection)
argv=[python,'-I','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(projection/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache'),str(target)]
d=subprocess.run(argv,cwd=projection,env=env,capture_output=True)
(out/'mypy.json').write_text(json.dumps({'argv':argv,'exit':d.returncode},indent=2),encoding='utf-8');(out/'mypy.log').write_bytes(d.stdout+d.stderr)
print((d.stdout+d.stderr).decode());raise SystemExit(d.returncode)

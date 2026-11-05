"""Static-only sole causal file on ORIGINAL PR48 source, no new producer APIs."""
from pathlib import Path
import ast
import io
import json
import os
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
out=Path(__file__).parent/'high3-repair/causal-old4c'
projection=out/'static-original4c'
python=str(root/'.venv/Scripts/python.exe')
if not projection.exists():
    raw=subprocess.check_output(['git','archive','--format=zip','4c1386f1','--','src','tests','pyproject.toml'],cwd=root)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:z.extractall(projection)
rel='tests/unit/service/test_safety_boot_causal.py';p=out/'files'/rel
raw=p.read_bytes();tree=ast.parse(raw)
assert not any(isinstance(n,ast.ImportFrom) and ('safety_boot' in (n.module or '') or any(a.name=='JournalCustody' for a in n.names)) for n in ast.walk(tree))
for node in ast.walk(tree):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        assert node.args[0].value=='torn' and len(node.args[1].elts)==2
done=subprocess.run([python,'-I','-m','ruff','format','--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=raw,capture_output=True,check=True)
assert ast.dump(ast.parse(raw))==ast.dump(ast.parse(done.stdout));p.write_bytes(done.stdout)
results=[]
for mode in [('check',),('format','--check')]:
    d=subprocess.run([python,'-I','-m','ruff',*mode,'--no-cache','--config',str(projection/'pyproject.toml'),'--stdin-filename',str(root/rel),'-'],input=p.read_bytes(),capture_output=True)
    results.append({'mode':mode,'exit':d.returncode,'output':(d.stdout+d.stderr).decode()})
(out/'ruff.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print(json.dumps(results))
assert all(r['exit']==0 for r in results)
target=projection/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
env=dict(os.environ);env['MYPYPATH']=str(projection/'src')+';'+str(projection)
argv=[python,'-I','-m','mypy','--strict','--explicit-package-bases','--no-incremental','--config-file',str(projection/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache'),str(target)]
d=subprocess.run(argv,cwd=projection,env=env,capture_output=True)
(out/'mypy.json').write_text(json.dumps({'argv':argv,'exit':d.returncode},indent=2),encoding='utf-8');(out/'mypy.log').write_bytes(d.stdout+d.stderr)
print((d.stdout+d.stderr).decode());raise SystemExit(d.returncode)

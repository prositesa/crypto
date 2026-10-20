from pathlib import Path
import json,subprocess,hashlib,ast
from datetime import datetime,timezone
base=Path('.cache/p4-impl/R11/resume-20261019')
files=list(json.loads((base/'market-source-statics-first.json').read_text())['before'])
out=base/'market-source-statics-repaired'
out.mkdir(exist_ok=False)
commands=[('imports',['ruff','check','--fix','--select','I',*files]),('format-write',['ruff','format',*files]),('ruff',['ruff','check',*files]),('format',['ruff','format','--check',*files]),('mypy',['mypy','--strict','--no-incremental',*files])]
results=[]
for name,args in commands:
    command=['.venv/Scripts/python.exe','-I','-m',*args]
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
    (out/(name+'.stdout')).write_bytes(result.stdout);(out/(name+'.stderr')).write_bytes(result.stderr)
    results.append({'tool':name,'command':command,'exit':result.returncode})
    print(name,result.returncode,result.stdout.decode('utf-8',errors='replace')[:2500])
pins={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}
for f in files:ast.parse(Path(f).read_text(encoding='utf-8'))
receipt={'utc':datetime.now(timezone.utc).isoformat(),'results':results,'source_pins':pins,'runtime_tests':False,'history':'market-source-source-history/first-syntax-valid','initial_static_red':'market-source-statics-first.json'}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(pins,indent=2))

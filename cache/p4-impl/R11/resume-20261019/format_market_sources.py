from pathlib import Path
import json, subprocess, hashlib

base = Path('.cache/p4-impl/R11/resume-20261019')
files = list(json.loads((base/'market-source-statics-first.json').read_text())['before'])
out = base/'market-source-format-repair'
out.mkdir(exist_ok=False)
results=[]
for name,args in (
    ('imports',['check','--fix','--select','I,F401,TC001,TC003,UP037']),
    ('format',['format']),
    ('ruff',['check','--output-format','json']),
    ('mypy',['MYPY']),
):
    command = ['.venv/Scripts/python.exe','-I','-m']
    command += ['mypy','--strict','--no-incremental',*files] if args == ['MYPY'] else ['ruff',*args,*files]
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
    (out/(name+'.stdout')).write_bytes(result.stdout)
    (out/(name+'.stderr')).write_bytes(result.stderr)
    results.append({'name':name,'command':command,'exit':result.returncode})
(out/'receipt.json').write_text(json.dumps({'results':results,'pins':{f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files},'runtime':False},indent=2))
print(json.dumps(results))
print((out/'mypy.stdout').read_text())

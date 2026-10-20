from pathlib import Path
import subprocess,json,hashlib,ast
base=Path('.cache/p4-impl/R11/resume-20261019');out=base/'market-source-handover-repair'
files=json.loads((out/'changes.json').read_text())['files']
for f in files:
    target=out/'first-candidate'/f;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(Path(f).read_bytes())
results=[]
for name,args in [('format-write',['ruff','format']),('ruff',['ruff','check','--output-format','json']),('format',['ruff','format','--check']),('mypy',['mypy','--strict','--no-incremental'])]:
    cmd=['.venv/Scripts/python.exe','-I','-m',*args,*files];r=subprocess.run(cmd,capture_output=True,timeout=180)
    (out/(name+'.stdout')).write_bytes(r.stdout);(out/(name+'.stderr')).write_bytes(r.stderr);results.append({'tool':name,'command':cmd,'exit':r.returncode});print(name,r.returncode,r.stdout.decode(errors='replace')[:1400])
report={'checks':results,'source_pins':{f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files},'runtime':False}
(out/'first-statics.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

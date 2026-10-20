from pathlib import Path
import json,hashlib,subprocess,ast
base=Path('.cache/p4-impl/R11/resume-20261019')
prior=json.loads((base/'market-source-doc-encoding-repair/receipt.json').read_text())
out=base/'market-source-callback-repair'
out.mkdir(exist_ok=False)
files=['src/trader/marketdata/state.py','src/trader/marketdata/supervisor.py']
for f in files:
    p=base/'market-source-source-history/final-frozen'/f;data=p.read_bytes()
    assert hashlib.sha256(data).hexdigest()==prior['source_pins'][f]
    target=out/'before'/f;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
results=[]
for name,args in [('format-write',['ruff','format']),('ruff',['ruff','check']),('format',['ruff','format','--check']),('mypy',['mypy','--strict','--no-incremental'])]:
    cmd=['.venv/Scripts/python.exe','-I','-m',*args,*files];r=subprocess.run(cmd,capture_output=True,timeout=180)
    (out/(name+'.stdout')).write_bytes(r.stdout);(out/(name+'.stderr')).write_bytes(r.stderr);results.append({'tool':name,'command':cmd,'exit':r.returncode});print(name,r.returncode,r.stdout.decode(errors='replace')[:1200])
pins={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in prior['source_pins']}
for f in files:ast.parse(Path(f).read_text(encoding='utf-8'))
report={'source_pins':pins,'checks':results,'changes':['CONNECTION invocation now begins before native ingest callback; original ingest/watch/reply order unchanged. Actual child Root writes may conservatively stale the connection candidate.','Store._forget removes its original-source-point metadata alongside existing symbol state.'],'prior_receipt':'market-source-doc-encoding-repair/receipt.json','runtime':False}
(out/'receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print('receiptsha',hashlib.sha256((out/'receipt.json').read_bytes()).hexdigest());print(json.dumps({f:pins[f] for f in files},indent=2))

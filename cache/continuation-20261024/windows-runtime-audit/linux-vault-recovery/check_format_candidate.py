"""Run tools on logical owned paths via stdin, never write tracked files."""
from pathlib import Path
import ast
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).with_name('format-key-candidate')
PYTHON=ROOT/'.venv/Scripts/python.exe'
files=sorted((OUT/'source').rglob('*.py'))
mode=sys.argv[1]
logdir=OUT/'proof/static'
logdir.mkdir(exist_ok=True)
summaries=[]
for path in files:
    rel=path.relative_to(OUT/'source').as_posix()
    if mode=='fix':
        args=['check','--fix','--select','I,F401,F811','--stdin-filename',rel,'-']
    elif mode=='format':
        args=['format','--stdin-filename',rel,'-']
    else:
        args=['check','--output-format','json','--stdin-filename',rel,'-']
    run=subprocess.run([str(PYTHON),'-I','-m','ruff',*args],input=path.read_bytes(),cwd=ROOT,capture_output=True)
    (logdir/(mode+'-'+path.stem+'.stdout')).write_bytes(run.stdout)
    (logdir/(mode+'-'+path.stem+'.stderr')).write_bytes(run.stderr)
    if mode in {'fix','format'}:
        ast.parse(run.stdout)
        path.write_bytes(run.stdout)
        assert run.returncode==0,(rel,run.stderr.decode())
    else:
        diagnostics=json.loads(run.stdout)
        summaries.extend({'path':rel,'code':d['code'],'line':d['location']['row'],'message':d['message']} for d in diagnostics)
    print(rel,run.returncode)
if mode=='check':
    (logdir/'diagnostics.json').write_text(json.dumps(summaries,indent=2)+'\n')
    print(json.dumps(summaries,indent=2))

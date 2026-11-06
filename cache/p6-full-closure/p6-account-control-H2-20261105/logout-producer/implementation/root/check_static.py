from pathlib import Path
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
PYTHON=ROOT/'.venv/Scripts/python.exe'
names=['deploy/router/supervisor_image.py','scripts/deploy/build_image_context.py']
records=[]
for n in names:
    data=(HERE/'files'/n).read_bytes()
    for action in (['check'],['format','--check']):
        result=subprocess.run([str(PYTHON),'-I','-m','ruff',*action,'--stdin-filename',n,'-'],input=data,cwd=ROOT,capture_output=True)
        records.append({'name':n,'action':action,'exit':result.returncode,'output':(result.stdout+result.stderr).decode('utf-8')})
out=HERE/('static-'+(sys.argv[1] if len(sys.argv)>1 else 'first')+'.json');assert not out.exists()
out.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
for row in records:print(row['name'],row['action'],row['exit'],row['output'],flush=True)
raise SystemExit(int(any(r['exit'] for r in records)))

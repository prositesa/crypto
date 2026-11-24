"""Run actual-path static tooling on CACHE candidate bytes only."""
from pathlib import Path
import hashlib,json,subprocess,sys
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61';O=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/v1';tool=C/'.venv/Scripts/ruff.exe'
m=json.loads((O/'MANIFEST.json').read_bytes());reports=[]
for path in m['files']:
    p=O/'source'/path;raw=p.read_bytes()
    proc=subprocess.run([str(tool),'format','--stdin-filename',path,'-'],input=raw,capture_output=True,cwd=R)
    (O/('format-'+Path(path).name+'.stderr')).write_bytes(proc.stderr)
    assert proc.returncode==0
    if proc.stdout!=raw:
        (O/'before-format'/path).parent.mkdir(parents=True,exist_ok=True);(O/'before-format'/path).write_bytes(raw);p.write_bytes(proc.stdout)
    proc=subprocess.run([str(tool),'check','--no-cache','--stdin-filename',path,'-'],input=p.read_bytes(),capture_output=True,cwd=R)
    reports.append({'path':path,'check_exit':proc.returncode,'stdout':proc.stdout.decode(errors='replace'),'stderr':proc.stderr.decode(errors='replace'),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
report=O/'RUFF.json';assert not report.exists();report.write_bytes((json.dumps(reports,indent=2,sort_keys=True)+'\n').encode());print(json.dumps(reports));assert all(row['check_exit']==0 for row in reports)
command=[str(C/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(O/'mypy')]
for path in m['files']:command.extend(['--shadow-file',path,str(O/'source'/path)])
command.extend(m['files'])
proc=subprocess.run(command,cwd=R,capture_output=True);(O/'mypy.stdout').write_bytes(proc.stdout);(O/'mypy.stderr').write_bytes(proc.stderr)
(O/'MYPY.json').write_bytes((json.dumps({'argv':command,'exit':proc.returncode,'stdout':proc.stdout.decode(errors='replace'),'stderr':proc.stderr.decode(errors='replace'),'Windows_product_execution':False},indent=2)+'\n').encode());print(json.dumps({'mypy_exit':proc.returncode,'stdout':proc.stdout.decode(errors='replace'),'stderr':proc.stderr.decode(errors='replace')}));sys.exit(proc.returncode)

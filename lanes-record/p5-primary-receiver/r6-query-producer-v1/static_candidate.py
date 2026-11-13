"""Static text-only checks on cache candidates, never import product/tests."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
ruff = Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe')
label = sys.argv[1]
candidate = E/(sys.argv[2] if len(sys.argv)>2 else 'candidate')
snapshot = E / label
snapshot.mkdir(exist_ok=False)
rows = []
for source in sorted(candidate.rglob('*.py')):
    name = source.relative_to(candidate)
    original = source.read_bytes()
    saved = snapshot / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(original)
    ast.parse(original.decode('utf-8'))
    sorted_imports = subprocess.run([str(ruff),'check','--select','I','--fix','--stdin-filename',str(W/name),'-'],input=original,capture_output=True,check=False,cwd=W)
    if sorted_imports.returncode:
        raise SystemExit(sorted_imports.stderr.decode('utf-8'))
    command = [str(ruff), 'format', '--stdin-filename', str(W/name), '-']
    formatted = subprocess.run(command, input=sorted_imports.stdout, capture_output=True, check=False, cwd=W)
    if formatted.returncode:
        rows.append({'path':str(name),'format_exit':formatted.returncode,'stderr':formatted.stderr.decode('utf-8')})
        continue
    source.write_bytes(formatted.stdout)
    check = subprocess.run([str(ruff),'check','--output-format','json','--stdin-filename',str(W/name),'-'],input=formatted.stdout,capture_output=True,check=False,cwd=W)
    rows.append({'path':name.as_posix(),'format_exit':0,'check_exit':check.returncode,'sha256':hashlib.sha256(formatted.stdout).hexdigest(),'findings':json.loads(check.stdout)})
(E/(label+'.json')).write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps([{k:v for k,v in row.items() if k!='findings'}|{'findings':[(x['code'],x['location']['row'],x['message']) for x in row.get('findings',[])]} for row in rows],indent=2))
raise SystemExit(int(any(row.get('format_exit') or row.get('check_exit') for row in rows)))

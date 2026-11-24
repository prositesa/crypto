from pathlib import Path
import ast,hashlib,json,subprocess
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
paths=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_retire.py')
cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124';ruff='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
rows={}
for name in paths:
 f=p/'candidate'/name;raw=f.read_bytes();ast.parse(raw,filename=name)
 fmt=subprocess.run([ruff,'format','--stdin-filename',name,'-'],input=raw,capture_output=True,cwd=cwd);assert fmt.returncode==0,fmt.stderr;f.write_bytes(fmt.stdout)
 check=subprocess.run([ruff,'check','--stdin-filename',name,'-'],input=f.read_bytes(),capture_output=True,cwd=cwd)
 rows[name]={'ast':'PASS','ruff_exit':check.returncode,'output':check.stdout.decode()+check.stderr.decode()}
 print(name,json.dumps(rows[name]))
(p/'GATE_STATIC_FINAL.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
args=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--no-incremental','--cache-dir',str(p/'mypy-cache')]
for name in paths:args.extend(('--shadow-file',name,str(p/'candidate'/name)))
args.extend(paths)
pins={name:hashlib.sha256((p/'candidate'/name).read_bytes()).hexdigest() for name in paths}
r=subprocess.run(args,cwd=cwd,capture_output=True,text=True,encoding='utf-8')
assert pins=={name:hashlib.sha256((p/'candidate'/name).read_bytes()).hexdigest() for name in paths}
(p/'GATE_MYPY_FINAL.json').write_text(json.dumps({'command':args,'cwd':cwd,'exact_candidate_sha256':pins,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr},indent=2)+'\n',encoding='utf-8')
print(r.stdout+r.stderr)
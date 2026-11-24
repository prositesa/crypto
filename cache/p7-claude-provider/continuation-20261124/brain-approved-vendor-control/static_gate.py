from pathlib import Path
import ast,json,subprocess
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
paths=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_retire.py')
rows={};ruff='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe';cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124'
for name in paths:
 f=p/'candidate'/name;raw=f.read_bytes()
 try:ast.parse(raw,filename=name)
 except SyntaxError as e:rows[name]={'ast':'FAIL','error':str(e)};continue
 fix=subprocess.run([ruff,'check','--fix','--stdin-filename',name,'-'],input=raw,capture_output=True,cwd=cwd)
 f.write_bytes(fix.stdout)
 fmt=subprocess.run([ruff,'format','--stdin-filename',name,'-'],input=f.read_bytes(),capture_output=True,cwd=cwd)
 if fmt.returncode==0:f.write_bytes(fmt.stdout)
 check=subprocess.run([ruff,'check','--stdin-filename',name,'-'],input=f.read_bytes(),capture_output=True,cwd=cwd)
 rows[name]={'ast':'PASS','ruff_exit':check.returncode,'format_exit':fmt.returncode,'output':check.stdout.decode()+check.stderr.decode()}
(p/'GATE_STATIC_FIRST.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
for k,v in rows.items():print(k,json.dumps(v))
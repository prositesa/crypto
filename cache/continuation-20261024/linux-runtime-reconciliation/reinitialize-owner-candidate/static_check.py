from pathlib import Path
import ast, hashlib, json, subprocess
ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate'
ruff=ROOT/'.venv/Scripts/ruff.exe'
rows=[]
for p in ('src/trader/admin/vault/filevault.py','tests/unit/vault/test_file_vault_io.py'):
 path=BASE/'source'/p
 b=path.read_bytes()
 fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=b,capture_output=True,cwd=ROOT)
 (BASE/'proof'/('format-'+path.name+'.stderr')).write_bytes(fmt.stderr)
 assert fmt.returncode==0,fmt.stderr.decode()
 assert ast.dump(ast.parse(b))==ast.dump(ast.parse(fmt.stdout))
 path.write_bytes(fmt.stdout)
 check=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=ROOT)
 (BASE/'proof'/('ruff-'+path.name+'.log')).write_bytes(check.stdout+check.stderr)
 rows.append({'path':p,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'ruff_exit':check.returncode,'output':(check.stdout+check.stderr).decode()})
(BASE/'proof/static-r1.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))

from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');B=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate'
p='tests/architecture/test_tripwires.py';f=B/'source'/p;raw=f.read_bytes();ruff=R/'.venv/Scripts/ruff.exe'
fmt=subprocess.run([str(ruff),'format','--stdin-filename',p,'-'],input=raw,capture_output=True,cwd=R);assert fmt.returncode==0,fmt.stderr
assert ast.dump(ast.parse(raw))==ast.dump(ast.parse(fmt.stdout));f.write_bytes(fmt.stdout)
check=subprocess.run([str(ruff),'check','--stdin-filename',p,'-'],input=fmt.stdout,capture_output=True,cwd=R)
result={'path':p,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'format_exit':fmt.returncode,'ruff_exit':check.returncode,'log':(check.stdout+check.stderr).decode(),'scope_source_unchanged_green_reused':True}
(B/'proof/static-r2.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))

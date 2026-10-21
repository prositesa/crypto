"""Root actual four-path static checks; no product runtime or test execution."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib,json,subprocess

r=Path('C:/Users/NSDAA/CRYPTO'); h=Path(__file__).resolve().parent
adopt=json.loads((h/'actual-adoption-v2.json').read_text())
paths=list(adopt['paths']); py=str(r/'.venv/Scripts/python.exe')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def check():
    for p,item in adopt['paths'].items(): assert sha(r/p)==item['after'],p
check(); out=h/'actual-statics-v2'; out.mkdir(exist_ok=False)
commands=[('ruff',[py,'-I','-m','ruff','check',*paths]),
          ('format',[py,'-I','-m','ruff','format','--check',*paths]),
          ('mypy',[py,'-I','-m','mypy','--strict','--no-incremental','--follow-imports=silent','--cache-dir',str(out/'mypy-cache'),*paths])]
def run(item):
    name,cmd=item; cp=subprocess.run(cmd,cwd=r,capture_output=True,timeout=240)
    (out/(name+'.stdout')).write_bytes(cp.stdout); (out/(name+'.stderr')).write_bytes(cp.stderr)
    return {'name':name,'command':cmd,'exit_code':cp.returncode,'stdout_sha256':sha(out/(name+'.stdout')),'stderr_sha256':sha(out/(name+'.stderr')),'output':cp.stdout.decode()+cp.stderr.decode()}
with ThreadPoolExecutor(max_workers=3) as pool: results=list(pool.map(run,commands))
check(); receipt={'schema':'same-r11-stage-a-configured-risk-actual-statics-v2','checks':results,'all_two_before_after_exact':True,'scope':'strict target mypy; dependencies silent; whole gate remains pending'}
p=out/'receipt.json';p.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'receipt':str(p),'sha256':sha(p),'checks':results},indent=2))
assert all(x['exit_code']==0 for x in results)

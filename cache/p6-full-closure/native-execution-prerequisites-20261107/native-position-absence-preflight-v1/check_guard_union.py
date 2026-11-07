import json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent/'guard-group-current-union'
paths=subprocess.check_output(['git','diff','--cached','--name-only'],cwd=W,text=True).splitlines();python=[p for p in paths if p.endswith('.py')]
assert not subprocess.check_output(['git','diff','--name-only','--diff-filter=U'],cwd=W,text=True).strip()
results=[]
for args in [['ruff','check'],['ruff','format','--check'],['mypy']]:
 p=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-m',*args,*python],cwd=W,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
 results.append({'argv':args,'exit':p.returncode,'output':p.stdout})
 (C/'STATIC_CHECKS.json').write_text(json.dumps({'paths':python,'checks':results},indent=2)+'\n',encoding='utf-8')
 print(p.stdout,flush=True)
 if p.returncode:raise SystemExit(p.returncode)
print(json.dumps({'status':'STATIC_PASS','python_paths':len(python)}))

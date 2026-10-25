import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
b=root/'.cache/continuation-20261024/linux-runtime-reconciliation/l6-ledger-retirement-candidate'
logical='tests/unit/scaffold/test_linux_gate.py'
p=b/'source'/logical
old=p.read_text(encoding='utf-8')
(b/'proof/test-before-style.py').write_bytes(p.read_bytes())
needle='"id": "tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries",'
replacement='"id": ("tests/architecture/test_process_boundaries.py::"\n                       "test_every_import_respects_the_process_boundaries"),'
assert old.count(needle)==1
changed=old.replace(needle,replacement)
assert ast.dump(ast.parse(old),include_attributes=False)==ast.dump(ast.parse(changed),include_attributes=False)
p.write_text(changed,encoding='utf-8')
fmt=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'format','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
assert fmt.returncode==0
assert ast.dump(ast.parse(old),include_attributes=False)==ast.dump(ast.parse(fmt.stdout),include_attributes=False)
p.write_bytes(fmt.stdout)
ck=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'check','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(b/'proof/format-binary-stdin-r2.log').write_bytes(fmt.stderr)
(b/'proof/ruff-binary-stdin-r2.log').write_bytes(ck.stdout+ck.stderr)
assert ck.returncode==0,(ck.stdout+ck.stderr).decode('utf-8')
def sha(q):return hashlib.sha256(q.read_bytes()).hexdigest()
r=json.loads((b/'proof/source-ready-initial.json').read_text(encoding='utf-8'))
r['status']='FROZEN_TWO_PATH_LEDGER_CANDIDATE_STATIC_GREEN_CONDITIONAL_ROOT_FINAL_MYPY'
r['checks']['format']=fmt.returncode
r['checks']['Ruff']=ck.returncode
r['checks']['style_only_r2_AST_exact']=True
r['checks']['initial_single_E501_retained']='source-ready-initial.json and initial Ruff log retained; no functional run or source behavior change.'
patch=[]
for row in r['files']:
    name=row['path']; before=b/'before'/name; after=b/'source'/name
    row['sha256']=sha(after);row['bytes']=after.stat().st_size
    patch.extend(difflib.unified_diff(before.read_text(encoding='utf-8').splitlines(keepends=True),after.read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
(b/'proof/changes.patch').write_text(''.join(patch),encoding='utf-8')
r['patch_sha256']=sha(b/'proof/changes.patch')
r['next']='ROOT independent peer and final actualWT mypy GREEN qualification before apply/checkpoint. Then only11 directly affected scaffold cases; exact L7 rows/baseline/generic compare/resources unchanged. No native or wholephase acceptance claimed here.'
ready=b/'proof/source-ready.json'
ready.write_text(json.dumps(r,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(ready),'sha256':sha(ready),'files':r['files'],'Ruff':ck.returncode,'format':fmt.returncode,'conditional':'ROOT final actualWT mypy GREEN pending qualification'},indent=2))

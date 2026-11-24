from __future__ import annotations
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61')
OUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61/funding-readonly-proposal')
OUT.mkdir(exist_ok=True)
HEAD='4c2399027f0b965601146b8a547e6bbeddbb40fd'
rel='src/trader/sys/service/paper_financial_source.py'
before=subprocess.run(['git','show',f'{HEAD}:{rel}'],cwd=ROOT,check=True,stdout=subprocess.PIPE).stdout
assert before.count(b'_FUNDING = dict(_OWNER_METHODS)')==1
after=before.replace(b'_FUNDING = dict(_OWNER_METHODS)',b'_FUNDING = _OWNER_METHODS')
path=OUT/'paper_financial_source.py';path.write_bytes(after)
oldtree=ast.parse(before);newtree=ast.parse(after)
for tree in (oldtree,newtree):
    assignment=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_FUNDING' for t in n.targets))
    assignment.value=ast.Constant('ONE_READONLY_ALIAS_ONLY')
assert ast.dump(oldtree,include_attributes=False)==ast.dump(newtree,include_attributes=False)
patch=''.join(difflib.unified_diff(before.decode().splitlines(True),after.decode().splitlines(True),fromfile='a/'+rel,tofile='b/'+rel)).encode()
(OUT/'FUNDING_READONLY_ALIAS.patch').write_bytes(patch)
ruff=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check','--stdin-filename',rel,'-'],cwd=ROOT,input=after,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'ruff.txt').write_bytes(ruff.stdout)
mypy=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache'),'--shadow-file',str(ROOT/rel),str(path),str(ROOT/rel)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'mypy.txt').write_bytes(mypy.stdout)
record={'status':'CACHE_ONLY_PROTECTED_P5_OWNER_ADOPTION_REQUIRED_RUNTIME_UNRUN','base_head':HEAD,'path':rel,'production_written':False,'one_assignment_only_inverse_AST':True,'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(after).hexdigest(),'patch_sha256':hashlib.sha256(patch).hexdigest(),'ruff_exit':ruff.returncode,'strict_mypy_exit':mypy.returncode,'source_contract':'paper_funding.py430 existing _OWNER_METHODS is MappingProxyType literal; only observed consumers paper_protection_source655 refresh/769 capture use item access; original table has no mutation alias exposed. Reuse that existing immutable mapping, preserving exact callable values. No new grant, validation, money or lifetime change.'}
(OUT/'MANIFEST.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(record))

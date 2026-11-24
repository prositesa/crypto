from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
PACK=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61/candidate-v1')
OUT=PACK.parent/'tracked-adoption-v1'
OUT.mkdir(exist_ok=True)
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def command(args: list[str], check: bool=True) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=check)
assert command(['git','rev-parse','HEAD']).stdout.decode().strip()=='79083671aa4123ed0bbcc453de28837a9eae7ebd'
assert not command(['git','status','--porcelain=v1']).stdout
assert SHA((PACK/'MANIFEST.json').read_bytes())=='c81ea72e58dcc9d30929d2774e6f3b37e0b831d472d0541a7dc4c1c6e06c714c'
manifest=json.loads((PACK/'MANIFEST.json').read_bytes())
assert SHA((PACK/'CANDIDATE.patch').read_bytes())==manifest['patch_sha256']=='2ca27fea86879c2b46fef818a284c3f5a5beb359f49c5f9dbb230ada28fa42d4'
paths=sorted(manifest['files']);assert len(paths)==9
for rel,row in manifest['files'].items():
    path=ROOT/rel
    assert (SHA(path.read_bytes()) if path.exists() else None)==row['before_sha256'],rel
command(['git','apply','--check',str(PACK/'CANDIDATE.patch')])
command(['git','apply',str(PACK/'CANDIDATE.patch')])
for rel,row in manifest['files'].items():
    assert SHA((ROOT/rel).read_bytes())==row['after_sha256'],rel
    ast.parse((ROOT/rel).read_bytes(),filename=rel)
changed=set(command(['git','diff','--name-only']).stdout.decode().splitlines())
untracked=set(command(['git','ls-files','--others','--exclude-standard']).stdout.decode().splitlines())
assert changed|untracked==set(paths),(changed,untracked)
assert not command(['git','diff','4c2399027f0b965601146b8a547e6bbeddbb40fd','--','src','scripts','tools','pyproject.toml']).stdout
tools=[('ruff-check',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',*paths]),('ruff-format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*paths]),('strict-mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache'),*paths])]
checks={}
for name,args in tools:
    result=command(args,False);(OUT/(name+'.txt')).write_bytes(result.stdout)
    checks[name]={'exit':result.returncode,'sha256':SHA(result.stdout),'command':args}
guard={'base_head':'4c2399027f0b965601146b8a547e6bbeddbb40fd','claim_head':'79083671aa4123ed0bbcc453de28837a9eae7ebd','delegation_head':'a2d05573dac65d7deb73f96a842b45451c16e450','files':{rel:{'sha256':SHA((ROOT/rel).read_bytes()),'exact_candidate':True} for rel in paths},'outside_nine_source_changed':False,'protected_P5_source_changed':False,'Root_frozen_source_edited':False,'product_runtime_tests_native_SSH_executed':False,'static':checks,'status':'ACTUAL_SOURCE_ADOPTED_STATIC_GREEN_RUNTIME_UNRUN' if all(v['exit']==0 for v in checks.values()) else 'ACTUAL_SOURCE_ADOPTED_STATIC_RED_RUNTIME_UNRUN'}
(OUT/'SOURCE-GUARD.json').write_bytes((json.dumps(guard,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':guard['status'],'static':{k:v['exit'] for k,v in checks.items()},'guard_sha256':SHA((OUT/'SOURCE-GUARD.json').read_bytes())}))
assert all(v['exit']==0 for v in checks.values())

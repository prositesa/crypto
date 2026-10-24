from pathlib import Path
import ast
import hashlib
import json
import tomllib
r=Path('C:/Users/NSDAA/CRYPTO');t=r/'.claude/worktrees/codex-phase4-integration';sha=lambda b:hashlib.sha256(b).hexdigest()
name='tests/safebox/test_guard_rules.py';manifest=t/'src/trader_safebox/data/MANIFEST.toml';text=manifest.read_text(encoding='utf-8');d=tomllib.loads(text)
prior=next(x for x in d['file'] if x['path']==name)['sha256'];current=sha((t/name).read_bytes())
needle=f'path = "{name}"\nkind = "FILE"\nsha256 = "{prior}"';assert text.count(needle)==1
manifest.write_text(text.replace(needle,f'path = "{name}"\nkind = "FILE"\nsha256 = "{current}"'),encoding='utf-8',newline='\n')
original=(r/'.cache/si-impl/SI1/candidate/tree'/name).read_bytes()
before={x.name:ast.dump(x,include_attributes=False) for x in ast.parse(original).body if isinstance(x,(ast.FunctionDef,ast.ClassDef))};after={x.name:ast.dump(x,include_attributes=False) for x in ast.parse((t/name).read_bytes()).body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}
assert all(after[k]==v for k,v in before.items())
assert sha((t/'tests/safebox/frozen/test_guard_properties.py').read_bytes())=='75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
print(json.dumps({'original_AST_preserved':len(before),'test_sha256':current,'manifest_sha256':sha(manifest.read_bytes()),'frozen_original_unchanged':True}),flush=True)

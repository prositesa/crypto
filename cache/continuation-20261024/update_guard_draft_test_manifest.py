from pathlib import Path
import ast
import hashlib
import json
import tomllib
root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
authority=root/'.cache/si-impl/SI1/candidate/tree'
name='tests/safebox/test_guard_rules.py'
old=(authority/name).read_bytes();new=(tree/name).read_bytes()
oldnodes={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newnodes={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(new).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert all(newnodes[k]==v for k,v in oldnodes.items())
assert set(newnodes)-set(oldnodes)=={'test_the_shipped_kraken_fee_cap_fits_the_independent_guard_ceiling'}
sha=lambda b:hashlib.sha256(b).hexdigest()
p=tree/'src/trader_safebox/data/MANIFEST.toml';text=p.read_text(encoding='utf-8')
needle=f'path = "{name}"\nkind = "FILE"\nsha256 = "{sha(old)}"'
assert text.count(needle)==1
text=text.replace(needle,f'path = "{name}"\nkind = "FILE"\nsha256 = "{sha(new)}"')
p.write_text(text,encoding='utf-8',newline='\n')
assert sha((tree/'tests/safebox/frozen/test_guard_properties.py').read_bytes())=='75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
out=root/'.cache/continuation-20261024/phase4-guard-dependency/config-integration-pin.json'
assert not out.exists();out.write_text(json.dumps({'status':'ADDITIVE_MEANINGFUL_INTEGRATION_PIN_NOT_EXECUTED','path':name,'original_sha256':sha(old),'current_sha256':sha(new),'all_original_test_ASTs_preserved':True,'new_test':'test_the_shipped_kraken_fee_cap_fits_the_independent_guard_ceiling','purpose':'Current actual shipped KR1 fee cap must fit independent SI2-derived guard ceiling, reading core config as inert TOML without a trader import or copied constant. No frozen test edit or risk limit change.','manifest_sha256':sha(p.read_bytes())},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'original_tests_preserved':len(oldnodes),'new_test_count':1,'manifest_sha256':sha(p.read_bytes())}),flush=True)

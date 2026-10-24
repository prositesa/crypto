from pathlib import Path
import ast
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration'
out=root/'.cache/continuation-20261024/phase4-guard-dependency';proposal=out/'source-review/amend-proposal'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((proposal/'review.json').read_bytes())=='57a4bf9733a454eadc7ee0e0d522bbe05f20e01cc8ee6eecf3c75f810dfa660b'
p=tree/'tests/safebox/test_guard_rules.py';old=p.read_bytes();new=old+(proposal/'tests-additive.py').read_bytes()
before={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
after={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(new).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert all(after[n]==v for n,v in before.items()) and len(after)-len(before)==4
assert sha((tree/'src/trader_safebox/guard/rules.py').read_bytes())=='fb0665fca27ab74d9a9aaa6ac758bb797d8c5cfeed37c30141ea56d5e1445e20'
compile(new,str(p),'exec');p.write_bytes(new)
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';text=manifest.read_text(encoding='utf-8')
needle=f'path = "tests/safebox/test_guard_rules.py"\nkind = "FILE"\nsha256 = "{sha(old)}"';assert text.count(needle)==1
text=text.replace(needle,f'path = "tests/safebox/test_guard_rules.py"\nkind = "FILE"\nsha256 = "{sha(new)}"')
manifest.write_text(text,encoding='utf-8',newline='\n')
receipt={'status':'TESTS_FIRST_ORIGINAL_RULES_UNCHANGED_NATIVE_RED_NOT_YET_OBSERVED','proposal_sha256':sha((proposal/'review.json').read_bytes()),'test_before_sha256':sha(old),'test_after_sha256':sha(new),'original_rules_sha256':sha((tree/'src/trader_safebox/guard/rules.py').read_bytes()),'new_test_functions':sorted(set(after)-set(before)),'parametrized_native_cases_expected':11,'purpose':'All original native test ASTs and frozen75f67054 remain exact; 10 conditional-entry-amend negative/classification cases and1 true reducing takeprofit positive control. Rules patch NOT applied until actual RED is recorded.','phase_acceptance':False}
p=out/'amend-tests-first.json';assert not p.exists();p.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'new_functions':receipt['new_test_functions'],'cases':11,'original_rules_unchanged':True,'receipt_sha256':sha(p.read_bytes())}),flush=True)

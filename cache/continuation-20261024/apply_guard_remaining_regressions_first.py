from pathlib import Path
import ast
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';folder=root/'.cache/continuation-20261024/phase4-guard-dependency'
sha=lambda b:hashlib.sha256(b).hexdigest()
names=['kraken-tier-proposal','precision-proposal','leverage-precision-proposal','pool-pnl-precision-proposal','trim-precision-proposal','protection-price-precision-proposal']
p=tree/'tests/safebox/test_guard_rules.py';old=p.read_bytes();text=old.decode('utf-8')
assert 'from trader_safebox import wire\n' not in text
text=text.replace('from trader_safebox.codes import GuardCode, RefusalKind','from trader_safebox import wire\nfrom trader_safebox.codes import GuardCode, RefusalKind',1)
records=[]
for name in names:
    proposal=folder/'source-review'/name
    review=json.loads((proposal/'review.json').read_bytes())
    tests=(proposal/'tests-additive.py').read_bytes()
    embedded=review.get('files',review.get('artifacts',{})).get('tests-additive.py')
    if embedded is not None:assert sha(tests)==embedded
    text+=tests.decode('utf-8').replace('# Additional import for this fragment: from trader_safebox import wire\n','')
    records.append({'proposal':name,'review_sha256':sha((proposal/'review.json').read_bytes()),'test_fragment_sha256':sha(tests)})
before={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
after={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert all(after[k]==v for k,v in before.items())
assert sha((tree/'src/trader_safebox/guard/rules.py').read_bytes())=='fb0665fca27ab74d9a9aaa6ac758bb797d8c5cfeed37c30141ea56d5e1445e20'
assert sha((tree/'src/trader_safebox/guard/accounting.py').read_bytes())=='3ce86b6a80650607328d35aeced1e8c798f67a3a063d1981eb349ec1e2a081a5'
p.write_text(text,encoding='utf-8',newline='\n');new=p.read_bytes()
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';data=manifest.read_text(encoding='utf-8')
needle=f'path = "tests/safebox/test_guard_rules.py"\nkind = "FILE"\nsha256 = "{sha(old)}"';assert data.count(needle)==1
manifest.write_text(data.replace(needle,f'path = "tests/safebox/test_guard_rules.py"\nkind = "FILE"\nsha256 = "{sha(new)}"'),encoding='utf-8',newline='\n')
receipt={'status':'ALL32_REGRESSION_CASES_TESTS_FIRST_ORIGINAL_KERNEL_UNCHANGED_NATIVE_UNOBSERVED','proposals':records,'test_before_sha256':sha(old),'test_after_sha256':sha(new),'all_prior_original_function_ASTs_preserved':True,'new_function_names':sorted(set(after)-set(before)),'regression_case_count_including_prior_amend':32,'producer_fixes_applied':False,'frozen_sha256':sha((tree/'tests/safebox/frozen/test_guard_properties.py').read_bytes()),'phase_acceptance':False}
out=folder/'all-regressions-tests-first.json';assert not out.exists();out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'added_function_names':receipt['new_function_names'],'regression_cases_total':32,'original_kernel_unchanged':True,'receipt_sha256':sha(out.read_bytes())}),flush=True)

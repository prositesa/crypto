"""Two new controls only, final module otherwise AST-identical to tested53 epoch."""
import ast
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
test='tests/safebox/mail/test_core_budget.py'
before=here/'runs/run0003/source'/test
after=here/'source'/test
old=ast.parse(before.read_text())
new=ast.parse(after.read_text())
names=['test_expired_metadata_is_checked_before_window_filtering','test_repeated_normal_pair_is_not_suppressed_for_six_hours']
added=[n for n in new.body if isinstance(n,ast.FunctionDef) and n.name in names]
assert len(added)==2
new.body=[n for n in new.body if n not in added]
assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source='src/trader_safebox/mail/core_budget.py'
assert sha(here/'source'/source)==sha(here/'runs/run0003/source'/source)==sha(here/'runs/run0004/source'/source)
inner=(here/'run_inner.py').read_text()
needle="'tests/safebox/mail/test_core_budget.py']"
assert inner.count(needle)==1
selection=','.join(repr(test+'::'+name) for name in names)
inner=inner.replace(needle,selection+']')
ast.parse(inner)
(here/'run_inner_new_controls.py').write_text(inner,newline='\n')
runner=(here/'run_linux.py').read_text()
assert runner.count("here/'run_inner.py'")==1
runner=runner.replace("here/'run_inner.py'","here/'run_inner_new_controls.py'")
ast.parse(runner)
(here/'run_new_controls.py').write_text(runner,newline='\n')
out=here/'new2-old53-entire-module-AST-proof.json'
assert not out.exists()
out.write_text(json.dumps({'source_unchanged':sha(here/'source'/source),'old_test_sha256':sha(before),'new_test_sha256':sha(after),'only_added_functions':names,'all_other_module_AST_exact':True,'old53_evidence':'run0003x64/run0004ARM A/B; no rerun','next':'fresh statics finalmodule +new2eachA/Bx64ARM; unique55 disjoint union only'},indent=2)+'\n')
print(json.dumps({'proof_sha256':sha(out),'source_sha256':sha(here/'source'/source),'new_test_sha256':sha(after)}))

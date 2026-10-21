"""Root-reviewed exact three-file adoption; verify all preimages before writes."""
from pathlib import Path
import ast
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
items = [
    ('src/trader/risk/paper_config.py', 'retained-model-binding-v4/candidate-paper_config.py',
     'cd5df47482da22f09f555a77e3c3574cefeb44e29bef68e2f12eb1629f5e5639',
     'fae25a644cef441c57561c1aecdace00f945b90941eba3c54b9936edf2525f95'),
    ('src/trader/admin/ctl/virtual_account.py', 'retained-model-binding-v4/candidate-virtual_account.py',
     'df25a0d0d6625d0fd29a98534a75c37242e52adb1571ca11c8a4c7742111bd35',
     '0a62fb9016956d16fd309556ff5e905ee95d546d6c43936a4261e3cb57e55b8c'),
    ('tests/unit/ctl/test_paper_fee_wiring.py', 'test-candidates-v2/tests/unit/ctl/test_paper_fee_wiring.py',
     '294ccc2292d763a60d2dc0da53c6267ff8814ae6c1cee0f1731a0c5c121642ca',
     '533face95a5c037b28d7e352fe655b7df9afc1f46675af506832d6c0333afdc7'),
]
freeze = json.loads((here/'focused-repair-before.json').read_text())
assert len(freeze['pins']) == 965
assert all(sha(root/p) == h for p,h in freeze['pins'].items())
for actual,candidate,before,after in items:
    assert sha(root/actual) == before, actual
    assert sha(here/candidate) == after, candidate
tree = ast.parse((here/items[1][1]).read_text())
inventory = next(n.value for n in tree.body if isinstance(n,ast.Assign)
                 and any(isinstance(t,ast.Name) and t.id=='_NATIVE_GLOBAL_NAMES' for t in n.targets))
helper_modules = []
for row in inventory.elts:
    if isinstance(row,ast.Tuple) and len(row.elts)==2:
        storage,names = row.elts
        if isinstance(names,ast.Tuple) and any(isinstance(n,ast.Constant) and n.value=='_retained_model_links_current' for n in names.elts):
            helper_modules.append(ast.unparse(storage))
assert helper_modules == ['_paper_config_module.__dict__'], helper_modules
out = here/'actual-retained-repair-v4-adoption.json'
assert not out.exists()
preimages = here/'actual-retained-repair-v4-preimages'
preimages.mkdir(exist_ok=False)
for actual,candidate,before,after in items:
    saved=preimages/actual
    saved.parent.mkdir(parents=True,exist_ok=True)
    saved.write_bytes((root/actual).read_bytes())
    assert sha(saved)==before
for actual,candidate,before,after in items:
    (root/actual).write_bytes((here/candidate).read_bytes())
    assert sha(root/actual)==after, actual
changed = {p:sha(root/p) for p,h in freeze['pins'].items() if sha(root/p)!=h}
assert set(changed)=={item[0] for item in items}
out.write_text(json.dumps({'schema':'same-r11-root-exact-retained-repair-v4-adoption',
    'all965_preimages_exact':True,'exactly_three_paths_changed':changed,
    'native_helper_module':helper_modules,'actual_bytes_equal_reviewed_candidates':True,
    'prior_red_runs_preserved':True},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'changed':changed}))

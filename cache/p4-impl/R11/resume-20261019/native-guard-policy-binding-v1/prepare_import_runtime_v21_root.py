"""Preserve v20 RED and repair only two isolated-child fixture import paths."""
import ast
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
prior, target = here/'import-runtime-v20', here/'import-runtime-v21'
assert not target.exists()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(prior/'candidate.json') == 'e8ab981479cc744225e8eafdda09fbee41b47ece603ccc1f9b501f1c3bff2b22'
p = json.loads((prior/'candidate.json').read_bytes())
affected = {'test_early_metadata_preseed_stops_real_owner_before_donor_call',
            'test_first_concurrent_paper_and_simulation_owners_share_original_metadata'}
for name, row in p['paths'].items():
    data = (prior/'source'/name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row['candidate_sha256']
    if name.endswith('test_native_guard_policy_binding.py'):
        text = data.decode('utf-8')
        original = ast.parse(text)
        text = text.replace('from decimal import Decimal\n', 'from decimal import Decimal\nfrom pathlib import Path\n', 1)
        for function in reversed(original.body):
            if isinstance(function, ast.FunctionDef) and function.name in affected:
                start = text.index('def '+function.name+'(')
                stop = text.find('\n\ndef ', start+1)
                if stop == -1:
                    stop = len(text)
                block = text[start:stop]
                needle = '    result = subprocess.run(\n'
                assert block.count(needle) == 1
                prefix = '    code = (\n        "import sys\\nsys.path.insert(0, "\n        + repr(str(Path(__file__).resolve().parents[3]))\n        + ")\\n"\n        + code\n    )\n'
                block = block.replace(needle, prefix+needle)
                text = text[:start]+block+text[stop:]
        after = ast.parse(text)
        # Restore only the2 inserted prefix assignments and the1 added import.
        after.body = [n for n in after.body if not (isinstance(n, ast.ImportFrom) and n.module == 'pathlib')]
        for function in after.body:
            if isinstance(function, ast.FunctionDef) and function.name in affected:
                assert isinstance(function.body[1], ast.Assign)
                del function.body[1]
        assert ast.dump(after, include_attributes=False) == ast.dump(original, include_attributes=False)
        data = text.encode('utf-8')
    path = target/'source'/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    row['candidate_sha256'] = sha(path)
p['prior_candidate_sha256'] = sha(prior/'candidate.json')
p['status'] = 'CACHE_ONLY_TEST_CHILD_IMPORT_REPAIR_PRODUCTION2_BYTE_EXACT_V20'
p['test_repair'] = 'v20 CACHE9 RED7PASS/2FAIL: Python-I child did not include same repository test fixture root. Add pathlib import and explicit current testfile.parents3 root to only2child programs; all previous assertions/statements retained exactly by whole-module AST after removing these3 additions. No source/policy/guard or assertion relaxation.'
out=target/'candidate.json'
out.write_text(json.dumps(p,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'candidate':str(out),'sha256':sha(out),'actual_source_changed':False}))

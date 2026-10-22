"""Link the source-exact v20 review to the stronger two-method test delta."""
from pathlib import Path
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
original = HERE/'candidate-bundle-v20-pinned.json'
assert sha(original) == 'd607709df712ddc9b7451b0bfc21d51050975b13d674bdaf1800d43905ae60fc'
bundle = json.loads(original.read_bytes())
changed = 'tests/unit/ctl/test_native_quality_producer.py'
for name,row in bundle['paths'].items():
    path = HERE/'candidates-v21'/name
    if name != changed:
        assert sha(path) == row['candidate_sha256']
    row['candidate'] = str(path)
    row['candidate_sha256'] = sha(path)
test = ast.parse((HERE/'candidates-v21'/changed).read_bytes())
cases = 0
for fn in test.body:
    if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith('test_'):
        continue
    count = 1
    for decorator in fn.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr=='parametrize':
            count *= len(decorator.args[1].elts)
    cases += count
other = json.loads((HERE/'candidate-v20-original-AST-and-oldtests-proof.json').read_bytes())['new_static_case_counts']
assert cases + sum(other['tests/unit/marketdata/test_native_quality_inputs.py'].values()) == 76
bundle.update({
    'status':'FROZEN_CACHE_SOURCE20_TEST21_STATIC_CLEAR_RUNTIME_HOLD',
    'source20_bundle_sha256':sha(original),
    'test_only_delta_proof_sha256':sha(HERE/'candidate-v21-test-only-data-descriptor-proof.json'),
    'changed_test_ruff_check_format_receipt_sha256':sha(HERE/'static-v21-changed-test/receipt.json'),
    'changed_test_strict_mypy_receipt_sha256':sha(HERE/'mypy-v21-changed-test/receipt.json'),
    'full_source_mypy_and_ruff_receipts_belong_to_exact_source20_plus_old_test20':True,
    'unchanged6_reuse_is_byte_exact_and_changed1_has_fresh_statics':True,
    'root_freeze_metadata_is_historical_only_runtime_must_bind_new_root_release':True,
})
out = HERE/'candidate-bundle-source20-test21-pinned.json'
assert not out.exists()
out.write_bytes((json.dumps(bundle,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out),'cases':76,'source_unchanged5':True},indent=2))

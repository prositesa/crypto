"""Review explicit one-file digest import policy; parse only, never import product."""
import ast
import copy
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[5]
assert ROOT.name == 'CRYPTO'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
pp = H / 'source-static-packet-linux-01a16039-v1.json'
assert sha(pp) == 'ba0272ba8cf6c44947378aa31a8fcf9deef230cc3ca8d156875a18c5e2bf8176'
p = read(pp); rel = p['exact_one_actual_candidate_path']
ep = H / p['evidence']['path']; assert sha(ep) == p['evidence']['sha256'] and len(read(ep)) == 157
for name, digest in read(ep).items(): assert sha(H / name) == digest, name
for item in p['external_basis'].values(): assert sha(H.parent / item['path']) == item['sha256']
assert sha(ROOT / rel) == p['original_sha256']
assert sha(H / 'candidate' / rel) == sha(H / 'frozen-candidate' / rel) == p['candidate_sha256']
old = ast.parse((ROOT / rel).read_bytes()); new = ast.parse((H / 'candidate' / rel).read_bytes())
of = {n.name: n for n in old.body if isinstance(n, ast.FunctionDef)}
nf = {n.name: n for n in new.body if isinstance(n, ast.FunctionDef)}
assert len(of) == 35 and set(of) <= set(nf)
newnames = set(nf) - set(of)
assert len(newnames) == 6 and 'allowed_import_roots_for_source' in newnames
inverse = copy.deepcopy(new)
inverse.body = [n for n in inverse.body if not isinstance(n, ast.FunctionDef) or n.name not in newnames]
changed = next(n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == 'test_the_package_imports_nothing_outside_its_allow_list')
assert len(changed.body) == 2 and isinstance(changed.body[-1], ast.Assert)
rhs = changed.body[-1].test.comparators
assert len(rhs) == 1 and isinstance(rhs[0], ast.Call) and rhs[0].func.id == 'allowed_import_roots_for_source'
assert [n.id for n in rhs[0].args] == ['path', 'source']
rhs[0] = ast.Name(id='ALLOWED_IMPORT_ROOTS', ctx=ast.Load())
assert ast.dump(inverse, include_attributes=False) == ast.dump(old, include_attributes=False)
assert sum(isinstance(n, ast.Assert) for n in ast.walk(old)) == 44
static = read(H / p['static_receipt']['path'])
assert sha(H / p['static_receipt']['path']) == p['static_receipt']['sha256']
assert len(static['tools']) == 3 and all(n['exit'] == 0 for n in static['tools']) and static['closure_files'] == 119
assert static['product_imports_pytest_collection_functional_runs'] == 0
assert sum(p['new_test_families_forecast_not_executed'].values()) == 18
out = H / 'source-static-completed-root-review-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_EXPLICIT_HASH_IMPORT_POLICY_SOURCE_STATIC_CLOSED', 'packet_sha256': sha(pp), 'evidence157_external3_raw_exact': True, 'candidate_sha256': p['candidate_sha256'], 'original_sha256': p['original_sha256'], 'whole_module_inverse_AST_exact': True, 'original_functions': 35, 'original_assertions': 44, 'sole_old_assertion_RHS_policy_addition_explicit': True, 'global_allowed_roots_scanner_and_all_other_original_AST_exact': True, 'review': 'Exact client lexical path plus only one unaliased ImportFrom hashlib.sha256; alias/direct/star/submodule/extra/duplicate imports get no grant. Original root set still rejects unrelated os, network and credential modules. Full actual-source nonvacuity and18newcontrols inspected.', 'new18_static_forecast_only': True, 'Ruff_format_strict1_private119_clear_not_Linux_functional_acceptance': True, 'product_import_collection_runtime_by_reviewer': 0, 'next': 'Different peer source/static review; apply only this claimed test file after published64af checkpoint9115+SYNC, normal full149old+18new scope module then dual audit and whole.'}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(out), 'candidate_sha256': p['candidate_sha256']}))

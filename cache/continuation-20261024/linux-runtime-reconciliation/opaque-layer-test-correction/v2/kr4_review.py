import ast, hashlib, json
from pathlib import Path
b = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/opaque-layer-test-correction')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
v = b / 'v2'
r = json.loads((v / 'source-ready.json').read_text(encoding='utf-8-sig'))
assert sha(v / 'source-ready.json') == 'ea7aa02557753a0aff113b43e3919d342827e98460b36763b8c3ce32a60e8d68'
p = v / 'source/tests/unit/vault/test_authenticated_payload.py'
assert sha(p) == '70950589927999fcc1725db55b2890fa5d4a43272999a6149956ab8e99993925'
a = ast.parse((b / 'source/tests/unit/vault/test_authenticated_payload.py').read_text(encoding='utf-8'))
z = ast.parse(p.read_text(encoding='utf-8'))
changes = 0
for n in ast.walk(a):
    if isinstance(n, ast.FunctionDef) and n.name == 'test_opaque_payload_roundtrips_without_json_or_entry_claim':
        loop = next(s for s in n.body if isinstance(s, ast.For))
        assert ast.literal_eval(loop.iter) == ('make_index', 'decode_index', 'open_entry')
        loop.iter.elts[-1].value = 'open_entry_record'
        changes += 1
assert changes == 1 and ast.dump(a, include_attributes=False) == ast.dump(z, include_attributes=False)
receipt = {'status': 'INDEPENDENT_OPAQUE_LAYER_V2_REVIEW_CLOSED', 'issues': [], 'closed_finding': 'OPAQUE-01', 'source_ready_sha256': sha(v / 'source-ready.json'), 'source_sha256': sha(p), 'delta': 'Only poison-target literal open_entry -> actual consolidated open_entry_record. Entire AST otherwise exact. Prior four-case/retained assertions/other-function proof reused from immutable v1 review; no recheck or producer edit.', 'prior_review_sha256': sha(b / 'kr4-independent-review.json'), 'actions': {'imports_tests_native_mypy': 0, 'tracked_edits_Git_docs': 0}}
out = v / 'kr4-independent-review.json'
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'status': receipt['status']}, indent=2))

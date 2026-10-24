from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
bundle = root / 'h4-execution/bundles/VALIDATION-0431127'
raw = (bundle / 'bundle.json').read_bytes()
pin = hashlib.sha256(raw).hexdigest()
assert pin == '9a83048e9cd0ce1968a22bc79a87897df2d882ed60320accf58d1cbe5971a0ae'
data = json.loads(raw)
assert data['purpose'] == 'harness-validation' and data['source_head'] == '0431127aa1b6b7889d03898bb63f9b39ac77c50a'
assert data['image_id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert data['source_manifest_sha256'] == 'efd6797be804bd34b48c1dc3e067d61d723ac0d56acfd7f2e7fcdff0d914ac12'
static = json.loads((root / 'h4-execution/harness/static-verification.json').read_bytes())
for name in ['common.py', 'host.py', 'inner.py', 'fresh_pytest.py']:
    assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == static['pins'][name]['sha256'] == data['harness_sha256'][name]
for name, expected in data['harness_sha256'].items():
    assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == expected
assert data['catalogue_sha256'] == 'ebcc5a85d7eb508b1b076cc4651d45bbb1ab50d8605f3176b3cff483df9034a0'
catalogue = json.loads((bundle / 'catalogue.json').read_bytes())
assert len(catalogue['mutations']) == 3
for row, check in zip(catalogue['mutations'], static['proposed_smoke_static_checks'], strict=True):
    assert row['id'] == check['id']
    assert data['prepared_ready_rows'][row['id']]['mutant_sha256'] == check['mutant_sha256_static_only']
    assert row['validation_expected_status'] == check['expected_runtime_disposition_unverified']
    assert row['primary_nodes'] == ['tests/unit/risk/test_settlement.py::test_quote_age_boundaries_and_worse_last_price']
receipt = {'status': 'REVIEWED_FOR_ONE_BOUNDED_VALIDATION_RUN', 'bundle_sha256': pin,
           'harness_script_pins_match_reviewed_static_source': True,
           'three_exact_mutant_pins_match_static_review': True,
           'expected': ['KILLED_CANDIDATE', 'SURVIVED', 'INFRA'],
           'H4_credit': 0, 'phase_acceptance': False, 'native_execution_not_yet_started': True}
out = root / 'h4-execution/validation/frozen-bundle-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt), flush=True)

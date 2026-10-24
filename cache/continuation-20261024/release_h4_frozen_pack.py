from pathlib import Path
import hashlib
import json
import sys

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
label = sys.argv[1]
assert label in {'OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127'}
runtime_path = cache / 'h4-execution/validation/handoff-runtime-review.json'
runtime_raw = runtime_path.read_bytes()
runtime = json.loads(runtime_raw)
assert str(runtime['status']).startswith('CLOSED') and runtime.get('issues', []) == []
root_runtime = json.loads((cache / 'h4-execution/validation/root-runtime-review.json').read_bytes())
assert root_runtime['status'] == 'CLOSED_ROOT_BOUNDED_RUNTIME_VALIDATION'
bundle = cache / 'h4-execution/bundles' / label
raw = (bundle / 'bundle.json').read_bytes()
pin = hashlib.sha256(raw).hexdigest()
expected = {'OWN20-0431127': 'd78496fecab2420bc5ea8797eb6ecdfaddf53233b8bb00248bc6daa89963a755',
            'R10-0431127': '4a9eafa3f19f4b5655f91cd59525048407b2e2957b67166ac602c09bea641ba1',
            'R9-0431127': '5b9ede4fea0b4c2836cb72a7d36c64a53cabfcf995f22854bbce75d77d934d7a',
            'REMAINING-0431127': '1640eb0122b8c22f66c30119934da260ba77c8e0e20cfa13e6d4d74c4779a618'}
assert pin == expected[label]
data = json.loads(raw)
assert data['purpose'] == 'h4' and data['source_head'] == '0431127aa1b6b7889d03898bb63f9b39ac77c50a'
assert data['source_manifest_sha256'] == 'efd6797be804bd34b48c1dc3e067d61d723ac0d56acfd7f2e7fcdff0d914ac12'
static = json.loads((cache / 'h4-execution/harness/static-verification.json').read_bytes())
for name in ['common.py', 'host.py', 'inner.py', 'fresh_pytest.py']:
    assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == static['pins'][name]['sha256'] == data['harness_sha256'][name]
for name, expected_pin in data['harness_sha256'].items():
    assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == expected_pin
pack = json.loads((bundle / 'catalogue.json').read_bytes())
if label.startswith('OWN20'):
    review_path = cache / 'h4-execution/packs/own20/handoff-independent-review.json'
    assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'c1dbf507bc3d9656c3d9f8a0d6258085321315581630274bf971f02d3b42d34d'
    review = json.loads(review_path.read_bytes())
    assert str(review['status']).startswith('CLOSED') and review.get('issues', []) == []
    assert len(data['prepared_ready_rows']) == 20
    assert sum(row['status'] == 'BLOCKED' for row in pack['mutations']) == 4
    source_review = 'Root read all20 exact payloads, direct witnesses and numeric/admission/validation oracles; independent source/novelty review c1dbf507 CLOSED. No original catalogue edits.'
elif label.startswith('R10'):
    review_path = cache / 'h4-execution/packs/r10-reviewed/review.json'
    assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'cf7bbc832c961545f5915259e04cff43de864bb3967bd779162ab0220e20be1b'
    assert len(data['prepared_ready_rows']) == 56
    assert sum(row['status'] == 'EQUIVALENT' for row in pack['mutations']) == 2
    source_review = 'Root reviewed typed/raw gate, record/replay/canonical/numeric payloads, preserved SESSION-NS zero-credit equivalences and exact P5 traversal reanchors. Author reviewed52 actual primary functions; all native candidates still require independent raw causal audit.'
elif label.startswith('R9'):
    review_path = cache / 'h4-execution/packs/r9-reviewed/receipt.json'
    assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'e917f659e55f3e39505e3bfa6fdea6347fbc43f81b782f7dbd4501e0f525c978'
    assert len(data['prepared_ready_rows']) == 130
    assert sum(row['status'] == 'EQUIVALENT' for row in pack['mutations']) == 10
    assert sum(row['status'] == 'BLOCKED' for row in pack['mutations']) == 2
    source_review = 'Root reviewed all15 explicit lineage/context remaps and two per_unit equivalence-domain debts, old assertion-node provenance, current named witness protocol and exact scoped static pins. Venue CVaR stays in original _caps; extracted search/final-verifier/fence/current management body semantics retained without old producer transplant.130 native candidates need independent actual primary-cause audit;10 equivalences0credit,071/076BLOCKED.'
else:
    review_path = cache / 'h4-execution/packs/remaining-reviewed/kr4-static-review.json'
    assert hashlib.sha256(review_path.read_bytes()).hexdigest() == '0f2db4b6dee1de95b742277514fe0377f2b5449d669182f6449f47ddd96d22b2'
    assert len(data['prepared_ready_rows']) == 94
    assert sum(row['status'] == 'EQUIVALENT' for row in pack['mutations']) == 12
    assert sum(row['status'] == 'BLOCKED' for row in pack['mutations']) == 4
    source_review = 'Root original mapping/authority review and independent dedup/union/pin review0f2db4b6 closed. All110 original rows remain;94 unique full-byte edits,4 payload aliases share exact union oracle selection,8 duplicate reports0credit,4CTX semantic-exception-policy rowsBLOCKED. Every union primary must collect; any actual alias failure/unchanged oracle remains explicitly reviewable, never duplicated kill credit.'
receipt = {'release': 'BOUNDED_H4_PACK', 'bundle_sha256': pin, 'source_head': data['source_head'],
           'runtime_peer_sha256': hashlib.sha256(runtime_raw).hexdigest(),
           'pack_review_sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(),
           'root_source_review': source_review, 'ready_rows': len(data['prepared_ready_rows']),
           'kill_acceptance': False, 'policy': 'Fresh named green baseline, intended call assertions only, zero errors/skips, exact origins/profile/source restore; independent actual causal review before H4 credit.'}
out = bundle / 'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt), flush=True)

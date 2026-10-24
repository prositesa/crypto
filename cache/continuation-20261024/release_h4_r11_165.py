from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
bundle = root / 'bundles/R11-165-CEF'
raw = (bundle / 'bundle.json').read_bytes()
assert sha(raw) == 'b4cad915343f595a0582b89aabef41f2de24c18f753d2f500b3dfaa745575e56'
data = json.loads(raw)
pack = json.loads((bundle / 'catalogue.json').read_bytes())
assert len(data['prepared_ready_rows']) == len(pack['mutations']) == 165
assert data['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
prior = []
for label in ['OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127', 'R9-041-BOUNDARY', 'SMALL-CONTRACTS-CEF', 'R11-57-CEF']:
    prior.extend((label, row) for row in json.loads((root / 'runs' / label / 'results.json').read_bytes())['results'])
overlaps = []
keys = set()
for row in pack['mutations']:
    key = row['path'], data['prepared_ready_rows'][row['id']]['mutant_sha256']
    assert key not in keys
    keys.add(key)
    for label, old in prior:
        if key == (old['path'], old['mutant_sha256']):
            assert label == 'R9-0431127' and old['status'] == 'KILLED_CANDIDATE'
            assert not set(row['primary_nodes']) <= set(old['primary_nodes'])
            assert all('::test_p9_' in node for node in row['primary_nodes'])
            overlaps.append({'new_original_id': row['id'], 'accepted_payload_id': old['id'],
                'new_primary_witnesses': row['primary_nodes'], 'extra_unique_kill_credit': 0,
                'reason': 'Same fault already killed by original R9 goldens; the original R11 table specifically names two P9 property witnesses not previously executed under this fault. Run these new witnesses only to close that concrete original-task coverage debt; never rerun old R9 golden witnesses or count an extra distinct payload.'})
assert {row['new_original_id'] for row in overlaps} == {'H4-R11-M99', 'H4-R11-M100-risk', 'H4-R11-M100-headroom', 'H4-R11-M100-gap', 'H4-R11-M103', 'H4-R11-M104'}
other_data = json.loads((root / 'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
other_pack = json.loads((root / 'bundles/R0-R8-169-CEF/catalogue.json').read_bytes())
other_keys = {(row['path'], other_data['prepared_ready_rows'][row['id']]['mutant_sha256']) for row in other_pack['mutations']}
assert not keys.intersection(other_keys)
for name, pin in data['harness_sha256'].items():
    assert sha((bundle / name).read_bytes()) == pin
receipt = {'release': 'BOUNDED_H4_PACK', 'bundle_sha256': sha(raw), 'source_head': data['source_head'],
    'ready_rows': 165, 'new_unique_full_payloads': 159, 'original_named_witness_extension_only': overlaps,
    'root_source_review': 'Two disjoint current-source100-row source/oracle reviews selected76+89 strict eligible originals; raw semantic, composite double-site provenance, missing selector/anchor and empty-primary holds excluded. Root verified full payload pins, scoped anchors and original named current witnesses. Six duplicate full edits from already accepted R9 use different original R11 P9 property witnesses; this is explicit zero-extra-credit witness coverage, no old golden replay. Initial generic overlap refusal was correct and is preserved; this specific receipt resolves those six overlaps before any execution.',
    'kill_acceptance': False, 'H4_full_acceptance': False, 'phase_acceptance': False}
out = bundle / 'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'bundle_sha256': sha(raw), 'release_sha256': sha(out.read_bytes()), 'selected': 165, 'new_unique_payloads': 159, 'witness_extensions_zero_extra_credit': 6}))

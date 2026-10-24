from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
bundle = root / 'bundles/R11-57-CEF'
raw = (bundle / 'bundle.json').read_bytes()
assert sha(raw) == 'e71de3a37bb89a16eec28e5c53afff682c1b05f7e787cf02c832282ff33a1b78'
data = json.loads(raw)
assert data['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert len(data['prepared_ready_rows']) == 57 and data['purpose'] == 'h4'
for name, pin in data['harness_sha256'].items():
    assert sha((bundle / name).read_bytes()) == pin
    if name.endswith('.py'):
        assert (bundle / name).read_bytes() == (root / 'harness-v2' / name).read_bytes()
peer = root / 'packs/small-contracts-cef/handoff-runtime-review.json'
assert sha(peer.read_bytes()) == '1b48e391438b3e7545ba6e0078bb2c165305f36f38c4ee442b25deb785a479e7'
assert json.loads(peer.read_bytes())['independent_primary_review_complete']
accepted = json.loads((root / 'acceptance/first302.json').read_bytes())
assert not {row['id'] for row in accepted['kill_table']}.intersection(data['prepared_ready_rows'])
receipt = {'release': 'BOUNDED_H4_PACK', 'bundle_sha256': sha(raw), 'source_head': data['source_head'],
    'ready_rows': 57, 'kill_acceptance': False,
    'root_source_review': 'Read all57 exact scoped deltas and original named primary selectors:11C2 detach/CAS/tombstone/time controls,26C3 clock/static book/pool/canary/source projections,20C4 freshness/ceilings/leverage/canary selection. Frozen author current-source oracle reviews ce91ebd4 and07e42c98. Current full-target pins match CEF; host verifies anchors/compilation. All previously accepted302 excluded; no stale selector remap, source transplant, semantic-error hold or original metadata exclusion is executed. Native source/import/profile/collection/byte-restore plus independent actual contract failure review required. Default strict assertion policy unchanged; raw semantic holds remain separate, not permanent product constraints.',
    'native_driver_review_sha256': sha(peer.read_bytes()), 'H4_full_acceptance': False}
out = bundle / 'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'release_sha256': sha(out.read_bytes()), 'bundle_sha256': sha(raw), 'ready_rows': 57}))

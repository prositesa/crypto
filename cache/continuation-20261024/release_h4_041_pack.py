from pathlib import Path
import hashlib
import json

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
root = cache / 'h4-execution'
bundle = root / 'bundles/R9-041-BOUNDARY'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = (bundle / 'bundle.json').read_bytes()
assert sha(raw) == '937b07a991e6c57d42ccee8bf6ea3ea3d399f3ad452b64f124d1f2afec7b6385'
data = json.loads(raw)
assert data['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert data['source_archive_sha256'] == '95a2647d0551cd2a45243942f40bc9ba03394bd4591dac6a2762fc59a17e951b'
assert data['source_manifest_sha256'] == '8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630'
assert data['purpose'] == 'h4' and len(data['source_files']) == 1257
reviews = {
    'harness-v2/handoff-source-review.json': 'ef14190bf0c8085f8ef528340f0d326723ad11124954f1b5bcef3333ee8e5357',
    'packs/r9-reviewed/041-test-source-review.json': 'd7d6f6ceddc87b18b9c6606f3a62bbf23a7b0d7d08d74012dc7da3895cbb2a05',
    'validation/handoff-runtime-review.json': 'fe863ed9cea48b7978a0d02c99b9664797ea780d3d5f8e71d9f4b3ddef928849',
}
for name, pin in reviews.items():
    review_raw = (root / name).read_bytes()
    assert sha(review_raw) == pin
    review = json.loads(review_raw)
    assert review['status'].startswith('CLOSED') and review.get('issues', []) == []
for name, pin in data['harness_sha256'].items():
    assert sha((bundle / name).read_bytes()) == pin
    if name.endswith('.py'):
        assert (bundle / name).read_bytes() == (root / 'harness-v2' / name).read_bytes()
pack = json.loads((bundle / 'catalogue.json').read_bytes())
assert sha((bundle / 'catalogue.json').read_bytes()) == 'c4e0cecfbfb2c3383b97e2f114881f94e18f8b49a93e3f0d9d0d9186cfc9161b'
assert len(pack['mutations']) == 1
row = pack['mutations'][0]
assert row['id'] == 'H4-R9-R9-M02-041' and row['status'] == 'READY' and row['recheck_restored'] is True
assert len(row['tests']) == 1 and row['primary_nodes'] == row['tests']
assert pack['expected']['baseline'] == {'passed': 3}
assert pack['expected']['mutant'] == {'passed': 2, 'failed': 1}
assert pack['expected']['restored_recheck'] == {'passed': 3}
assert len(data['prepared_ready_rows']) == 1
old = json.loads((root / 'bundles/R9-0431127/bundle.json').read_bytes())
changed = [name for name, pin in data['source_files'].items() if old['source_files'][name] != pin]
assert set(changed) == {'docs/HANDOFF.md', 'tests/unit/risk/test_engine_boundaries.py'}
assert data['source_files']['tests/unit/risk/test_engine_boundaries.py'] == '8d0e252bc5f8a67a35727127d8f06370f8b2c6bddf693f788b1ce0b0520e5186'
assert data['prepared_ready_rows'][row['id']] == old['prepared_ready_rows'][row['id']]
receipt = {
    'release': 'BOUNDED_H4_PACK', 'bundle_sha256': sha(raw),
    'source_head': data['source_head'], 'ready_rows': 1,
    'peer_reviews': reviews, 'kill_acceptance': False,
    'root_source_review': 'Same exact old041 production mutant. Conservative test-only common5s boundary, old39 functions and all oldbytes retained. Only three new adjacent boundary cases are executed, with opt-in restored-original recheck after verified restore. Old04115PASS remains raw survivor0credit; all129 other R9 witnesses and production pins unchanged and reused.',
    'v2_native_validation_scope': 'Optional restored recheck exercised here; exact explicit pytest.fail branch still pending separate original C3 cases. V1 unchanged paths reuse prior validation.',
    'expected': 'baseline3PASS, mutant2PASS+1 real equality AssertionError, restored original3PASS;3distinct new cases/9executions; source1257 unchanged',
    'H4_full_acceptance': False,
}
out = bundle / 'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'release': receipt['release'], 'bundle_sha256': sha(raw), 'review_sha256': sha(out.read_bytes())}))

from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
h4 = cache / 'h4-execution'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
archive = cache / 'linux-archives/P4-H4-041-BOUNDARY'
manifest_raw = (archive / 'manifest.json').read_bytes()
assert sha(manifest_raw) == '8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630'
manifest = json.loads(manifest_raw)
sources = [
    ('r11-explicit-fail', 'a133d10e44d2031dc88a465b936f868e869c259be7757645515ced6d9abe39cd', '58689fb6ce6a5914bffe6dc85656c665a050730d806165e60b7fd104d4e77ff3'),
    ('remaining-collect-assertion', 'df3dd444192073979253be5d07001ecd76562aacc80ccd72282f898dbf6e70f7', '402de4e395ace94014fe9d9e8e6c789d51d3f919505ec17d81c6101a65383821'),
]
rows, reviews = [], {}
for name, pin, review_pin in sources:
    path = h4 / 'packs' / name
    raw = (path / 'catalogue.json').read_bytes()
    review_raw = (path / 'review.json').read_bytes()
    assert sha(raw) == pin and sha(review_raw) == review_pin
    data = json.loads(raw)
    assert data['source_head'] == manifest['head']
    for original in data['mutations']:
        row = copy.deepcopy(original)
        assert row['status'] == 'READY' and row['recheck_restored'] is True
        assert row['base_sha256'] == manifest['files'][row['path']]
        assert row['tests'] == row['primary_nodes']
        row['bounded_review_catalogue_sha256'] = pin
        rows.append(row)
    reviews[name] = {'catalogue_sha256': pin, 'review_sha256': review_pin}
assert {row['id'] for row in rows} == {'H4-R11-C3-M1', 'H4-R11-C3-M22', 'H4-MV14b-COLLECT-VENUES'}
for name, pin in json.loads((h4 / 'bundles/R9-041-BOUNDARY/bundle.json').read_bytes())['harness_sha256'].items():
    if name.endswith('.py'):
        assert sha((h4 / 'harness-v2' / name).read_bytes()) == pin
restore_review = h4 / 'packs/r9-041-boundary/handoff-runtime-review.json'
assert sha(restore_review.read_bytes()) == 'dbd2009a9ab8aa309680c378b624b0c1d8ac34e929b9c6a33a6f8c67f5eb64ad'
assert json.loads(restore_review.read_bytes())['issues'] == []
pack = {
    'schema': 'h4-pack-v1', 'pack_id': 'SMALL-CONTRACTS-CEF',
    'source_head': manifest['head'], 'source_manifest_sha256': sha(manifest_raw),
    'source_archive_sha256': manifest['archive_sha256'], 'mutations': rows,
    'origin_reviews': reviews, 'fresh_credit': 0,
    'root_review': 'Root read actual _check_guard_model activation/current-root/canary equality and original sequential positive test. C3-M1/M22 retain original edits and three named selectors, explicit native _bound pytest.fail at valid positive commit required. COLLECT uses exact original second reason-code assertion only, unchanged valid two-venue fixture; old mixed exception+assertion INFRA remains preserved0credit. No test rewrite or raw exception-policy widening. All3 require pristine baseline, actual named call assertion, exact restore and fresh restored green; manual causal review before credit.',
    'runtime_validation': 'Exact native pytest.fail.Exception on two original previously unexecuted C3 mutants plus ordinary AssertionError standalone collector. Existing041 validates opt-in restored success path. No completed campaign replay.',
    'phase_acceptance': False,
}
out = h4 / 'packs/small-contracts-cef'
out.mkdir()
catalogue = out / 'catalogue.json'
catalogue.write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
bundle = h4 / 'bundles/SMALL-CONTRACTS-CEF'
subprocess.run([sys.executable, '-I', str(h4 / 'harness-v2/host.py'), 'prepare',
                '--source', str(archive / 'source'), '--manifest', str(archive / 'manifest.json'),
                '--archive', str(archive / 'source.zip'), '--catalogue', str(catalogue),
                '--bundle-dir', str(bundle), '--image-id',
                'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
                '--purpose', 'h4'], cwd=root, check=True)
bundle_raw = (bundle / 'bundle.json').read_bytes()
data = json.loads(bundle_raw)
assert len(data['prepared_ready_rows']) == 3
release = {
    'release': 'BOUNDED_H4_PACK', 'bundle_sha256': sha(bundle_raw),
    'source_head': manifest['head'], 'ready_rows': 3, 'origin_reviews': reviews,
    'root_source_review': pack['root_review'], 'harness_v2_restore_native_peer_sha256': sha(restore_review.read_bytes()),
    'kill_acceptance': False, 'H4_full_acceptance': False,
}
(bundle / 'root-frozen-review.json').write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'bundle_sha256': sha(bundle_raw), 'catalogue_sha256': sha(catalogue.read_bytes()),
                  'root_release_sha256': sha((bundle / 'root-frozen-review.json').read_bytes()), 'status': 'PREPARED_NOT_RUN'}))

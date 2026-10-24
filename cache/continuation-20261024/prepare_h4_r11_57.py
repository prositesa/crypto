from pathlib import Path
import copy
import difflib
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
authorities = [
    ('r11-reviewed/extension-v2', '099a90c23899717e8782e1ff22b0e01b5d8c1bf2f011a2c6b3224aed7290e3dd', 'ce91ebd44242fa12091d14e16834cf943f850ac7717e81433ab5748d96329649'),
    ('r11-reviewed/extension-v3', 'aeefb8de5c460037a63f3c58c24d531b49e1aa5d2ece7caace46415fa001b21e', '07e42c98dcb35e9e66c007a77a94e376cc4a0a01e31089e02b58e8d6657301e1'),
]
rows, authorities_out = {}, []
for folder, catalogue_pin, review_pin in authorities:
    path = h4 / 'packs' / folder
    catalogue_raw = (path / 'catalogue.json').read_bytes()
    review_raw = (path / 'review.json').read_bytes()
    assert sha(catalogue_raw) == catalogue_pin and sha(review_raw) == review_pin
    catalogue = json.loads(catalogue_raw)
    for row in catalogue['mutations']:
        if row['status'] == 'READY':
            assert row['id'] not in rows
            rows[row['id']] = copy.deepcopy(row)
    authorities_out.append({'folder': folder, 'catalogue_sha256': catalogue_pin, 'review_sha256': review_pin})
accepted = json.loads((h4 / 'acceptance/first302.json').read_bytes())
old_ids = {row['id'] for row in accepted['kill_table']}
assert len(rows) == 57 and not old_ids.intersection(rows)
for row in rows.values():
    assert manifest['files'][row['path']] == row['base_sha256']
    assert row['primary_nodes'] and all('::' in node for node in row['primary_nodes'])
    assert row['application']['kind'] == 'scoped_replace'
    assert row.get('recheck_restored') is not True
    difference = ''.join(difflib.unified_diff(row['application']['old'].splitlines(True), row['application']['new'].splitlines(True), n=1))
    print(json.dumps({'id': row['id'], 'scope': row['application']['scope'], 'delta': difference[:420],
                      'primaries': row['primary_nodes'], 'description': row['description'][:140]}))
pack = {'schema': 'h4-pack-v1', 'pack_id': 'R11-57-CEF', 'source_head': manifest['head'],
        'source_manifest_sha256': sha(manifest_raw), 'source_archive_sha256': manifest['archive_sha256'],
        'mutations': list(rows.values()), 'authorities': authorities_out,
        'no_previously_accepted_id_selected': True, 'eligibility_only': True, 'fresh_credit': 0,
        'strict_assertion_policy': 'Unchanged exact actual call AssertionError/pytest.fail.Exception; semantic-exception holds are excluded pending separate row-specific review. Native green baseline/collection/origins/settings/restore and independent causal audit before acceptance.'}
out = h4 / 'packs/r11-57-cef'
out.mkdir()
catalogue = out / 'catalogue.json'
catalogue.write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
bundle = h4 / 'bundles/R11-57-CEF'
subprocess.run([sys.executable, '-I', str(h4 / 'harness-v2/host.py'), 'prepare',
                '--source', str(archive / 'source'), '--manifest', str(archive / 'manifest.json'),
                '--archive', str(archive / 'source.zip'), '--catalogue', str(catalogue),
                '--bundle-dir', str(bundle), '--image-id',
                'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba', '--purpose', 'h4'], cwd=root, check=True)
print(json.dumps({'catalogue_sha256': sha(catalogue.read_bytes()), 'bundle_sha256': sha((bundle / 'bundle.json').read_bytes()), 'status': 'PREPARED_NOT_RELEASED_NOT_RUN', 'ready': len(rows)}))

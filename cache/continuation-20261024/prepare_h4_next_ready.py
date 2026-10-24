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
label = sys.argv[1]
configs = {
    'R0-R8-169-CEF': (169, [
        ('r0-r8-release-review/catalogue-cef-strict.json', '1938efe1246d380857f91d940993a32d0333dc58ff1e7d92b9927458c1383861',
         'r0-r8-release-review/independent-review.json', 'aef68754ce6f94d630da1da809f82f614d5336935873517255ef56b923140866')]),
    'R11-165-CEF': (165, [
        ('r11-reviewed/extension-v4a/catalogue.json', '03115b0747ea3a6c0efb000af5a97d71d2f068516bf0b4e1d783eb6639a9483d',
         'r11-reviewed/extension-v4a/review.json', '15c2435f07f6a64258ee7759f315921ecb582da2c245e914ecdce014e4c290e8'),
        ('r11-reviewed/extension-v4b/catalogue.json', 'c72d8e908ebf6c2ba7198c3a66af3bb7b6cb4c2d975d8969540ac91278c4ace5',
         'r11-reviewed/extension-v4b/review.json', 'a6677fadb0706d978e45bdd4d28f534c7bdf55cbe7f0166bb3fb1b28ecf41a7d')]),
}
count, inputs = configs[label]
archive = cache / 'linux-archives/P4-H4-041-BOUNDARY'
manifest_raw = (archive / 'manifest.json').read_bytes()
assert sha(manifest_raw) == '8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630'
manifest = json.loads(manifest_raw)
rows, reviews = [], []
for catalogue_name, pin, review_name, review_pin in inputs:
    catalogue_raw = (h4 / 'packs' / catalogue_name).read_bytes()
    review_raw = (h4 / 'packs' / review_name).read_bytes()
    assert sha(catalogue_raw) == pin and sha(review_raw) == review_pin
    data = json.loads(catalogue_raw)
    assert data['source_head'] == manifest['head']
    for original in data['mutations']:
        if original['status'] == 'READY':
            row = copy.deepcopy(original)
            assert row['base_sha256'] == manifest['files'][row['path']]
            assert row['primary_nodes'] and all('::' in node for node in row['primary_nodes'])
            row['source_review_catalogue_sha256'] = pin
            rows.append(row)
    reviews.append({'catalogue': catalogue_name, 'sha256': pin, 'review': review_name, 'review_sha256': review_pin})
assert len(rows) == len({row['id'] for row in rows}) == count
old_ids = {row['id'] for row in json.loads((h4 / 'acceptance/first302.json').read_bytes())['kill_table']}
old_ids.update(row['id'] for row in json.loads((h4 / 'runs/R11-57-CEF/results.json').read_bytes())['results'])
assert not old_ids.intersection(row['id'] for row in rows)
pack = {'schema': 'h4-pack-v1', 'pack_id': label, 'source_head': manifest['head'],
        'source_manifest_sha256': sha(manifest_raw), 'source_archive_sha256': manifest['archive_sha256'],
        'mutations': rows, 'source_reviews': reviews, 'fresh_credit': 0,
        'root_release_scope': 'Unexecuted original scoped faults and retained named financial/control oracles only. Source reviewers read current actual producers/fixtures; root verifies exact payload/provenance and current source pins. All previous302 and all57 attempted rows excluded. Semantic exceptions, composite payload debt, missing anchors/selectors and metadata exclusions not promoted. Native baseline/import/profile/collection/restore and independent actual cause review required. No Phase4 acceptance inferred.'}
out = h4 / 'packs' / label.lower()
out.mkdir()
catalogue = out / 'catalogue.json'
catalogue.write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
bundle = h4 / 'bundles' / label
subprocess.run([sys.executable, '-I', str(h4 / 'harness-v2/host.py'), 'prepare',
                '--source', str(archive / 'source'), '--manifest', str(archive / 'manifest.json'),
                '--archive', str(archive / 'source.zip'), '--catalogue', str(catalogue), '--bundle-dir', str(bundle),
                '--image-id', 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
                '--purpose', 'h4'], cwd=root, check=True)
bundle_raw = (bundle / 'bundle.json').read_bytes()
data = json.loads(bundle_raw)
assert len(data['prepared_ready_rows']) == count
keys = {(row['path'], data['prepared_ready_rows'][row['id']]['mutant_sha256']) for row in rows}
assert len(keys) == count
prior = []
for other in ['OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127', 'R9-041-BOUNDARY', 'SMALL-CONTRACTS-CEF', 'R11-57-CEF']:
    prior.extend(json.loads((h4 / 'runs' / other / 'results.json').read_bytes())['results'])
assert not keys.intersection((row['path'], row['mutant_sha256']) for row in prior)
receipt = {'release': 'BOUNDED_H4_PACK', 'bundle_sha256': sha(bundle_raw), 'source_head': manifest['head'],
           'ready_rows': count, 'source_reviews': reviews, 'root_source_review': pack['root_release_scope'],
           'kill_acceptance': False, 'H4_full_acceptance': False, 'phase_acceptance': False}
(bundle / 'root-frozen-review.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'label': label, 'ready': count, 'bundle_sha256': sha(bundle_raw),
                  'catalogue_sha256': sha(catalogue.read_bytes()), 'release_sha256': sha((bundle / 'root-frozen-review.json').read_bytes())}), flush=True)

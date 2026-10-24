from pathlib import Path
from collections import Counter
import copy
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
harness = cache / 'h4-execution/harness'
sys.path.insert(0, str(harness))
from common import changed_bytes

legacy = cache / 'h4-execution/packs/remaining-legacy'
review_raw = (legacy / 'review.json').read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == '2dcdc6493c5af78d515a27946c18f1d7c605d20821460223f745813e17315657'
summary = json.loads((legacy / 'mapping-summary.json').read_bytes())
archive = cache / 'linux-archives/P4-RESIDUAL-CLOSURE'
manifest_raw = (archive / 'manifest.json').read_bytes()
manifest = json.loads(manifest_raw)
rows, originals, shared = [], [], {}
for table in summary['tables']:
    path = Path(table['path'])
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == table['sha256']
    pack = json.loads(raw)
    assert pack['source_head'] == manifest['head']
    for original in pack['mutations']:
        row = copy.deepcopy(original)
        originals.append({'id': row['id'], 'table': str(path), 'sha256': table['sha256']})
        if row['status'] == 'READY':
            original_bytes = (archive / 'source' / row['path']).read_bytes()
            assert hashlib.sha256(original_bytes).hexdigest() == row['base_sha256'] == manifest['files'][row['path']]
            changed = changed_bytes(original_bytes, row)
            compile(changed, row['path'], 'exec', dont_inherit=True)
            key = (row['path'], hashlib.sha256(changed).hexdigest(), row['target_kind'])
            if key in shared:
                primary = shared[key]
                primary['tests'] = sorted(set(primary['tests'] + row['tests']))
                primary['primary_nodes'] = sorted(set(primary['primary_nodes'] + row['primary_nodes']))
                primary.setdefault('shared_original_row_ids', [primary['id']]).append(row['id'])
                row['status'] = 'EQUIVALENT'
                row['disposition'] = 'Exact same complete mutated target bytes as ' + primary['id'] + '; both original oracle selections are executed together once. Alias receives0 distinct kill credit; full raw oracle outcomes remain reviewable.'
                row['shared_execution_id'] = primary['id']
            else:
                shared[key] = row
        rows.append(row)
for row in rows:
    if row['status'] == 'READY':
        row['tests'] = [node for node in row['tests'] if not any(node.startswith(other + '[') for other in row['tests'] if other != node)]
assert len(rows) == 110 and len({row['id'] for row in rows}) == 110
assert Counter(row['status'] for row in rows) == {'READY': 94, 'BLOCKED': 4, 'EQUIVALENT': 12}
output = cache / 'h4-execution/packs/remaining-reviewed'
output.mkdir()
catalogue = {'schema': 'h4-pack-v1', 'pack_id': 'REMAINING-0431127',
             'source_head': manifest['head'], 'source_manifest_sha256': hashlib.sha256(manifest_raw).hexdigest(),
             'source_archive_sha256': manifest['archive_sha256'], 'mutations': rows,
             'all_original110_rows_preserved': originals,
             'shared_execution_rule': 'Exact identical full mutated bytes share one fresh trial with the union of actual original tests/primaries. No duplicated kill credit.',
             'root_static_review': 'Reviewed original mapping/27 source-test pins, typed target interpretations, explicit CTX1..4 policy debt, AMD7 removals and exact full-byte duplicate identities. Only94 eligible unique edits are proposed; native baseline/cause/restore proof pending.'}
path = output / 'catalogue.json'
path.write_text(json.dumps(catalogue, indent=2) + '\n', encoding='utf-8')
review = {'status': 'ROOT_STATIC_REVIEWED_FOR_BOUNDED_NATIVE_CANDIDATES',
          'catalogue_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
          'source_head': manifest['head'], 'rows': 110, 'READY_unique_edits': 94,
          'numeric_context_BLOCKED': 4, 'exact_report_duplicates': 8,
          'shared_payload_aliases_with_union_oracles': 4, 'fresh_kills': 0,
          'legacy_review_sha256': hashlib.sha256(review_raw).hexdigest()}
(output / 'root-review.json').write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
bundle = cache / 'h4-execution/bundles/REMAINING-0431127'
command = [sys.executable, '-I', str(harness / 'host.py'), 'prepare', '--source', str(archive / 'source'),
           '--manifest', str(archive / 'manifest.json'), '--archive', str(archive / 'source.zip'),
           '--catalogue', str(path), '--bundle-dir', str(bundle), '--image-id',
           'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba', '--purpose', 'h4']
subprocess.run(command, cwd=root, check=True)
print(json.dumps(review), flush=True)

from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
folder = root / 'h4-execution/packs/own20'
original = (folder / 'catalogue.json').read_bytes()
assert hashlib.sha256(original).hexdigest() == '2aab716df6ddce0d876fc8e2de31a7f81aa76cee686bef8fac41c8b64fddc975'
review_raw = (folder / 'reviewer-followup.json').read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == 'f5e206af53e5a86d21696827efd06f5f22a3931cd6a8ad0ca4c689bfa955ec52'
review = json.loads(review_raw)
archive = root / 'linux-archives/P4-RESIDUAL-CLOSURE'
manifest_raw = (archive / 'manifest.json').read_bytes()
manifest = json.loads(manifest_raw)
pack = json.loads(original)
pack.update(pack_id='OWN20-0431127', source_head=manifest['head'],
            source_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
            source_archive_sha256=manifest['archive_sha256'], source_file_count=len(manifest['files']),
            binding_provenance={'original_catalogue_sha256': hashlib.sha256(original).hexdigest(),
                                'author_witness_review_sha256': hashlib.sha256(review_raw).hexdigest(),
                                'independent_review': 'PENDING', 'runtime_execution': 'NOT_RUN'})
direct = set(review['strict20_ids'])
assert len(direct) == 20
for row in pack['mutations']:
    assert row['base_sha256'] == manifest['files'][row['path']]
    witness = next(item for item in review['per_row'] if item['id'] == row['id'])
    if row['id'] in direct:
        assert row['status'] == 'READY' and witness['strict20_slot']
        assert witness['named_causal_witness']['selector'] in row['primary_nodes']
        row['disposition'] = 'Static direct-witness candidate, rebound once to corrected source; independent root/peer review and native baseline/mutant proof still required. No kill credit.'
    elif row['id'] in review['conditional_ids']:
        row['status'] = 'BLOCKED'
        row['disposition'] = 'Preserved conditional integration reserve: verifier may safely refuse before numeric tail. Not selected for direct20 campaign; needs separate causal review, zero credit.'
    else:
        assert row['id'] in review['blocked_ids'] and row['status'] == 'BLOCKED'
    row['author_witness_class'] = witness.get('static_witness_class')
assert sum(row['status'] == 'READY' for row in pack['mutations']) == 20
output = folder / 'catalogue-0431127.json'
assert not output.exists()
output.write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
assert hashlib.sha256((folder / 'catalogue.json').read_bytes()).hexdigest() == hashlib.sha256(original).hexdigest()
print(json.dumps({'catalogue': str(output), 'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
                  'rows_preserved': 24, 'READY': 20, 'BLOCKED': 4, 'native_executions': 0}), flush=True)

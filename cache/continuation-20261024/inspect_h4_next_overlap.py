from pathlib import Path
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
data = json.loads((root / 'bundles/R11-165-CEF/bundle.json').read_bytes())
pack = json.loads((root / 'bundles/R11-165-CEF/catalogue.json').read_bytes())
prior = []
for label in ['OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127', 'R9-041-BOUNDARY', 'SMALL-CONTRACTS-CEF', 'R11-57-CEF']:
    prior.extend((label, row) for row in json.loads((root / 'runs' / label / 'results.json').read_bytes())['results'])
for row in pack['mutations']:
    key = row['path'], data['prepared_ready_rows'][row['id']]['mutant_sha256']
    for label, old in prior:
        if key == (old['path'], old['mutant_sha256']):
            print(json.dumps({'new_id': row['id'], 'prior_pack': label, 'prior_id': old['id'],
                'prior_status': old['status'], 'new_tests': row['tests'], 'new_primaries': row['primary_nodes'],
                'old_primaries': old['primary_nodes'], 'new_primaries_subset_old': set(row['primary_nodes']) <= set(old['primary_nodes'])}))

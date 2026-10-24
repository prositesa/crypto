from pathlib import Path
import collections
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
labels = ['OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127']
items = []
for label in labels:
    result = json.loads((root / 'runs' / label / 'results.json').read_bytes())
    for row in result['results']:
        if row['status'] == 'KILLED_CANDIDATE':
            items.append((label, row['id'], row['path'], row['mutant_sha256']))
grouped = collections.defaultdict(list)
for label, mid, path, mutant in items:
    grouped[(path, mutant)].append({'pack': label, 'id': mid})
print(json.dumps({'actual_candidate_rows': len(items), 'unique_full_byte_edits': len(grouped),
                  'duplicate_payloads': [rows for rows in grouped.values() if len(rows) > 1]}))

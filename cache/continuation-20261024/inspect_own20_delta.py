from pathlib import Path
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/packs/own20')
catalogue = json.loads((root / 'catalogue-0431127.json').read_bytes())
review = json.loads((root / 'reviewer-followup.json').read_bytes())
for row in catalogue['mutations']:
    if row['status'] != 'READY':
        continue
    witness = next(item for item in review['per_row'] if item['id'] == row['id'])
    print(json.dumps({'id': row['id'], 'path': row['path'], 'scope': row['application']['scope'],
                      'old': row['application']['old'], 'new': row['application']['new'],
                      'primary': row['primary_nodes'], 'reason': witness['causal_reasoning'],
                      'assertions': witness['named_causal_witness'].get('assertions', [])}), flush=True)

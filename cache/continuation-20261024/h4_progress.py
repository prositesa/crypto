from pathlib import Path
from collections import Counter
import json
import sys

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for label in sys.argv[1:] or ['OWN20-0431127', 'R10-0431127']:
    path = cache / 'runs' / label / 'results.json'
    if not path.exists():
        print(json.dumps({'label': label, 'status': 'HOST_OR_CONTAINER_PREPARATION'}), flush=True)
        continue
    try:
        data = json.loads(path.read_bytes())
    except json.JSONDecodeError:
        print(json.dumps({'label': label, 'status': 'CHECKPOINT_WRITE_IN_PROGRESS'}), flush=True)
        continue
    print(json.dumps({'label': label, 'status': data['status'],
        'baselines': len(data['baselines']), 'baseline_status': dict(Counter(row['status'] for row in data['baselines'].values())),
        'trials': len(data['results']), 'outcomes': dict(Counter(row['status'] for row in data['results'])),
        'last': [{'id': row['id'], 'status': row['status']} for row in data['results'][-3:]],
        'nonkills': [{'id': row['id'], 'status': row['status'], 'path': row['path'], 'primary_nodes': row['primary_nodes']} for row in data['results'] if row['status'] != 'KILLED_CANDIDATE'],
        'error': data.get('error'), 'source_unchanged': data.get('source_unchanged')}), flush=True)

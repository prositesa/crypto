from pathlib import Path
import hashlib
import json
import sys

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
for arg in sys.argv[1:]:
    path = cache / arg
    raw = path.read_bytes()
    data = json.loads(raw)
    result = {'path': arg, 'sha256': hashlib.sha256(raw).hexdigest(), 'keys': list(data)}
    for key, value in data.items():
        if key in {'launcher', 'trials', 'rows', 'kill_table', 'results', 'source_files', 'source_map', 'baselines', 'baseline_groups', 'preserved_initial_receipt', 'initial_receipt'}:
            continue
        rendered = json.dumps(value)
        if len(rendered) < 1400:
            result[key] = value
    print(json.dumps(result))

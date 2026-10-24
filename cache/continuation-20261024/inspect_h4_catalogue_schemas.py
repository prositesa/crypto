from pathlib import Path
import json

root = Path('C:/Users/NSDAA/CRYPTO')
inventory = json.loads((root / '.cache/continuation-20261024/h4-inventory/result.json').read_text(encoding='utf-8'))
for task, key in [('R9', 'catalogue'), ('R10', 'catalogue'), ('R11', 'table')]:
    section = inventory[task][key]
    info = section['file']
    path = Path(info['path'])
    data = json.loads(path.read_text(encoding='utf-8'))
    print(task, path)
    print('root:', type(data).__name__, list(data)[:12] if isinstance(data, dict) else len(data))
    if isinstance(data, dict):
        for name, value in data.items():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                print('rowskey', name, 'count', len(value), 'keys', sorted(value[0]))
                print('small', json.dumps({k: v for k, v in value[0].items() if k not in {'old', 'new', 'local_old', 'local_new', 'inherited_accepted_evidence'}})[:1800])
    elif isinstance(data, list):
        print('keys', sorted(data[0]), 'first', json.dumps(data[0])[:1800])

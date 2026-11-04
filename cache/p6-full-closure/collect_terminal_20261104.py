from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache')
targets = [
    ('p6-main84-failed15-repair1', '*X86-result.json'),
    ('p6-main84-failed5-repair2', '*X86-result.json'),
    ('p6-main84-final2-repair3', '*X86-result.json'),
    ('p5-native-risk-read-nonblocking-fixture2', '*X86-result.json'),
    ('p5-control-runtime-first1', '*X86-result.json'),
    ('p5-control-runtime-fixture2', '*X86-result.json'),
    ('p5-admin-live-authority-current1', '*result.json'),
    ('p5-admin-risk-status-current1', '*result.json'),
]
for directory, pattern in targets:
    for path in (root / directory).glob(pattern):
        data = json.loads(path.read_text(encoding='utf-8'))
        summary = data.get('summary', {})
        steps = summary.get('steps', {})
        print(json.dumps({
            'path': str(path.relative_to(root)),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            **{key: data.get(key) for key in ('head', 'state', 'qualified', 'exit', 'log_sha256')},
            'verdict': summary.get('verdict'),
            'outcomes': {key: value.get('report', {}).get('outcomes') for key, value in steps.items() if key.startswith('pytest')},
            'findings': summary.get('findings'),
        }))

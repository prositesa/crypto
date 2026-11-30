import importlib.util
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
spec = importlib.util.spec_from_file_location('official_qualification', root / '_wf/claude-85437152/qualify.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
cases = [
    ('DIAG-P6-FAST-AD3938-XB', 'DIAG-P6-FAST-XB'),
    ('DIAG-P6-HISTORY-F78120-XB', 'DIAG-P6-HISTORY-XB'),
    ('DIAG-P6-BOUNDARY-A651C0-XB', 'DIAG-P6-BOUNDARY-XB'),
]
for label, source_name in cases:
    output = root / '.cache/integration/diagnostics' / label
    frozen = root / '.cache/integration/frozen' / source_name
    meta = json.loads((output / 'diagnostic.json').read_text(encoding='utf-8'))
    process = json.loads((output / 'diagnostic.process.json').read_text(encoding='utf-8'))
    assert process['terminal'] is True
    assert meta['status_before'] == meta['status_after'] == []
    head = subprocess.check_output(['git', '-C', str(frozen), 'rev-parse', 'HEAD'], text=True).strip()
    assert head == meta['head'] == meta['head_after']
    assert not subprocess.check_output(['git', '-C', str(frozen), 'status', '--porcelain'], text=True)
    summary_path = frozen / '.cache/linux-gate' / label / 'run-0001/summary.json'
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    archive, digest = module.archive_logs(output, frozen, label)
    record = {
        'label': label, 'head': head, 'qualifying': False,
        'diagnostic_exit': meta['exit'],
        'outcomes': summary['steps'].get('pytest-B', {}).get('report', {}).get('outcomes', {}),
        'archive': str(archive), 'archive_sha256': digest,
        'byte_readback_verified': True,
    }
    with (output / 'archive.json').open('x', encoding='utf-8') as target:
        json.dump(record, target, indent=2)
        target.write('\n')
    print(json.dumps(record))

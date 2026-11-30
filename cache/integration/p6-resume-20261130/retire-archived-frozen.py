import hashlib
import importlib.util
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO').resolve()
parent = root / '.cache/integration/frozen'
spec = importlib.util.spec_from_file_location('official_qualification', root / '_wf/claude-85437152/qualify.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
cases = {
    'DIAG-P6-META-CE7B4C-XB': ['DIAG-P6-META-CE7B4C-XB'],
    'DIAG-P6-STATE-F17386-XB': ['DIAG-P6-STATE-F17386-XB', 'DIAG-P6-STATE-F17386-XB2'],
    'DIAG-P6-CLOSE-470248-XB': ['DIAG-P6-CLOSE-470248-XB'],
    'DIAG-P6-CATALOG-5A1FD5-XB': ['DIAG-P6-CATALOG-5A1FD5-XB', 'DIAG-P6-CATALOG-5A1FD5-XB2'],
    'DIAG-P6-DURABLE-0FCA0D-XB': ['DIAG-P6-DURABLE-0FCA0D-XB'],
    'DIAG-P6-FAST-XB': ['DIAG-P6-FAST-AD3938-XB'],
    'DIAG-P6-HISTORY-XB': ['DIAG-P6-HISTORY-F78120-XB'],
}
for name, labels in cases.items():
    frozen = parent / name
    assert frozen.resolve(strict=True).parent == parent.resolve(strict=True)
    before = module.receipt.ident(frozen)
    for label in labels:
        output = root / '.cache/integration/diagnostics' / label
        archived = json.loads((output / 'archive.json').read_text(encoding='utf-8'))
        meta = json.loads((output / 'diagnostic.json').read_text(encoding='utf-8'))
        process = json.loads((output / 'diagnostic.process.json').read_text(encoding='utf-8'))
        assert process['terminal'] is True
        assert meta['status_before'] == meta['status_after'] == []
        assert before['head'] == meta['head'] == meta['head_after'] == archived['head']
        assert archived['byte_readback_verified'] is True
        archive = Path(archived['archive'])
        assert archive.resolve().parent == (root / '.cache/integration/run-logs').resolve()
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == archived['archive_sha256']
    module.cleanup(frozen, parent, root, before)
    with (output / 'cleanup.json').open('x', encoding='utf-8') as target:
        json.dump({'head': before['head'], 'verified_owned_detached_worktree_removed': str(frozen), 'archive_labels': labels}, target, indent=2)
        target.write('\n')
    print('Removed owned archived detached source: ' + name)

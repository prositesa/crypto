"""Re-read saved Hypothesis statistics only. Never launches a test or changes pinned source."""
from pathlib import Path
import hashlib
import json
import re
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(sys.argv[1]).resolve()
assert out.is_relative_to(root / '.cache/continuation-20261024/linux-archives')
stem = sys.argv[2]
assert stem in {'thorough-P5', 'thorough-P4-R14'}
result_path = out / (stem + '-result.json')
original = json.loads(result_path.read_text(encoding='utf-8'))
assert original['exit'] == 0 and original['source_unchanged'] is True
raw_bytes = (out / (stem + '.log')).read_bytes()
raw = raw_bytes.decode('utf-8')
assert hashlib.sha256(raw_bytes).hexdigest() == original['raw_sha256']
headers = list(re.finditer(r'(?m)^(tests/[^\n]+::[^\n]+):[ \t]*$', raw))
statistics = {}
for index, match in enumerate(headers):
    end = headers[index + 1].start() if index + 1 < len(headers) else len(raw)
    block = raw[match.end():end]
    counts = [int(n) for n in re.findall(r'(?m)^\s*- (\d+) passing(?: examples)?(?:,|\b)', block)]
    assert counts, 'missing raw counts for ' + match[1]
    assert 'Stopped because settings.max_examples=10000' in block
    assert not re.search(r'(?m)^\s*- \d+ passing(?: examples)?, [1-9]\d* failing', block)
    statistics[match[1]] = counts
expected = original.get('expected_properties') or [original['test']]
missing = [node for node in expected if not any(key == node or key.startswith(node + '[') for key in statistics)]
assert not missing, missing
assert all(values and max(values) == 10000 for values in statistics.values())
manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
assert original['head'] == manifest['head']
assert all(hashlib.sha256((out / 'source' / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
backup = out / (stem + '-original-parser-result.json')
assert not backup.exists(), 'already reconciled; read the retained result instead'
backup.write_bytes(result_path.read_bytes())
fixed = dict(original)
fixed.update(statistics=statistics, missing_statistics=[], counts_proven_10000_each=True,
             counts_proven_10000=True,
             parser_reconciliation={'source': 'native saved raw log only', 'test_reexecuted': False,
               'original_preserved': backup.name, 'cause': 'Current Hypothesis uses N passing, not N passing examples',
               'raw_sha256': hashlib.sha256(raw_bytes).hexdigest(), 'source_files_reverified': len(manifest['files'])})
result_path.write_text(json.dumps(fixed, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': fixed['head'], 'properties': len(expected), 'statistics_rows': len(statistics), 'counts': statistics,
                  'source_unchanged': True, 'test_reexecuted': False}))

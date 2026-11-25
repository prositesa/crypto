"""Retain original terminal primary-source diagnostics, without product imports."""
from pathlib import Path
import json
import re

C = Path('C:/Users/NSDAA/CRYPTO')
label = 'DIAG-P5-CAUSE-d62a92-NEW4'
area = C / '.cache/integration/p5-continuity-20261124/writer-cost-baseline' / label
receipt_root = C / '.cache/integration/receipts'
receipt = json.loads((receipt_root / (label + '.json')).read_text())
assert receipt['state'] == 'TERMINAL' and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert json.loads((area / 'cleanup.json').read_text())['removed']
rows = []
for line in (receipt_root / (label + '.stdout.txt')).read_text().splitlines():
    prefix, marker, body = line.partition('PRIMARY-SOURCE-CAUSE ')
    if marker and re.fullmatch(r'[.FsxXE ]*', prefix):
        rows.append(json.loads(body))
assert rows
(area / 'complete-primary-cause.json').write_text(json.dumps(rows, indent=2) + '\n')
for row in rows:
    print(json.dumps({key:row.get(key) for key in ('reason','state','observation_faults','captured_refusal_returns','captured_quality_returns','refusal_observation_overflow')}))

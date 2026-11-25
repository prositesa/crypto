"""Retain original terminal primary-source diagnostics, without product imports."""
from pathlib import Path
import json
import re
import sys

C = Path('C:/Users/NSDAA/CRYPTO')
assert len(sys.argv) in (1, 2)
label = sys.argv[1] if len(sys.argv) == 2 else 'DIAG-P5-CAUSE-d62a92-NEW4'
assert re.fullmatch(r'DIAG-P5-[A-Za-z0-9_-]+-NEW4', label)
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
    if row['reason'] == 'original_scenario_exit':
        print(json.dumps({'reason':row['reason'],'state':row['state'],'observation_faults':row['observation_faults'],'returns':[{key:item[key] for key in ('function','return_line','risk_code')} for item in row['captured_refusal_returns']],'first_quality':row['captured_quality_returns'][:1],'overflow':row['refusal_observation_overflow']}))

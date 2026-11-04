from pathlib import Path
import hashlib
import json
import re

base = Path('C:/Users/NSDAA/CRYPTO/.cache/p5-admin-risk-status-current1')
failed_log = base / 'source/.cache/linux-gate/P5-RISK-STATUS-FINAL-FULL/run-0001/pytest-B.log'
collection_log = base / 'source/.cache/linux-gate/P5-RISK-FULL-COLLECTION-DIAGNOSTIC/run-0001/pytest-B.log'
text = failed_log.read_text(encoding='utf-8')
progress = text.split('Timeout (0:02:00)!')[0]
completed = sum(len(match[1]) for line in progress.splitlines() if (match := re.fullmatch(r'([.sFEExX]+)(?:\s+\[\s*\d+%\])?', line)))
rows = [(match[1], int(match[2])) for line in collection_log.read_text(encoding='utf-8').splitlines() if (match := re.fullmatch(r'(tests/[^:]+\.py): (\d+)', line))]
cumulative = 0
affected = []
for name, count in rows:
    if cumulative <= completed < cumulative + count:
        affected.append({'file': name, 'file_count': count, 'preceding_cases': cumulative, 'next_ordinal_1_based': completed - cumulative + 1})
    cumulative += count
data = {'failed_log_sha256': hashlib.sha256(failed_log.read_bytes()).hexdigest(), 'collection_log_sha256': hashlib.sha256(collection_log.read_bytes()).hexdigest(), 'printed_completed_cases': completed, 'collected_cases': cumulative, 'inferred_next_file_only_not_proven_failed_node': affected, 'reason': 'pytest output interrupted before failed report; stack is recursive repr_args, no test identity was emitted', 'authoritative_acceptance': False}
(base / 'INTERRUPTED-B-COLLECTION-POSITION.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))

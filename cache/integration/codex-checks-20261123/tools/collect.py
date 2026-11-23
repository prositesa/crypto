"""Join saved exact-source receipts and reports; never execute product code."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

repo = Path('C:/Users/NSDAA/CRYPTO')
receipts = repo / '.cache/integration/receipts'
evidence = repo / '.cache/integration/codex-checks-20261123'

def classify(row):
    text = next((line for line in row['lines'] if line.startswith('E ')), '')
    if 'NOT_SENT' in text and 'SettingsVerdict.READY' in text:
        return 'SETTING_NOT_SENT'
    if 'PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE' in text:
        return 'FUNDING_CURRENT_PAIR_UNAVAILABLE'
    if 'NTC.STALE_MARKET_DATA' in text or 'no fresh actual manual top and open gate' in text:
        return 'STALE_MARKET_DATA_OR_CLOSED_GATE'
    if 'original single decision was not approved' in text:
        return 'PRIMARY_DECISION_NOT_APPROVED'
    if 'TimeoutError' in text or 'CancelledError' in text:
        return 'TIMEOUT_CHAIN_REQUIRES_FIRST_FRAME'
    return next((line[:180] for line in row['lines'] if line.startswith('E ')), 'NO_ERROR_LINE')

def read(label):
    outer_path = receipts / f'{label}.json'
    outer = json.loads(outer_path.read_text(encoding='utf-8'))
    raw_path = receipts / f'{label}.stdout.txt'
    raw = raw_path.read_bytes()
    inner = json.loads(next(line[len('LINUX-GATE-RESULT '):]
                            for line in raw.decode('utf-8').splitlines()
                            if line.startswith('LINUX-GATE-RESULT ')))
    assert outer['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert outer['before']['head'] == outer['after']['head']
    report = inner['steps']['pytest-B']['report']
    failures = {row['id']: {'class': classify(row), 'fingerprint': row['fingerprint']}
                for row in report['failures']}
    return {'label': label, 'head': outer['before']['head'], 'scope': outer['scope'],
            'exit': outer['exit'], 'identity': outer['identity'],
            'outcomes': report['outcomes'], 'failures': failures,
            'classes': dict(Counter(row['class'] for row in failures.values())),
            'receipt_sha256': hashlib.sha256(outer_path.read_bytes()).hexdigest(),
            'raw_stdout_sha256': hashlib.sha256(raw).hexdigest(),
            'native_complete': inner.get('complete')}

current = read('PRE-SYSINC-6c383c93-B')
native_path = receipts / 'NATIVE-NEWFAIL-6c383c93-B.json'
baseline_path = receipts / 'BASE-SYSINC2-f10b4f55-B.json'
joined = {'utc': datetime.now(timezone.utc).isoformat(), 'current_x86': current,
          'native_pending': not native_path.exists(), 'baseline_pending': not baseline_path.exists(),
          'classification': 'First reported exception signature; not an inferred causal diagnosis',
          'qualification': 'Diagnostic comparison only; no phase, merge or full-gate acceptance'}
if native_path.exists():
    native = read('NATIVE-NEWFAIL-6c383c93-B')
    assert native['head'] == current['head']
    joined['native'] = native
    saved_summary = evidence / 'native-summary.json'
    live_summary = (repo / '.claude/worktrees/fz-codex/newfail-6c383c93/.cache/linux-gate/'
                   'NATIVE-NEWFAIL-6c383c93-B/run-0001/summary.json')
    summary_path = saved_summary if saved_summary.exists() else live_summary
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    assert summary['complete'] is True
    assert summary['router']['removed'] is True
    assert summary['router']['host'] == 'root@172.31.0.3'
    joined['native_cleanup'] = summary['router']
if baseline_path.exists():
    baseline = read('BASE-SYSINC2-f10b4f55-B')
    joined['baseline_x86'] = baseline
    joined['failed_only_after_change'] = sorted(set(current['failures']) - set(baseline['failures']))
    joined['failed_only_at_baseline'] = sorted(set(baseline['failures']) - set(current['failures']))
    joined['shared_failures'] = len(set(current['failures']) & set(baseline['failures']))
evidence.mkdir(parents=True, exist_ok=True)
(evidence / 'comparison.json').write_text(json.dumps(joined, indent=2), encoding='utf-8')
for key in ('native', 'baseline_x86'):
    if key in joined:
        print(key, joined[key]['outcomes'], joined[key]['classes'])
print('native_pending', joined['native_pending'], 'baseline_pending', joined['baseline_pending'])
if 'failed_only_after_change' in joined:
    print('current-only failed ids:', len(joined['failed_only_after_change']))
    print('baseline-only failed ids:', len(joined['failed_only_at_baseline']))

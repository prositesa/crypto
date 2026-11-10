from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
start = json.loads((O / 'ROOT_E4_NATIVE41_START.json').read_text(encoding='utf-8'))
label = start['label']
run = Path(start['worktree']) / '.cache/linux-gate' / label / 'run-0001'
receipts = R / '.cache/integration/receipts'
receipt = json.loads((receipts / (label + '.json')).read_text(encoding='utf-8'))
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == receipt['after']['head'] == start['head']
assert summary['complete'] and summary['router']['removed']
report = summary['steps']['pytest-A']['report']
assert report['outcomes'] == {'failed': 15, 'passed': 26}
failures = report['failures']
assert len(failures) == 15
cold = [f for f in failures if any('not in sys.modules' in line for line in f['lines'])]
assert len(cold) == 14
positive = [f for f in failures if f not in cold]
assert len(positive) == 1 and any('plaintext origin' in line for line in positive[0]['lines'])
raw = (run / 'router-pytest-A.log').read_bytes()
for name, suffix in [('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json'), ('router-result.json', '.native-result.json'), ('failures.json', '.failures.json'), ('observed-results.json', '.observed-results.json')]:
    value = (run / name).read_bytes()
    target = receipts / (label + suffix)
    if target.exists():
        assert target.read_bytes() == value
    else:
        target.write_bytes(value)
result = {
    'grade': 'ACTUAL_NATIVE_26PASS_15FIXTURE_FAILURES_NOT_PHASE_ACCEPTANCE',
    'head': start['head'], 'identity': receipt['identity'], 'run_removed': True,
    'stage_seconds': summary['steps']['pytest-A']['seconds'], 'outcomes': report['outcomes'],
    'raw_sha256': hashlib.sha256(raw).hexdigest(),
    'failed_selectors': [f['id'] for f in failures],
    'cause': {
        'cold14': 'Child helper import financial_source -> paper_profiles._core -> test_app.settings_at -> app/direct execution_bootstrap precedes asserted first-import boundary. No product import/census cause inferred.',
        'positive1': 'Actual runtime constructs TransportSettings/StreamSettings with explicit False before patched transport factories; test supplies HTTP loopback origins, so original policy refuses before factory callback.',
    },
    'next': 'Root test-fixture-only repair after E11 freezes funding union. Keep absent-module assertion, callbacks=0, strict genuine originals/restore and all product code. Failed15 only; retain26 separate scoped passes, no whole41 replay/READY claim.',
}
dest = O / 'ROOT_E4_ACTUAL_NATIVE41_RESULT.json'
assert not dest.exists()
dest.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} terminal339s 26PASS15FAIL/CLEAN/sourcee4 held/run removed. All41 now executed; original1152 collection failure retained. Fourteen child controls fail BEFORE mutation because financial_source -> paper_profiles -> test_app -> app/execution_bootstrap helper imports violate their cold absent assertion. One default-runtime positive refuses original plaintext policy before patched factory (explicitFalse settings construction). Full raw/RESULT/native-result/failures/observed/receipt canonical; ROOT_E4_ACTUAL_NATIVE41_RESULT.json binds exact failed15. Root CLAIMS fixture-only successor AFTER E11 fundingunion freeze: existing default test + finite NEW tests/support/native_paper_cold.py physical Store/public-source fixture without app/bootstrap imports, original functional wait/config rows/real Source and all cold assertions/donor0/restore retained. Loopback fixture must declare plaintext only at settings construction, exact loopback origins/original transport factories; no product or policy change. Recheck affected dependency inputs then failed15 only, no26 replay or READY/fullphase upgrade. UID Field37 freeze and Recon review proceed separately; Claude keeps only RouteB/Census.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
lines = s.splitlines(keepends=True)
title = '| P5 current PAPER consumer integration |'
found = [i for i, line in enumerate(lines) if line.startswith(title)]
assert len(found) == 1
lines[found[0]] = title + ' Root01a187fc fixture repair / E11 integration helper / win-naji | e4 native41 actual26PASS15FAIL/CLEAN339s/source held/removed; 14 cold-helper import boundary failures and1 loopback settings refusal. Failed15 test-only repair Root after E11 ordinary0b1 union freezes; original26 scoped passes retained. No default operating/phase acceptance. |\n'
s = ''.join(lines)
old = 'إصلاح جمع الاختبارات اجتاز مراجعة المصدر، وفحص٤١حالة على الراوتر جارٍ؛ لا قبول تشغيلي بعد.'
new = 'إصلاح جمع الاختبارات اجتاز مراجعة المصدر؛ فحص٤١حالة على الراوتر نجح٢٦وفشل١٥في تجهيزات البدء البارد والاتصال المحلي، ويصلحها كوديكس دون تغيير قيود المنتج. لا قبول تشغيلي بعد.'
assert s.count(old) == 1
s = s.replace(old, new, 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve actual native consumer results and claim failed fixture repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('E4_ACTUAL_RESULT_SAVED', hashlib.sha256(dest.read_bytes()).hexdigest())

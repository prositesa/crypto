from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
label = 'ROOT-PRICE-PEER-0FC-ARM'
W = R / '.claude/worktrees/p5-native-contract-price'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/peer-transport-v1'
receipt_path = R / f'.cache/integration/receipts/{label}.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == '0fc2a47b067be0d285c18d8cddfd5f4de6d46de6'
raw = W / f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
saved = R / f'.cache/integration/receipts/{label}.router.log'
data = raw.read_bytes()
saved.write_bytes(data)
lines = data.decode('utf-8').splitlines()
marker = 'NATIVE_PRICE_TRANSPORT_DIAG '
diagnostic = [json.loads(line.removeprefix(marker)) for line in lines if line.startswith(marker)]
assert len(diagnostic) == 1
result = {
    'grade': 'ACTUAL_NATIVE_RED_CALL_AND_TEARDOWN_CLEAN_SOURCE',
    'source': receipt['before']['head'],
    'receipt_sha256': hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
    'raw_sha256': hashlib.sha256(data).hexdigest(),
    'actual_failure': 'line745 expected exact listing snapshot and book are required; observed market publication is stale or from another monotonic chronology',
    'actual_transport_diagnostic': diagnostic[0],
    'limits': 'weak allocation links cleared before original deallocation; allocation owner UNKNOWN. One-shot schedule not accepted. Seven other cases still uncollected.',
}
(Q / 'ROOT_ACTUAL_0FC_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')

p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
old = next(line for line in s.splitlines() if 'STARTONLY ROOT-PRICE-PEER-0FC-ARM' in line)
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
new = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: FULL11:35 SI9 x86 5632+approvedskip1 each/CLEAN acknowledged; b347 native NOTstarted because named W is now actual2ab SI8/source changed; send current frozen qualified source. ROOT-PRICE-PEER-0FC-ARM actualRED call+teardown/CLEAN91.29s, canonicalraw/ROOT_ACTUAL_0FC_RESULT saved: expected missinglisting/book but actual market publication chronology/staleness; no cause assumed. Transport weakjoin UNKNOWN after GC, actual6unclosed events retained/no owner guess; product3b/oldoracles held, oneShot notaccepted/sevenuncollected. Root owns measured next price schedule/lifetime fix. STARTONLY ROOT-KEYTRACE-36D-ARM clean36d00e01bc77370e07bbbc9f1884fc002d8815c1 currentPG160GREEN/fullidentity exact, NEW diagnostic-only originalN1 first-window keyordinals, no product/budget/cache changes; expectedRED diagnostic notperformanceacceptance. Recon acceptedSTATUS supplier/remainder after904PASS, SYSTEM E11+UID genuine/recovery Source progressing. FinalREADY/default/full5/6/deployOPEN.'
s = s.replace(old, new, 1)
rows = s.splitlines(keepends=True)
matched = 0
for i, row in enumerate(rows):
    if row.startswith('| P5 native raw1m contract-price publication |'):
        cells = row.split('|')
        assert len(cells) == 5
        cells[3] = ' RED0fc actualcall/teardown CLEAN91.29s; expected missing listing/book but actual market publication chronology/staleness. Product3b/old93asserts held; weak transport allocation join UNKNOWN after GC, actual unclosed events retained. Root measures next chronology/TCP remedy; sevenuncollected/default/finaltrain/full5/6/deploy OPEN. Evidence peer-transport-v1/ROOT_ACTUAL_0FC_RESULT.json. '
        rows[i] = '|'.join(cells)
        matched += 1
assert matched == 1, matched
assert p.read_bytes() == before
p.write_bytes(''.join(rows).encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=R, check=True)
subprocess.run(['git', 'commit', '-m', 'Preserve actual price native failure and start original key diagnostic'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
print(json.dumps({'result': str(Q / 'ROOT_ACTUAL_0FC_RESULT.json'), 'next': 'ROOT-KEYTRACE-36D-ARM'}))

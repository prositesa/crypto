from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
records = []
for leg in ('A', 'B'):
    label = 'ROOT-SI9-B347-DELTA-' + leg
    rp = R / f'.cache/integration/receipts/{label}.json'
    receipt = json.loads(rp.read_text(encoding='utf-8'))
    assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert receipt['before']['head'] == 'b34786de5bd9f754de841901d290829eb8bfb784'
    raw = Path(receipt['worktree']) / f'.cache/linux-gate/{label}/run-0001/router-pytest-{leg}.log'
    data = raw.read_bytes()
    report = next(json.loads(line.split(' ', 1)[1]) for line in data.decode('utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT '))
    assert report['complete'] and report['steps'][f'pytest-{leg}']['report']['outcomes'] == {'passed': 11}
    (R / f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
    records.append({'leg': leg, 'passed': 11, 'receipt_sha256': hashlib.sha256(rp.read_bytes()).hexdigest(), 'raw_sha256': hashlib.sha256(data).hexdigest()})
(B / 'ROOT_B347_NATIVE_DELTA_ACCEPTANCE.json').write_text(json.dumps({
    'grade': 'ACTUAL_NATIVE_CHANGED_CONSENT_FILE_A_B_GREEN_CLEAN',
    'head': 'b34786de5bd9f754de841901d290829eb8bfb784', 'legs': records,
    'scope': 'tests/safebox/consent/test_sbx_si7.py',
    'reuse': '3a1513 each bounded native held; changed test subset requalified11 each, no double count',
    'limits': 'actual image/UID/mount/init controls, final carrier/review/gates/deployment and full5/6 still OPEN',
}, indent=2) + '\n', encoding='utf-8')

Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1/status-doc-supplier-v1'
assert Q.is_dir() and Q.resolve().is_relative_to(R.resolve())
Q = Path('\\\\?\\' + str(Q))
pg = json.loads((Q / 'pg/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit'] == 0 and not pg['identity_exact']
assert all(pg['before'][k] == pg['after'][k] for k in pg['before'] if k != 'origin_main')
files = subprocess.check_output(['git', 'diff', '--name-only', pg['before']['origin_main'], pg['after']['origin_main']], cwd=R).decode().splitlines()
assert files == ['docs/HANDOFF.md']
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == pg['after']['head']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W)
for file, digest in pg['after']['canonical_plans'].items():
    assert hashlib.sha256((R / file).read_bytes()).hexdigest() == digest
for file, digest in pg['after']['tools'].items():
    assert hashlib.sha256((R / file).read_bytes()).hexdigest() == digest
(Q / 'ROOT_AUX_PG_QUALIFICATION.json').write_text(json.dumps({
    'grade': 'INDEPENDENT_ROOT_HF_ONLY_AUXILIARY_MOVEMENT_QUALIFIED',
    'head': pg['after']['head'], 'original_false_preserved': True,
    'before_after_source_tools_plans_decisions_equal': True,
    'independently_verified_changed_paths': files, 'current_tools_plans_clean_source_held': True,
    'replay': 'none; underlying static160 GREEN reused',
}, indent=2) + '\n', encoding='utf-8')

p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
old = next(line for line in s.splitlines() if 'STARTONLY ROOT-SI9-B347-DELTA-A' in line)
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
new = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: ROOT-SI9-B347-DELTA-A/B actual11PASS each/CLEAN, canonicalraw/ROOT_B347_NATIVE_DELTA_ACCEPTANCE saved; changed consent subset requalified, retain3a1513each/no doublecount. Both native runs ENDED, c85-si9-b347 freeze RELEASED afterdurablecopy. Actual image/UID/mount/init/release OPEN. STARTONLY ROOT-H1H5-STATUS-130-ARM failedSTATUS+uncollected9paths only on clean1307416f8667c83b1be12df0dc748cb9abf027b6 acceptedTRAIN7exacttest supplier; product/grants/rules unchanged667. PG160 underlyingGREEN originalfalse preserved, Rootindependentlyqualifies originrefmovement docs/HFonly/allotherinputsheld. Prior904PASS+expectedexcluded1/9scoped/19Protection retained, no replay. Onekey6 decode measured; Recon read-only nextbounded syncscope proposal while130 frozen. Root Pricepairedbook externalDATA fixture and boundedallocation-site metadata source working; alloldoracles/4sage held, actualsocketowner UNKNOWN. SYSTEM E11+UID actualnormal/recovery Source controls progressing; finalREADY/default/full5/6/deployOPEN.'
s = s.replace(old, new, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=R, check=True)
subprocess.run(['git', 'commit', '-m', 'Record native SI9 delta passes and qualify remaining hardening inputs'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
print('H1_SOURCE_QUALIFIED', pg['after']['head'])

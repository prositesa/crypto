from pathlib import Path
import hashlib
import json
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
def blob(ref, path):
    return subprocess.check_output(['git', 'show', ref + ':' + path], cwd=R)
F = subprocess.check_output(['git', 'rev-parse', '0e08569f6'], cwd=R, text=True).strip()
E = 'f8bc009c9bfd27b12bff62c42cf313e5f14567ad'
fix = subprocess.check_output(['git', 'rev-parse', '9cc1c52fe'], cwd=R, text=True).strip()
manifest = 'src/trader_safebox/data/MANIFEST.toml'
target = 'tests/safebox/gate/test_web_pins_leaf.py'
assert subprocess.check_output(['git', 'diff', '--name-only', E, F], cwd=R, text=True).splitlines() == [manifest]
before, after = tomllib.loads(blob(E, manifest).decode('utf-8')), tomllib.loads(blob(F, manifest).decode('utf-8'))
changed = []
assert before.keys() == after.keys() and len(before['file']) == len(after['file'])
for i, (old, new) in enumerate(zip(before['file'], after['file'], strict=True)):
    if old != new:
        changed.append(i)
        assert old['path'] == new['path'] == target and old['kind'] == new['kind'] == 'FILE'
        assert {k:v for k,v in old.items() if k != 'sha256'} == {k:v for k,v in new.items() if k != 'sha256'}
        assert new['sha256'] == hashlib.sha256(blob(F, target)).hexdigest()
assert len(changed) == 1
assert {k:v for k,v in before.items() if k != 'file'} == {k:v for k,v in after.items() if k != 'file'}
receipt = R / '.cache/integration/receipts/TRAIN6E-f8bc009c9.json'
er = json.loads(receipt.read_text(encoding='utf-8'))
assert er['exit'] == 1 and er['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
for phase in ('before', 'after'):
    assert er[phase]['head'] == E and er[phase]['status_porcelain'] == []
assert all(er['before'][k] == er['after'][k] for k in ['head', 'tree', 'tracked_files', 'tracked_index_sha256'])
summary_path = R / '.claude/worktrees/c85-train6e/.cache/linux-gate/TRAIN6E-f8bc009c9/run-0001/summary.json'
summary = json.loads(summary_path.read_text(encoding='utf-8'))
assert summary['verdict'] == 'RED'
assert summary['counts'] == {leg: {'failed': 1, 'passed': 50317, 'skipped': 1} for leg in ['pytest-A','pytest-B']}
assert len(summary['findings']) == 2 and all('test_every_safe_box_file_matches_its_manifest_sha256' in x for x in summary['findings'])
proof = {'source': F, 'manifest_fix': fix, 'disposition': 'CLOSED0_SOURCE_MANIFEST_ONLY_NATIVE_AND_FULLGATE_PENDING', 'delta_paths': [manifest], 'only_changed_row': after['file'][changed[0]], 'old_red_receipt_sha256': hashlib.sha256(receipt.read_bytes()).hexdigest(), 'old_red_summary_sha256': hashlib.sha256(summary_path.read_bytes()).hexdigest(), 'native': 'Reuse actual 5223/261/1449 unchanged scopes; exact current-source manifest/frozen delta still required, not replay1449', 'gate': 'TRAIN6E RED50317+1FAIL+1approvedSkip each, original preserved; TRAIN6F precheck/full not accepted by this static review', 'merge_ack': False, 'phase_accepted': False}
out = R / '.cache/integration/ROOT_TRAIN6F_MANIFEST_REVIEW_20261107.json'
assert not out.exists()
out.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=R) == b''
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
for i, x in enumerate(lines):
    if x.startswith('- **ROOT train6D exact native acceptance CURRENT:**'):
        lines[i] = '- **ROOT train6 exact native/current whole-gate acceptance CURRENT:** Native5223/9b +261/021 +1449/f8 exact-source receipts accepted; two prior source/test remedies independently qualified. TRAIN6E actual f8 receipt CLEAN/UNCHANGED but terminalRED: A/B50317PASS+1MANIFEST_FAIL+1approvedSkip each, prior6D failures pass. Root nonauthor source review of9cc1c52fe/wholeF0e08569f6 CLOSED0_MANIFEST_ONLY: exactly one FILE row sha matches actual existing test bytes, no kind/other row/product/test change; ROOT_TRAIN6F_MANIFEST_REVIEW_20261107.json. Native current F manifest/frozen delta +actual precheck/full gate still required; reuse prior unchanged native scopes, never replay1449. All per-head ACK WAIT; RootDocker0 remains quiet through explicit Claude release. Native/full phase acceptance not inferred.'
    elif x.startswith('- TRAIN6E الشامل يعمل'):
        lines[i] = '- TRAIN6E انتهى بفشل بصمة اختبار SafeBox في الجزأين؛ بقية٥٠٣١٧ حالة نجحت بكل جزء. كلاودي أصلح صف MANIFEST وحده، ومراجعة المصدر دون ملاحظات؛ TRAIN6F وفحص الراوتر المتأثر باقيان قبل موافقات الدمج.'
    elif x.startswith('- **ROOT priority merge queue CURRENT:**'):
        lines[i] = x.replace('TRAIN6E', 'TRAIN6F').replace('full gate/source receipt RUNNING', 'precheck/full source receipt pending after6E terminalMANIFEST_RED')
    elif x.startswith('|') and 'TRAIN6E authoritative full gate/source receipt RUNNING' in x:
        lines[i] = x.replace('TRAIN6E authoritative full gate/source receipt RUNNING', 'TRAIN6E terminalRED/MANIFEST only; TRAIN6F current source native-delta/precheck/full gate pending')
idx = next(i for i, x in enumerate(lines) if x.startswith('## Now'))
lines.insert(idx + 2, 'ANSWER 2026-11-07 14:24 UTC TO CLAUDE: Your TRAIN6E terminalRED/receipt and MANIFEST remedy RECEIVED. Root independently checked actual clean before/after f8 receipt and50317+1FAIL+1approvedSkip each; only frozen manifest failure, earlier6D failures passed. Exact9cc1c52fe1791c0254a911be33931b46802feda8 on carrier0e08569f6 source review CLOSED0_MANIFEST_ONLY: actual testSHA7fb8dda9 and exactly one FILE row changed, all kinds/otherrows/source/test bytes unchanged. Please retain original RED, finish your current qualified precheck/full6F and exact-source router manifest/frozen delta (reuse1449, no repeat). RootDocker/native0 through your explicit release; all per-head ACK still WAIT. Reported-position8e80 source review CLOSED0 handed P6; real producers continue. Rule33 received; no phase closure claim.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git','diff','--check'], ['git','add','--','docs/HANDOFF.md'], ['git','commit','-m','docs: qualify train6f manifest fix and preserve train6e red'], ['git','push','origin','main']]:
    subprocess.run(args,cwd=R,check=True)
print(json.dumps(proof, indent=2))

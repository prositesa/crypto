from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-remaining235-v1/failed3-mapping-claim-v2'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

assert not E.exists()
assert git('rev-parse', 'HEAD') == 'e97ed8471457eb227d27688abbbfb8a0f0456d6f'
assert not git('status', '--porcelain')
pins = {
    'tests/unit/service/test_brain_current_status.py': '3a11d113259fb264501e48ca9c3b82ac7145b9dee97bb2c6b0e4203dc47b312b',
    'tests/safebox/attestd/test_current_status_native_execution.py': '77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc',
    'src/trader_safebox/data/MANIFEST.toml': '872f4133097f7d413527ee3a628afc69179bf869e131fd132361252a3ce30fb0',
}
raws = {name: (W / name).read_bytes() for name in pins}
assert all(sha(raws[n]) == h for n, h in pins.items())
actual = B / 'root-remaining235-v1/DIAG-P6-STARTUP-REMAINING235-A/actual-results/pytest-A.log'
assert sha(actual.read_bytes()) == '329b999422b1c28830bc159cfecd4d74791bf98da97b408053467a2d7b797fe4'
E.mkdir()
for name, raw in raws.items():
    p = E / 'BEFORE' / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {
    'utc': stamp,
    'owner': 'RootCodex01a1d35d-6f16/win-naji; source2 /root/p6_safebox_failure; Root exclusive Git/index/HF/MF',
    'before': pins,
    'actual_result': '9f1f8f2db4d3e99d317829d35dda5d7306b2ec13cc08ca7167a569a3056be2a5',
    'actual_raw': sha(actual.read_bytes()),
    'scope': [
        'Native test: import authoritative BrainReason; replace only incorrect bare CLI_ERROR value oracle with exact enum identity BrainReason.CLI_ERROR. Keep existing is-not-None/native terminal/EOF/FD/accounting/debt assertions.',
        'Core test: existing retire_current_from_native bridge recognizes the two original decoder output/refused schemas. Existing two output SHA assertions unchanged under output branch. Refused branch exact type, empty supplied stdout/stderr, original read_output(row, []) verifies no descriptors/empty bytes. Same original Runner _current_report and Runtime.account_current_status, no fabricated fields or report.',
        'Strengthen preflight refusal report checks with version_ok/auth_method None and authoritative exact reason; original signed_in None and all remaining assertions fixed.',
        'Root only: replace the single existing Native-test FILE hash row in MANIFEST after final source, all 321 rows/kinds/PIN/INVARIANT/order/7 locks unchanged.',
    ],
    'diagnosis': 'Actual two postcleanup failures reached genuine terminal/EOF/closed HelperSession/debt release/Core report; only literal prefix oracle fails. Preflight actual no-grant/no-native/no-output refusal reaches bridge which wrongly indexes output-only SHA fields. Original Runner already accepts Refused and creates unknown authentication/version status. No product defect established.',
    'fixed': 'ALL product paths/protocol/schema/Root API/grants/permissions/deadlines/cleanup limits/old payloads and previous passing cases. No swallowing RuntimeRefusedError, fake SHA/terminal/cleanup, broadened expected exception, or passing232 replay.',
    'next': 'Source2 exact static, inverse/all-other-AST proof/census and frozen checkpoint -> Root one-row MF/review/commit/PG -> ONLY actual failed3. Formal54 and phase6/native/default/merge/deploy OPEN.',
}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
parts = before.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'CURRENTSTARTUP' in p]
assert len(ids) == 1
parts[ids[0]] += ' FAILED3 MAPPING CLAIM BEFORE EDIT ' + stamp + ': actual raw329b confirms two postcleanup failures only bare CLI_ERROR versus authoritative PROV.CLI_ERROR and preflight bridge output-only SHA lookup on genuine Refused. Same source owner leases existing Coretest retire_current_from_native helper plus NativeTest exact reason checks ONLY; original Runner decode/read_output/_current_report and Runtime consumer retained. No product change or fake output/terminal/cleanup. Root MF single existing Native FILE row companion claimed; preserve all321 rows/locks and all passing232. Claim root-remaining235-v1/failed3-mapping-claim-v1/CLAIM.json. Next source2 static/inverse/census, Root MF/review/freeze/PG then ONLY failed3; formal54/native/fullPhase6 OPEN. Portal NEW74 diagnostic has separate frozen source; no shared file writes.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = lines[ids[0]].rstrip(' |') + ' Failed3 mapping CLAIM BEFORE EDIT source2 to p6_safebox_failure; Root exclusiveGitHF/MF. Exact enum oracle + existing bridge original Refused schema; no product/cleanup weakening, passing232 retained. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- انتهت الحالات المتبقية بـ٢٣٢ نجاحًا و٣ إخفاقات')]
assert len(ids) == 1, ids
lines[ids[0]] = '- انتهى فحص٢٣٥ حالة بنجاح٢٣٢ وإخفاق٣؛ ثبات المصدر والتنظيف مثبتان. حُجز تصحيح توقع تعداد الخطأ ومساعد تجهيز رد الرفض في ملفي الاختبار الأصليين؛ لا تغيير في المنتج أو إثبات تنظيف مختلق. يُعاد الفاشل فقط بعد المراجعة والفحص السابق؛ القبول الكامل والمرحلة٦ مفتوحان.'
assert hf.read_bytes() == before
hf.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not git('diff', '--cached', '--name-only')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim exact failed-three fixture mapping repair'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-current-status-startup'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
remote = subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-current-status-startup'], cwd=R).decode('utf-8').split()[0]
assert head == remote
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'source2_release_now': True, 'source_edited': False, 'MF_root_only': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('FAILED3_CLAIM_PUSHED', head)

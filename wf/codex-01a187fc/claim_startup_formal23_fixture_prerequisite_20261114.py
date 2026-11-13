from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-startup-formal54-v1/failed23-fixture-claim-v2'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == 'fd8fa8c8a7b98b009e804e16b86bc95cfefa923c'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
actual = B / 'root-startup-formal54-v1/PRE-P6-STARTUP-CURRENT54-A/ROOT_ACTUAL_RESULT.json'
assert sha(actual.read_bytes()) == 'ce905a36de74754fe89ce1159fdadce881ef7f6daa8680927ab6bd28f221c1a4'
q = json.loads(actual.read_text(encoding='utf-8'))
assert q['outcomes'] == {'failed': 23, 'passed': 11764} and q['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
pins = {
    'tests/unit/brain/test_pack_store.py': 'f265c4c237c8d01051dd821490c012c218cc210f75d83c5ea28a1ffaa3b33729',
    'tests/unit/service/test_brain_account_production.py': 'b4bf06d4048e0861e3923879bbc14bc1668503cb190ba0fae2edce3e7ae79ebf',
    'tests/unit/service/test_brain_context_startup_recovery.py': '6810ab6ad606fb2880d574aefb8ea087b149f7048dfebb03993f2595803df59b',
    'tests/unit/service/test_brain_installation_refresh.py': '839fc2f146d921d4c68172cdbd0155e971b989d24d5b7aa264d1bb87660290e1',
}
assert all(sha((W / n).read_bytes()) == h for n, h in pins.items())
mf = tomllib.loads((W / 'src/trader_safebox/data/MANIFEST.toml').read_text(encoding='utf-8'))
assert not set(pins).intersection(row['path'] for row in mf['file'])
assert {f['id'].split('::')[0] for f in q['failures']} == set(pins)
E.mkdir()
for name in pins:
    dest = E / 'BEFORE' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes((W / name).read_bytes())
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; test4 p6_safebox_failure; parentRoot exclusive Git/index/HF', 'base': 'fd8fa8c8a7b98b009e804e16b86bc95cfefa923c', 'source4_before': pins,
    'actual_normal54': sha(actual.read_bytes()), 'failed_count': 23, 'passing11764_preserved': True,
    'diagnosis': 'All23 source paths reach original production_brain641 recover_statuses before intended subject. Original raw files fixture provisions only calls/login; explicit existing status_files(files) adds required native tester-owned status child. Four IR18 cases request raw files despite existing correct alias; other affected callers also omit opt-in status prerequisite. The public status error suppresses the inner error, so no measured FileNotFoundError is fabricated.',
    'exact_scope': ['Production: preserve base files fixture and import existing status_files by canonical name; add usefixtures(status_files) only five failed function scopes.', 'Startup recovery: same canonical existing fixture import and usefixtures only two failed scopes, including original child-process path; no recovery/child business logic changes.', 'Installation refresh: use existing account_context_files complete-status alias ONLY three failed IR18 function scopes, no new shared fixture.', 'Pack store: existing files name is brain_packs module, so avoid recursive fixture alias. Replace only account_context_files import with existing self-contained brain_status_fixture.owned_status_files under SAME alias; original actual-UID/inode/FD/fsync assertions and function bodies preserved.'],
    'fixed': 'ALL production/protocol/status recovery/Root/UID/permission/deadline/status source33/MF321/shared fixture implementations/caller business bodies/old assertion payloads unchanged. No no-op recover, broad expected exception, created fake provenance, nativeRole promotion, shared/autouse expansion or waiver.',
    'verification': 'Exact static4 and byte/AST all-business-body proof, old case census; selectors exact23. Constructor cuts reader/publisher and pack True earlierPASS excluded via tightly qualified literal source/ID adapter; no passing11764 replay. MF includes none of these four, so no MF rewrite authorized.',
    'next': 'Author4 frozencheckpoint thenHOLD ->Root independentreview/commit/neworiginalPG ->ONLYactualfailed23; originalnormal54 staysRED23/11764 even if diagnostic23PASS; fullphase/currentwholegate/native/default/release/merge stillOPEN. Normal64 STOP until sharedfailuredisposition+inputqualification.'}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'CURRENTSTARTUP' in p]
assert len(ids) == 1
parts[ids[0]] += ' FAILED23 FIXTURE PREREQUISITE CLAIM BEFOREEDIT ' + stamp + ': existingraw fixtureonlycalls/login, genuinefactorynowrequiresSTATUSrecovery; all23 reachthatsetup beforetarget. No measuredinnerFileNotFoundError claimed (fromNone). Sameowner source4callerbindings ONLY production5fn/recovery2fn explicitexistingstatus_files; IR18existingcompletealias3fn marks; Packexistingowned_status_files alias avoids filesmodule collision. Alloldbusinessbody/payload/assertions/sharedfixtures/source33/MF321 fixed, no product/UID/recovery/deadline/exception weakening. Fourbeforepins/root-startup-formal54-v1/failed23-fixture-claim-v1; none inMF321. Nextstatic4/inverse/census/freeze/Rootreview/newPG ->exact23only excludingpassedconstructor2+PackTrue. Originalnormal54 stays23FAIL11764PASS/CLEANce905/source8fb, no freshwholeGREEN fromfocusedrepair. Latestoriginalsync7331exit1LOCK_HELD/e03c935c/ignoredmirrorUNCONFIRMED. ParentCurrentGitHF/indexexclusive, source4lease afterpush; HTTP195same5repairseparateW active, Portalnormal64STOP.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = lines[ids[0]].rstrip(' |') + ' Source4callerfixtureCLAIM BEFOREEDIT opt-inexistingSTATUSprerequisite only, allproduct/sharedfixtures/MFfixed. Exact23onlynext, excludeearlier3PASS/no11764replay; originalwhole54REDpreserved. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظت النتيجة غير الناجحة للنطاق المتأثر الكامل في الجزءA')]
assert len(ids) == 1, ids
lines[ids[0]] = '- انتهى النطاق المتأثر بـ١١٧٦٤ نجاحًا و٢٣ إخفاقًا عند تجهيز استعادةSTATUS؛ حُجز استكمال متطلب المجلد الموجود في أربع ملفات اختبار فقط، دون تغيير المنتج أو شروط الاستعادة. تُحفظ كل النتائج ويعاد الفاشل وحده بعد التحقق؛ البوابة الأصلية والمرحلة٦ باقيتان غير مقبولتين.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim complete STATUS fixture prerequisites for actual failed callers'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-current-status-startup'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-current-status-startup'], cwd=R).decode().split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'source4_release_now': True, 'source_edited': False, 'MF_change_authorized': False, 'passing11764_not_replayed': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('STARTUP_FAILED23_FIXTURE_CLAIM_PUSHED', head)

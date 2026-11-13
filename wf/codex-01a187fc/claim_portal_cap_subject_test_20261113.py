from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/remaining74-v1/failed-cap1-claim-v2'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == '986bdb4d0124cc65d91a3437710f713f1bdc6590'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
name = 'tests/unit/brain/test_adminwire.py'
raw = (W / name).read_bytes()
assert sha(raw) == 'ff01a680543643740692429ed0966cd1dfb7242e42884330471bdaedea3993a3'
actual = B / 'portal-runtime-next-v1/remaining74-v1/DIAG-P6-PORTAL-REMAINING74-A/actual-results/pytest-A.log'
assert sha(actual.read_bytes()) == '1dac028984598c591f2518e287d0ff444ecbdb7448cac54d7bdc2d5faed15b7e'
E.mkdir()
(E / 'BEFORE.py').write_bytes(raw)
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {
    'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; source1 /root/p6_safebox_failure; Root exclusive Git/index/HF',
    'file': name, 'before': sha(raw),
    'function': 'test_private_projection_envelope_cap_refuses_instead_of_truncating_rows',
    'original_actual': 'NEW74=73PASS1FAIL/CLEAN ROOT95c6e7f3/raw1dac0289, capsubject UNQUALIFIED from sanitized exception alone',
    'diagnosis': 'Original _encode catches ValueError including WireError from _private_pack and rethrows exact invalid message. This public sanitization is unchanged. Prove actual valid-schema oversized subject and original cap separately instead of only changing regex.',
    'scope': 'ONE existing test function only, imports already available; keep original128rows/three4096strings/message. SAME original freshfield dictionary and aw._REPLY.validate_python(strict=True), assert exactnative type and equality. Actual canonical_bytes(model_dump json warnings error) len>MAX_FRAME_BYTES. Strict original aw._private_pack(validated) raises ^frame size refused$. Separately original public aw.encode_reply(message) raises ^invalid message$. Original rows tuple and length128 unchanged after both refusals.',
    'fixed': 'All original production source8/legacy37/other73 tests/functions/imports/payloads/casecount/codec ABI/limits/Source9review634590 reused; no broad raises or oracle relaxation/product message change.',
    'next': 'source1 exact Ruff/format/strictMypy/inverse allotherbytes/census/checkpoint ->Rootsource review/commit -> ordinaryjoin Current3 fixture/MF source8fb + explicitinputqualification ->newPG ->ONLY failedcap1; normal64 only after this and upstream3 qualification.',
}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALCOREIPC' in p]
assert len(ids) == 1
parts[ids[0]] += ' CAP1 CLAIM BEFORE EDIT ' + stamp + ': source1 sameNativeauthor ONLY existing test_adminwire capfunction, original128rows/3x4096message held. Original public _encode sanitizes ValueError/WireError to invalid message. Strengthen test with SAME actual strictadapter validation/exactnative/equality/canonicalbytes oversized, strict original inner _private_pack frame size refused then exact public invalid message, allrows128unchanged. No production/ABI/limits/broadexception change; other73/old37PASS held. Source9 C0634590 remains source-only priorpins, delta1 review/actualpending. RootGitHF/index exclusive; source1lease afterclaimpush, HTTP5separateW. NEXT static/inverse/checkpoint/Rootreview+commit, ordinaryupstream3fixed8fbjoin/inputqualification/freshPG thenONLYcap1; normal64/native/default/full6OPEN.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 private portal Core IPC consumer |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = lines[ids[0]].rstrip(' |') + ' Cap1claimBEFOREEDIT source1nativeauthor exactsubject/innercap/publicsanitization+rows128; no product/limit change,73passesheld. RootGitHF; static/review/join8fb/PG/failed1 next. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- انتهت حالات البوابة الجديدة بـ٧٣ نجاحًا')]
assert len(ids) == 1, ids
lines[ids[0]] = '- نجح٧٣ من اختبارات البوابة الجديدة وفشل اختبار نص رفض الحجم. حُجزت تقويته ليثبت صلاحية الرسالة وتجاوز الحجم ورفض الحاجز الأصلي ونص الرفض الخارجي وبقاء الصفوف دون اقتطاع؛ لا تغيير للمنتج أو إعادة للناجح. الربط والقبول الكامل باقِيان.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim exact portal cap subject and sanitized refusal test'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-core-ipc'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-core-ipc'], cwd=R).decode().split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'source_edited': False, 'source1_release_now': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_CAP_SUBJECT_CLAIM_PUSHED', head)

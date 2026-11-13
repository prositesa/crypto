from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
C = B / 'portal-runtime-next-v1/remaining74-v1/failed-cap1-repair-v1'
E = B / 'portal-runtime-next-v1/remaining74-v1/failed-cap1-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
cp = (C / 'CHECKPOINT.json').read_bytes()
assert sha(cp) == '857fe36a27b93ab757b162d30e03b415b70002168186e2f68963263c15ab12ec'
q = json.loads(cp)
assert sha((C / 'PROOF.json').read_bytes()) == q['proof_sha256']
assert sha((C / 'static-002/RESULT.json').read_bytes()) == q['static_sha256']
name = 'tests/unit/brain/test_adminwire.py'
old = (B / 'portal-runtime-next-v1/remaining74-v1/failed-cap1-claim-v2/BEFORE.py').read_bytes()
new = (W / name).read_bytes()
assert sha(old) == q['sources'][name]['before_sha256'] and sha(new) == q['sources'][name]['sha256']
fn = q['selector'].split('::')[1]
a, b = ast.parse(old.decode('utf-8')), ast.parse(new.decode('utf-8'))
get = lambda t: next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == fn)
aa, bb = get(a), get(b)
dump = lambda n: ast.dump(n, include_attributes=False)
assert [dump(n) for n in aa.body[:3]] == [dump(n) for n in bb.body[:3]]
assert dump(aa.body[3].body[0]) == dump(bb.body[-3].body[0])
a.body.remove(aa)
b.body.remove(bb)
assert dump(a) == dump(b)
prefix = old.decode('utf-8').split('def ' + fn, 1)[0]
assert new.decode('utf-8').split('def ' + fn, 1)[0] == prefix
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {'utc': stamp, 'reviewer': 'Root independent of source1 author', 'status': 'SOURCE_ONLY_C0_STRICT_CAP_SUBJECT_AND_PUBLIC_SANITIZATION', 'checkpoint': sha(cp), 'before': sha(old), 'after': sha(new), 'checks': ['all other definitions/imports/outside-function bytes/AST exact', 'original three setup statements/128rows/three4096strings/message exact', 'actual original strictadapter validation and canonical oversized bytes before original direct cap call', 'strict original inner frame size refused and separate exact public invalid message, afterchecks all128rows retained', 'original product8 and legacy ABI/limits fixed; static1 PASS9fa259 and old16functions58cases held'], 'prior_source9_C0': '634590cd8ee821ccdeef0a650200624d1f8ffc925ae0c98e063ee70b8b8e62e6', 'prior_actual': 'NEW74=73PASS1FAIL/CLEAN95c6, healthy1 separatelyd38c; not relabeled', 'runtime': 'cap1UNRUN; no normal/native/fullPhase6 acceptance'}
rp = B / 'portal-runtime-next-v1/integrated-review-v1/DELTA_CAP_SUBJECT_REVIEW.json'
assert not rp.exists()
rp.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8', newline='\n')
rsha = sha(rp.read_bytes())
lp = W / 'docs/spec/mistakes-ledger.md'
lo = lp.read_bytes()
heading = '### 2026-11-13 Codex / Phase6: envelope-cap test expected an internal message at a public boundary'
assert heading not in lo.decode('utf-8')
entry = ('\n\n' + heading + '\n\nActual PortalNEW74 ROOT95c6/raw1dac ended73PASS1FAIL/CLEAN onH45c3; prior healthy1 remains a separate PASS. The sole failure expected frame size through public encode_reply, while original _encode catches ValueError (including WireError) and emits fixed invalid message. That sanitized message alone cannot prove the size guard was reached.\n\nBefore-edit claim0422bc48 permits only the existing cap test. Source23e3 retains128rows/three4096strings/message, validates the SAME original freshfields with strict original _REPLY, checks exact native type/equality and actual canonical payload>MAX_FRAME_BYTES, asserts strict direct original _private_pack frame size refused, then exact public invalid message, and verifies all128 original rows remain. Original source8/limits/old37 and all other tests are unchanged; source-only Root review' + rsha + ', exact static1 PASS9fa259/16functions58cases. Static001 raw-string lint refusals2 retained; adding raw prefixes changes no literal AST. Claim-v1 HF selector safely refused another task Arabic bullet before tracked writes; v2 uses exact Portal prefix. Prior73PASS retained/no replay, cap1runtime pending after Current8fb fixture/MF ordinary join and freshPG; normal affected/native/default/merge/deploy/full6 OPEN.\n')
assert lp.read_bytes() == lo
lp.write_text(lo.decode('utf-8').rstrip() + entry, encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALCOREIPC' in p]
assert len(ids) == 1
parts[ids[0]] += ' CAP1SOURCE23e3 FROZEN857fe36/static1PASS9fa259/proof8b2d/RootSOURCE_C0' + rsha + ' PRESERVED: one existing test strengthens original strictschema/exactnative/equality/oversized canonicalpayload/directinnercap/exactpublicsanitization/all128rows, no product/limit/oracle weakening; all other bytes/AST/16fn58cases fixed. Prior73PASS+healthy1held, original74 stays73P1F notfreshGREEN. NEXT ordinaryjoin Current8fb fixedfixture2/MF, explicit input+source9 qualification/newPG thenONLYcap1. Normalaffected/native/default/HTTPS/SSE/VERSION/release/full6 OPEN; HTTP5separate195WIP, source1HOLD/RootGitHF.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 private portal Core IPC consumer |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / author9HOLD +RootGitHF / win-naji; Draft194 | NEW74actual73PASS1FAIL/CLEAN95c6/healthy1d38c separate. Cap1source23e3/static9fa259/RootC0' + rsha[:8] + ' PRESERVED; other73/old37/product8 held. NEXT ordinaryCurrent8fbjoin/inputqualification/newPG/failedcap1ONLY. Normalaffected/native/default/HTTPHTTPS-SSE/VERSION/release/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- نجح٧٣ من اختبارات البوابة الجديدة')]
assert len(ids) == 1
lines[ids[0]] = '- اجتاز اختبار حد الحجم المقوّى الفحوص الثابتة ومراجعة المصدر مع بقاء المنتج والحدود والصفوف الأصلية كما هي. التالي ضم مدخلات الإقلاع المصححة وفحصه الفعلي وحده؛٧٣ نجاحًا محفوظة والقبول الكامل باقٍ.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
names = [name, 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md']
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
assert set(subprocess.check_output(['git', 'diff', '--name-only'], cwd=W).decode().splitlines()) == set(names)
subprocess.run(['git', 'add', '--', *names], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(names)
subprocess.run(['git', 'commit', '-m', 'test(p6): prove oversized portal cap before public refusal sanitization'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-core-ipc'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-core-ipc'], cwd=R).decode().split()[0] == head
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'source': sha(new), 'Root_review': rsha, 'runtime_UNRUN': True, 'next': 'ordinaryjoinCurrent8fb/inputqualification/newPG/cap1ONLY'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_CAP_SUBJECT_PRESERVED', head, rsha)

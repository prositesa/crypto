from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
H = B / 'portal-http-runtime-next-v1'
E = H / 'remaining73-terminal-record-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
actual = H / 'remaining51-architecture22-preparation-v1/DIAG-P6-HTTP-REMAINING73-A/ROOT_ACTUAL_RESULT.json'
assert sha(actual.read_bytes()) == 'b01591951e9ed6417ad09424f00fa9321c154e9ddd90f47925d37500a64c47c6'
pr = json.loads((H / 'role-data-fixture-preservation-v1/RESULT.json').read_bytes())
assert all(sha((W / n).read_bytes()) == pin for n, pin in pr['source7'].items())

def git(*args, cwd=W):
    return subprocess.check_output(['git', *args], cwd=cwd).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == 'cf098cba2fdf7294d1f9d0cbaf1ea7e8c0861183'
assert not git('status', '--porcelain')
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
lines = text.replace('\r\n', '\n').splitlines()
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
ids = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 actual repaired firsthealthy1 PASS1/CLEAN' in line]
assert len(ids) == 1
current = (
    f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 first new/affected HTTP52+architecture22 '
    'covered by TWO source-identical diagnostic receipts: repairedhealthy1 PASS1/CLEANcf1ff and first uncollected '
    'PASS73/CLEANb01591951e9ed6417ad09424f00fa9321c154e9ddd90f47925d37500a64c47c6 '
    '(HTTP51+architecture22, pytest38.93s/step40.9s/no skips/deselection). Both on0e5f8f011fe9b928d407eece3c63c8229194c742/'
    'T162ea0da5a208a85695d59c3875e4d3de800d389/all2542 RAW+Git/index metadata exact. Healthy1 excluded from73; '
    'no freshaggregate74 receipt or positive-ID list invented. Original firsthealthy1 RED865ace retained. '
    'FixtureCPadd177/source205bfe/static84a2/independent source deltaC0 and current defaultPG66GREEN9a802 '
    'preserved; all52 business bodies/parameters/payloads and production6/architecture2 unchanged. '
    'Explicit TESTONLY adapted ROLE DATA, NO pristine production source-closure/native UID1001/1002/1003 credit. '
    'NEXT readiness/input qualification against current main/dependencies BEFORE expensive original NORMAL66; '
    'readiness moving-main refusal preserved, no scope/base/diagnostic override or automatic merge. '
    'Source7HOLD/Root Git/index/HF, Draft195 open/noautoMerge. Portal0ab separate originalNORMAL64 A andB '
    'each12536PASS/CLEAN, two receipts6b5b/0aa705, all2539 exact, recorded94e6/cleanreleasedtoRoot; '
    'not this HTTP source gate or fullphase acceptance. Native cohort/defaultIMAGE/TLS/provision/errorlogger '
    'redaction/SSE/Arabicassets/owned early L12-B11 consumers/VERSION/authoritative gates/integrated '
    'acceptance/verifiedmerge/release/deploy/full6 OPEN. Version29 active separate source task; no installedreader8 '
    'claim. Real signins/Kimi/captures/canaries/probes BLOCKEDP7P8. Original sync20616 terminal0/up2855/'
    'down0/conflicts0/refused18448localdeletions/skipped57833; no deletion waiver or complete mirror credit. '
    'New original sync51615 started after VERSION claim, terminal pending. Source/docs ordinary pushed. '
    'No P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy.'
)
lines[ids[0]] = current
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source7HOLD +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | TWO actual receipts on0e5f/all2542exact: firsthealthy1 PASS1cf1ff +uncollectedPASS73b015 (HTTP51/arch22), CLEAN/no skip or deselect; no synthetic74run. OriginalRED865ace retained. AdaptedROLE DATA only/no native/pristineclosure credit. NEXT currentmain/dependency qualification then NORMAL66; native/default/SSE/assets/VERSION/gates/release/full6 OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- نجحت حالة المتصفح الفاشلة بعد تصحيح تجهيزها،')]
assert len(ids) == 1
summary = '- نجحت حالاتHTTP الـ٥٢ وضوابط المعمارية٢٢ عبر إيصالين منفصلين للحالة المصححة وبقية٧٣ حالة، مع حفظ الإخفاق الأصلي وثبات المصدر. التالي تأهيل مدخلاتmain الحالية قبل الفحص الأوسع؛ لم تُقبل الأدوار الحقيقية أو المرحلة٦ من تجهيزDATA.'
lines[ids[0]] = summary
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HTTP_HANDOFF.md').write_bytes(raw)
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record HTTP and architecture coverage from separate clean receipts'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
body = (
    'Connect the existing device-pairing route and one read-only provider GET to the original DeviceCustody, PortalSecurity and native Core client through an owned ASGI application. Keep mandatory `core_path` DATA, original current-cookie/CSRF checks, bounded errors/security headers and request/cleanup ownership. No listener, default TLS service, HTML/SSE or other management route is enabled.\n\n'
    'Source review is closed for the frozen product batch and finite framework import guards. The ordinary-UID ASGI fixture explicitly adapts one known role DATA expectation while preserving original functions/code/other bindings; it does not qualify production UID1001/1002/1003 or pristine source closure.\n\n'
    'Validation: current original preGate is GREEN on all2542 inputs/66 affected paths. Repaired first healthy case passed in one clean receipt; a second clean receipt passed the previously uncollected51 HTTP cases and22 architecture controls. Original failure is preserved. Both receipts use source `0e5f8f011fe9b928d407eece3c63c8229194c742`; they are not an authoritative whole-gate result.\n\n'
    'Draft: qualify current main/dependency changes before original affected-scope Linux gates, then native cohort and required integrated acceptance. Default/provision/TLS, official error-log traceback/cause redaction, early portal consumers/assets/SSE, verified integration/release/deployment and fullPhase6 acceptance remain open. Real account operations stay deferred by SIGNIN-AT-P7-P8-ACCEPTANCE.\n'
)
bodypath = E / 'DRAFT_PR_BODY.md'
bodypath.write_text(body, encoding='utf-8', newline='\n')
subprocess.run(['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'edit', '195', '--repo', 'prositesa/crypto', '--body-file', str(bodypath)], cwd=R, check=True)
# Canonical coordination: fresh read after the branch record, only our owned pointers/rows/summary.
assert git('branch', '--show-current', cwd=R) == 'main' and not git('status', '--porcelain', cwd=R)
main0 = git('rev-parse', 'HEAD', cwd=R)
mp = R / 'docs/HANDOFF.md'
mr = mp.read_bytes()
mt = mr.decode('utf-8')
mnl = '\r\n' if '\r\n' in mt else '\n'
ml = mt.replace('\r\n', '\n').splitlines()
ids = [i for i, line in enumerate(ml) if line.startswith('ANSWER ') and 'PORTALHTTPRUNTIME POINTER' in line]
assert len(ids) == 1
ml[ids[0]] = current.replace('PORTALHTTPRUNTIME Draft195', 'PORTALHTTPRUNTIME POINTER Draft195', 1) + ' Branch terminalHF ' + head + '.'
ids = [i for i, line in enumerate(ml) if line.startswith('| P6 actual browser HTTP pairing and private read |')]
assert len(ids) == 1
ml[ids[0]] = lines[next(i for i, line in enumerate(lines) if line.startswith(prefix))]
ids = [i for i, line in enumerate(ml) if line.startswith('ANSWER ') and 'PORTALCOREIPC POINTER' in line]
assert len(ids) == 1
ml[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC POINTER; sameRoot01a1d35d/win-naji, Draft194. BOTH original NORMAL64 legs actualGREEN12536PASS/CLEAN each onSAME0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120/Td38274903e44b1be4c5f08519b595139ab7d41e0/all2539exact. A6b5b311a/2827.9s, B0aa7052b12d192011c617fab5b4535a24a5021e8e4e7413bb33a43c2032c794f/2908.3s/no skips/deselection. Joint source-bound metadata4040fa84 is not a synthetic combined gate receipt. Terminal HF94e6bcb54421a9e720f9e3d3863fec1cd3ecb44e pushed/remoteverified, PortalW clean explicitlyreleased toRoot; source9HOLD. Current37 and review/pin inputs preserved, original54REDce905 retained. NEXT actual193/194 merge-readiness and currentmain/dependency source qualification, not automatic merge or native/fullphase claim. Native/default/cohort/TLS/SSE/early consumers/VERSION/requiredgates/review/verifiedmerge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8.'
ids = [i for i, line in enumerate(ml) if line.startswith('| P6 private portal Core IPC consumer |')]
assert len(ids) == 1
ml[ids[0]] = '| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / source9HOLD +RootGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | BOTH NORMAL64 A/B each12536PASS/CLEAN on0ab/all2539exact, receipts6b5b/0aa705. HF94e6 pushed/cleanreleased. NEXT currentmain/dependency and193/194 readiness qualification; native/default/release/full6 OPEN. |'
ids = [i for i, line in enumerate(ml) if line.startswith('ANSWER ') and 'VERSIONDURABLE27 CLAIM' in line]
assert len(ids) == 1
ml[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: VERSIONDURABLE29 CLAIM ACTIVE; RootCodex01a1d35d-6f16/win-naji +transport/source29/native-child disjoint6 oncodex/p6-version-durable-status, samebase0ab/2539. Initial mainf58/task4b30 and originalsync51615 invoked before source. Exact extension29(scope-extension29-v1/CLAIM.json) taskclaim457b69 pushed BEFORE protocol/rootnegative edits. 27base scope1eb10 +StatusBindingV2 purpose predicate and one formerly-valid negative row; MF322 adds protocol SHA to original accountSHA+one new test row, all other rows/locks/pins/policy fixed. Source models2 compile-only WIP, actual native history/factory/consume-before-admit implementation active; no static/runtime/sourceC0/completion credit yet. Author owns onlytask source29/Git/HF; no otherW/main/Rootgrant/native authority. One original SAME-owner native history +Journal fsync beforeadmit/firstsend, qualified originaltransition3refs and deny-only replay/orphan; Root16/CheckV2/identity20/UID/argv limits fixed. Reader8/pair27 is UNSHIPPED source proposal; native cohort/installer/rollback release STOP and actualcanary consumer debt remain. Existing local VERSION observer/nativeRoot debt separate. CurrentHTTP two receipts1+73 passed on0e5f/adaptedDATA only, PortalA/B12536 eachpassed on0ab; currentmain/dependency qualification before expensive gates. RealaccountsBLOCKEDP7P8; full6OPEN. Originalsync20616 terminal0 with2855up/57833skipped/18448deletionrefused means PARTIAL, noallowdeletions; new51615pending. Source/docs ordinarypushed; no P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy.'
ids = [i for i, line in enumerate(ml) if line.startswith('| P6 productive VERSION observation and durable admission |')]
assert len(ids) == 1
ml[ids[0]] = '| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport source29 +nativechild6/ownTaskGitHF / win-naji; codex/p6-version-durable-status | ACTIVE SOURCE WIP, claim457b69/04f1d84/scope1eb10+explicit extension29. Models2 compile-only, history/factory/durable beforeadmit implementation underway; static/runtime/IR/gates UNRUN. Native reader8 cohort/installer/rollback/canary OPEN, no Root field/UID/policy relaxation; full6 OPEN. |'
me = ml.index('## Now (current entries only)')
ids = [i for i, line in enumerate(ml[:me]) if line.startswith('- نجحت الرجلA لربط البوابة في١٢٥٣٦ اختبارًا،')]
assert len(ids) == 1
ml[ids[0]] = '- نجح فحص ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء. ونجحت حالاتHTTP الـ٥٢ وضوابط المعمارية٢٢ عبر إيصالين منفصلين، مع حفظ الإخفاقات الأصلية. يجري تنفيذ منتج تاريخ التثبيت وحفظ استهلاكVERSION قبل الإرسال؛ القبول على الراوتر وبقية متطلبات٦ باقية.'
assert mp.read_bytes() == mr and git('rev-parse', 'HEAD', cwd=R) == main0
assert not git('diff', '--cached', '--name-only', cwd=R)
(E / 'BEFORE_MAIN_HANDOFF.md').write_bytes(mr)
mp.write_bytes((mnl.join(ml) + mnl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only', cwd=R) == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record source-specific passes and active VERSION scope29'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
mainhead = git('rev-parse', 'HEAD', cwd=R)
assert git('ls-remote', 'origin', 'refs/heads/main', cwd=R).split()[0] == mainhead
(E / 'RESULT.json').write_text(json.dumps({'http_record_head': head, 'main_record_head': mainhead, 'source_head': pr['head'], 'remaining73_PASS_CLEAN': sha(actual.read_bytes()), 'healthy1_separate_receipt': 'cf1ff1389bea235a56633c446b29d39c72dde217e0e5f38b1f6b087e151ad2c4', 'synthetic_aggregate_receipt': False, 'VERSION29_ACTIVE_UNRUN': True, 'phase6_OPEN': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP73_PORTAL_AB_VERSION29_CURRENT_RECORDED', head, mainhead)

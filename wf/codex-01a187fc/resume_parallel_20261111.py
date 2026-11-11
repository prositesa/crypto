from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/actual-original-api-transfer-v1'
raw = Path('\\\\?\\' + str(N / 'OUTER_RESULT.json')).read_bytes()
result = json.loads(raw)
assert result['exit'] == 1 and result['exception_type'] == 'LockBusyError'
assert result['public_source_candidate_default_before_after_held']
digest = hashlib.sha256(raw).hexdigest()
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} ROOT CONTINUATION AND PARALLEL OWNERS: Actual same-hold transfer69950 TERMINAL1 LockBusyError/{digest} at22:11:40Z before acquisition/NoOp/deploy; exact075b attempt consumed, no files copied and no retry/override. Exclusive copy reservation CLOSED. Root owns P6 mutex repair and qualified native dispatch; .3 reserved next for FIRST HTTP e872 new2 baseline then P6 parentd1 native10 serially, no transfer overlap. Prior UID and E11 agents errored due unavailable model/client compatibility, not active progress. SAME quality branch clean5eb715a6 (claim only above3bd) now p5_nested_resume source owner: RELEASE exact prior f472/ff5d nested OwnedSession+OwnedSeries lease, same files and strict fences; claim on branch before edits, no author tests/SSH. p6_parent_archive owns terminal formal10 archive/count audit only, no source edits or test replay. Source/static work can proceed in parallel. Root sole main HANDOFF writer; no external Claude polling. Both5/6 OPEN; final train/review/merge/release/deploy/acceptance remain.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
# Replace stale current claims in place; the exact prior releases remain in Git history.
for line in list(text.splitlines()):
    if line.startswith('ANSWER 2026-11-10 22:06 UTC RELEASED UID P5 NESTED COPY:'):
        text = text.replace(line, line.replace('RELEASED UID P5 NESTED COPY:', 'SOURCE LEASE retained by p5_nested_resume:').replace('Root .3copy69950stillINFLIGHT/exclusive; no SSH/native byauthors.', 'Transfer69950 terminal LockBusyError; no SSH/native by source authors.'), 1)
    if line.startswith('ANSWER 2026-11-10 21:58 UTC ROOT P6 FILE-ONLY SAME-HOLD RELEASE:'):
        text = text.replace(line, f'ANSWER {stamp} ROOT P6 FILE-ONLY RESULT: Exact075b same-hold attempt TERMINAL LockBusyError/{digest}; source/candidate/default held; no acquisition/NoOp/transfer. Attempt consumed, no retry or override. Prior Source reviews3024457f/a5a3847b remain source-only; actual post-original-IDjoin still UNRUN. Actual elapsed lock bound/fair access unresolved. No Role/RSC/start/phase acceptance.', 1)
def row(prefix, replacement):
    global text
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1, (prefix, len(rows))
    text = text.replace(rows[0], replacement, 1)
row('| Phase 5 full closure |', '| Phase 5 full closure | Root runtime / p5_nested_resume source / win-naji | OPEN. Product3bd native126PASS7a9f; financial1F1E6432 before readiness. Same clean5eb claim resumed after UID tool error: exact Session/Series nested duplicate repair, original strict constructors and independent copies retained. HTTPe872 PG0/new2 first baseline released serially before P6 parent10. Durable result/recovery/default/additions/currentaffected/finaltrain/review/merge/deploy/acceptance OPEN. |')
row('| P5 current PAPER consumer integration |', '| P5 current PAPER consumer integration | p5_nested_resume source / Root review and native / win-naji | Current3bd controls126PASS; original financial6432 still1FAIL1ERROR before P4/PRIMARY/fill. Current5eb claim-only successor clean; resume exact f472 nested Session/Series within-one-copy duplication repair, preserve strict constructors/validation/independent Store copies/old126. Source/static/freeze first, then Root current checks and one changed original financial target. No performance or closure claim. |')
row('| P6 connection-worker parent death kernel controls |', '| P6 connection-worker parent death kernel controls | p6_parent_archive evidence / Root qualification / win-naji; PR172DRAFT | Currentd1b51a108 source600/RootSAMEIR2d0224dd, defaultPG0/2488public/oneaffectedpath. FIRST formal x86 whole affected10 terminal10PASS4.7s/CLEAN; actual archive and snapshot2489-vs2488 metadata audit in progress. Native10 UNRUN queued after HTTP2; no transfer overlap. Old0b1a/PG17bRED retained. Fullproc-loss/providers/outertimeout/roles/finaltrain/whole6 OPEN. |')
row('| P6 sync/deploy mutex lifecycle |', f'| P6 sync/deploy mutex lifecycle | Root repair and operation owner / win-naji | Exact275b-source276b ACK075b single original API attempt terminal LockBusyError/{digest}; no acquisition/NoOp/file copy, reservation closed. Three consumed attempts preserved; no unchanged retry, break-lock or PID control. Original elapsed-wait/fair-turn defect remains; Root diagnoses measured owner and fixes in same scoped producer before another governed attempt. Post-original-IDjoin still required; tar metadata only, no Role/RSC/start ACK/full6. |')
row('| P6 Route B rendered RouterOS kit and closed driver protocol |', '| P6 Route B rendered RouterOS kit and closed driver protocol | Root dedicated6 operation / win-naji | Three SINGLE governed file attempts terminal LockBusyError before acquisition/remote effects; latest original-API attempt result retained. No files copied; original two empty dirs9c9c retained, actual current identities must be rechecked under future hold. No automatic retry/override/adopt. Qualified PR170 formal1894/native30 preserved. Actual transfer/post-IDjoin/targetHC U1/RootRoles/RSC/start/lifecycle/finaltrain/release/whole6 OPEN; user U0/logbackup4096 done. |')
row('| P6 governed SI9 test fixture deploy manifest |', '| P6 governed SI9 test fixture deploy manifest | Root qualification / win-naji; DRAFT PR170 | Current6e9e/defaultPG0/SAMEreviewclosed/full4affectedA1894PASS1f150e8c plus FIRST new30nativePASS012c221d/CLEAN/removed. No repeat. Fixture-tool qualification only; original failures/interrupted whole gate retained. Actual transfer blocked by mutex, finaltrain/review/merge/Root roles/release/whole6 OPEN. |')
old = '- نجحت حالتا الضوابط المصححتان على الراوتر، لكن اختبار التداول الكامل بقي فاشلًا قبل الجاهزية مع خطأ تنظيف اتصالات؛ حفظت النتيجة والمصدر والتنظيف الخارجي. تحديد السبب وإصلاحه والأمر المقبول وحفظ النتيجة والاستعادة والتشغيل الافتراضي والقبول ما زالت باقية.'
assert old in text
text = text.replace(old, '- نجحت ضوابط إصلاح٥ الـ١٢٦ على الراوتر، لكن اختبار التداول الكامل ما زال يفشل قبل الجاهزية. استؤنف إصلاح النسخ المتكرر وفحص تنظيف الاتصالات. وفي٦ نجحت اختبارات تنظيف العمليات العشرة على Linux؛ محاولة نقل الملفين توقفت عند قفل المزامنة ولم تنسخ شيئًا. الفحص الأصلي للراوتر وإصلاح عائق النقل ثم التشغيل والقبول ما زالت باقية.', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: resume phase5 repair and record blocked phase6 transfer')
git('push', 'origin', 'main')
print(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'transfer_result_sha256': digest}))

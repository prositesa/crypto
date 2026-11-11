from pathlib import Path
from datetime import datetime, timezone
import hashlib
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/worker-parent-death-current-input-v1/source-current-v1/outer-runner-remedy-v1/DIAG-P6-PARENTD1B-ARM-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(Path('\\\\?\\' + str(N)).read_bytes()).hexdigest() == '5a445ac9c24d6a77aa61b12804c3b68569bc2fb45d0d311ae6e152338eb2195d'
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} ROOT P6 NATIVE TERMINAL: FIRST d1b parent10 native actual10PASS/7.9s/CLEAN/complete+removed/5a445ac9c24d6a77aa61b12804c3b68569bc2fb45d0d311ae6e152338eb2195d, all2488publicRAW+Git metadata held/courier2488/refused0, no stale sweep. Prior fullactualaffectedx8610/59e6 and currentPGa385+sourceIR2d0224dd retained; no repeat. Bounded parent controls verified, NOT whole6/finalnativegate acceptance. exec90134 closed, .3 free/no transport reservation. Latest normal sync73167 terminal LOCK_HELD/no override, currentignoredmirrorUNCONFIRMED. Root HTTP maintenance proposal19a3ae1e prepared exactAnyIO4.15.1→4.16.0/c66ae purewheel/6existinglocks, unrelatedversionsheld/3daycooldownheld; async human approval PENDING perpyproject7/SECURITY348, no download/install/adoption. Nested P5 source and P6 elapsed-lock source continue independently; no user router command pending.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
for line in text.splitlines():
    if line.startswith('| P6 connection-worker parent death kernel controls |'):
        text = text.replace(line, '| P6 connection-worker parent death kernel controls | Root qualification complete for bounded controls / win-naji; PR172DRAFT | Currentd1b source600/IR2d0224dd/defaultPG0/fullaffectedx86 actual10PASS4.7s/59e6 plus FIRSTnative10PASS7.9s/5a445ac9/CLEAN/complete+removed/all2488sourceheld. Native diagnostic is bounded evidence, final native whole gate still required. Old0b/PG17bRED retained; current snapshotcount2489 vs2488 explained only by current .git metadata, not historicalinventory. Fullproc-loss/providers/outertimeout/roles/finaltrain/whole6 OPEN. |', 1)
    if 'ROOT P6 PARENT CHECK:' in line:
        text = text.replace(line, line.replace('now INFLIGHT exec90134 afterHTTP2terminal/removed; .3exclusiveforit, no transport/role overlap.', 'terminal10PASS5a445ac9/CLEAN/removed afterHTTP2terminal; no overlap, .3 released.'), 1)
old = '- نجحت ضوابط إصلاح٥ الـ١٢٦ على الراوتر، لكن اختبار التداول الكامل ما زال يفشل قبل الجاهزية. استؤنف إصلاح النسخ المتكرر وفحص تنظيف الاتصالات. وفي٦ نجحت اختبارات تنظيف العمليات العشرة على Linux؛ محاولة نقل الملفين توقفت عند قفل المزامنة ولم تنسخ شيئًا. الفحص الأصلي للراوتر وإصلاح عائق النقل ثم التشغيل والقبول ما زالت باقية.'
assert old in text
text = text.replace(old, '- نجحت ضوابط إصلاح٥ الـ١٢٦ على الراوتر، لكن اختبار التداول الكامل ما زال يفشل قبل الجاهزية. ثبت خلل اتصال عند إلغاء الطلب في مكتبة AnyIO؛ التحديث الرسمي المحدد ينتظر موافقة صيانة الحزم، وإصلاح النسخ المتكرر مستمر. وفي٦ نجحت اختبارات تنظيف العمليات العشرة على Linux وعلى الراوتر؛ محاولة نقل الملفين توقفت عند قفل المزامنة ولم تنسخ شيئًا، وإصلاح الانتظار جارٍ. التشغيل الكامل والفحوص الشاملة والنشر والقبول باقية.', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: record phase6 native parent controls and maintenance decision pending')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD').strip())

from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
D = B / 'current-coherent-6a24/postserve-repair/r2/image-data-rebind'
def io(p):
    assert p.is_absolute() and p.is_relative_to(R)
    return Path('\\\\?\\' + str(p))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain', '-uno').strip()
o0_raw = io(D / 'ACTUAL-SI9B-PREPARE1D-ARM-A/ROOT_ACTUAL_O0_RESULT.json').read_bytes()
assert hashlib.sha256(o0_raw).hexdigest() == 'e15aacdf9a32605f968dc3c1af02464c4418e84ad2cba9a58f5b90720a41a25e'
o0 = json.loads(o0_raw)
assert o0['status'] == 'ACTUAL_O0_PREPARED_ACCEPTED_FOR_U1_ONLY' and o0['exit'] == 0
command = '/file/copy [/file/find where (name="nvme1/test/data/si9b-xfer/trader-vps-si9b-arm64.tar" or name="/nvme1/test/data/si9b-xfer/trader-vps-si9b-arm64.tar")] name="nvme1/trader-vps-si9b-9d92eeda-arm64.tar"'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
release = {'status': 'ROOT_ACCEPTED_O0_RELEASE_U1_STEP1_ONLY', 'created_utc': stamp, 'o0_sha256': hashlib.sha256(o0_raw).hexdigest(), 'exact_command': command, 'scope': 'User copies the already native-hashed exact test image to the named NVMe destination only; no import/create/start yet', 'next_after_user_output': 'Read-only exact destination size168741376 before separately giving01import; preserve actual output/error and do not retry blindly', 'source_mapping': 'Original reviewed U1 step1; explicit /file/find qualifies the same nested find menu. Dual leading-slash NAME alternatives preserved.', 'window': 'TRADER-TEST .3 HELD BY ROUTE B', 'remaining': 'Actual U1/STOPPED/health/IDs/modes/post-extraction continuity/finalkit/native roles/retire/phase acceptance'}
out = io(D / 'ROOT_U1_STEP1_RELEASE.json')
assert not out.exists()
out.write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
lines = before.splitlines(keepends=True)
superseded_titles = ('ROOT ACTUAL FILE TRANSFER COMPLETE AND PREPARE RELEASE:', 'ROOT CURRENT QUALIFICATION:', 'ROOT CURRENT P5 ORIGIN REPAIR:', 'ROOT CURRENT P6 QUALIFIED FILE RELEASE:')
lines = [line for line in lines if not (line.startswith('ANSWER 2026-11-11 ') and any(title in line for title in superseded_titles))]
text = ''.join(lines)
entry = f'ANSWER {stamp} ROOT CURRENT P5/P6 ACTUAL STATUS: P6 originaltwo-filetransfer80999 exit0/a898cd1f + original3IDpostjoin9155ce1b COMPLETE. FIRST originalnative si9b-prepare ACTUAL-SI9B-PREPARE1D-ARM-A/source1d/d6c terminal0/strictGREEN/CLEAN/all2512publicheld/135originalasserts; O0 actuale15aacdf accepted ONLY forU1. Actual tar fullSHA9d92/168741376, only01c76, allsource-declaredlayout/custody/modes and originaldata/xfer/kitID5 join PASS; originalpreparedrootID9 [66304,27399953,16877,0,0,7,4096,1794359716319873350,1794359716319873350] retained. SOURCE scope remains ROUTE_B_NATIVE_OBSERVATION_ONLY, notwhole6/roles. Rootreleased ONLY firstUSER U1 /file/copy asROOT_U1_STEP1_RELEASE.json; afteractualoutput READdestination size then nextstep separately. NO import/create/start/health/STOPPED accepted yet. TRADER-TEST .3 HELD BY ROUTE B throughcurrentprotocol; noothernative/SSH/.4/.5 rolejobs. P5 currenteae54604/treea370/packetfc1d integrates exactqualifiedf407filter above f488; RootwholeintegrationIR3d9f8fd0 CLOSED0 and SAMEoriginIR104a retained; currentDEFAULTPG0/207actualpaths/all2563public+2564metadataheld. FIRST fullactualaffectedlocalA PRE-P5-ORIGINEAE-A/run-p5-origineae-affected-a exec44682 startedworkflow, terminalresultpending; no diagnostic narrowing/currentnative154 stillUNRUN whileRouteBwindowheld. Originalfinancial3bd RED6432 and prior126 controls preserved; no performance/readiness/full5claim. HumanAnyIO4.16maintenanceanswerstillPENDING/no packageadoption. Bothphases OPEN. Lastcompleted normalsync insideactualdeploy0/up202/down0/conflict0/18447deletionsREFUSED/fiveexistingrouterdrifts; laterignoredmirror notconfirmed.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
rows = {
 '| P5 current PAPER consumer integration |': '| P5 current PAPER consumer integration | Root actual qualification / win-naji | Currenteae integrationIR3d9/sourceoriginIR104a/currentdefaultPG0/207paths/sourceheld. FIRST fullactualaffectedA PRE-P5-ORIGINEAE-A exec44682 active workflow, no terminal verdict. Requirednative154 queued afterRouteBwindow; original3bd financialRED6432 retained. No performance/readiness/fullphase claim. |',
 '| Phase 5 full closure |': '| Phase 5 full closure | Root current affected gate/HTTP/runtime / win-naji | OPEN. Currenteae nestedcopy+qualifiedsnapshotfilter source reviews closed/currentPG0; fullactualaffectedA exec44682 in progress, targetednative154 stillUNRUN. Originalfinancial before-readiness RED held. AnyIO4.16 maintenance humananswerpending. ProtectedPRIMARY/fill/durable/recovery/default/additions/finaltrain/review/merge/deploy/acceptance remain OPEN. |',
 '| P6 governed SI9 test fixture deploy manifest |': '| P6 governed SI9 test fixture deploy manifest | Root / win-naji; DRAFT PR170 | Current3a8 qualifiedfullaffected1914+native20 with prior6e1894/30 retained. Actualoriginaltwofiledeploy0/a898 and postoriginalIDjoin9155 COMPLETE; native1dprepare/O0e15 accepted forU1only. No transfer replay; finaltrain/review/merge/roles/release/whole6 OPEN. |',
 '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |': '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners | Root actual native qualification / win-naji | Current1d/335local+335native/staticimage23 held. Original2-filetransfer+postjoin complete; FIRST governednativeprepare strictGREEN/CLEAN2512 and O0e15 accepted, fulltar9d92/layout/modes/originalIDs verified. ONLY firstuserU1imagecopy released; .3 RouteBwindowheld. Actual U1create-stopped/health/IDs/modes/post-extraction/finalkit/roles/retire/full6 remain OPEN. |',
}
for prefix, replacement in rows.items():
    hits = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(hits) == 1
    text = text.replace(hits[0], replacement, 1)
summary_lines = text.splitlines()
for line in summary_lines:
    if line.startswith('- حزمة الخزنة اجتازت'):
        text = text.replace(line, '- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر. اكتمل نقل ملفّي التجهيز والتحقق منهما، ونجح التجهيز الأصلي على الراوتر مع بصمة الصورة الكاملة والمجلدات وصلاحياتها. جاهزة لأول أمر نسخ صورة من المستخدم؛ إنشاء الحاويات متوقفة وفحص هوياتها وصحتها ثم تشغيل الأدوار والقبول ما زال باقيًا.', 1)
    elif line.startswith('- نجحت ضوابط الإصلاح السابق لمرحلة٥'):
        text = text.replace(line, '- إصلاح مرحلة٥ الجديد اجتاز مراجعة المصدر والفحص الساكن بعد دمج أداة الفحص المعتمدة، وبدأ فحص Linux لكل الأجزاء المتأثرة؛ لم تصدر نتيجته بعد. الاختبار المالي السابق ما زال فاشلًا قبل الجاهزية. تحديث AnyIO المحدد ينتظر موافقة صيانة الحزم؛ إصلاح انتظار مرحلة٦ نجح في١٩١٤ اختبارًا على Linux و٢٠ على الراوتر. المرحلتان مفتوحتان حتى التشغيل الكامل والنشر والقبول.', 1)
    elif line.startswith('- كلاودي متوقف وسلّم'):
        text = text.replace(line, '- كلاودي متوقف وسلّم المتبقي إلى Root وفريقه، ومراقبة رسائله متوقفة بطلب المستخدم. المستخدم أنهى القراءات وحفظ نسخة السجل ورفع سعته إلى٤٠٩٦؛ نقل تجهيز الخزنة وتجهيزها الأصلي نجحا، وأول أمر نسخ للصورة جاهز له. تشغيل الخزنة والنشر والقبول باقيان.', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('diff', '--check')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: accept native O0 and release first user image-copy step')
git('push', 'origin', 'main')
print(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'user_step1_release_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'user_command': command}))

from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/ACTUAL_CURRENT_PREMOVE_H1H5_QUALIFICATION.json'
assert q.exists()
raw = q.read_text(encoding='utf-8')
assert 'f4aaa5c8b911e8decf93cdec9f3e59a263822dd85acdaf2121341e72b10512dc' in raw
source = '987cd5aca910fc3ebd18596cb21528cb949f149b'
assert subprocess.check_output(['git', 'rev-parse', 'codex/p5-durable-metadata-frame'], cwd=R, text=True).strip() == source
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
metadata = ('SOURCE WIP pushed987cd5aca910fc3ebd18596cb21528cb949f149b, source file+NEW whole4 controls only from exact P6fee53 handover; native UNRUN. Coherent immutable root/digest under short noIO metadata lock, including every original clock/market root assignment; final digest-before-root only after original successful FULL. Original _persist/is_durable/read/lifecycle/state/expiry methods AST exact and original write lock/CAS/head/custody/math preserved. Ruff/check/format/strictmypy2 GREEN, SOURCE_CHECKPOINT.json; actual realClock+20k audit/heldWriter/heartbeat/SQLabort/controller/detached/externalwinner controls queued. P6 independent source review/current-authority window trace requested. No native readiness/full/runtime/phase acceptance, no controller-write nonblocking claim. Next close source review, qualify NEW4+precisely affected controls only after Claude TRAIN6E release; no new Docker/native now. Normal sync89002 terminalLOCK_HELD, allsource/claims pushed; no lockbroken/cachemirrorclaim.')
query = ('CURRENT pre-move wholeH1-H5 terminal strict1325PASS on frozen d6dc7bc9c48623dbc7c449dc8eae9ee572d73826, full2478/ZIPeecfda34, rawf4aaa5c8b911e8decf93cdec9f3e59a263822dd85acdaf2121341e72b10512dc, all source/index/ALLphysical/archive/image/caller afterguards held/ownCID0. Current34 modules/222anchors, no skip/deselect/fail; doc successor fcd6bdacd pushed, no passed replay. E11 owns OMS+NEW whole genuine QUERY order/fill test, source/static work STARTING, P6 Source/financial/fullpass/account/Guard separate. Normal LIVE reservation-bound QUERY target only; actual SYSTEM/ALGO absence and PAPER/TWAP full producers remain explicit5/6 OPEN dependencies. Source/native/fullacceptance not inferred from baseline. Slot RELEASED; NO new Docker/native until Claude TRAIN6E terminal/release.')
for i, line in enumerate(lines):
    if line.startswith('- **ROOT durable metadata-frame CURRENT:**'):
        lines[i] = '- **ROOT durable metadata-frame CURRENT:** ' + metadata
    if line.startswith('| Native durable metadata frame and read liveness |'):
        lines[i] = '| Native durable metadata frame and read liveness | Root01a187fc / win-naji; P6 consumer/reviewer | ' + metadata + ' |'
    if line.startswith('- **ROOT/E11 genuine QUERY producer CURRENT:**'):
        lines[i] = '- **ROOT/E11 genuine QUERY producer CURRENT:** ' + query
    if line.startswith('| Native QUERY order/fill pending producer |'):
        lines[i] = '| Native QUERY order/fill pending producer | E11 author / Root coordinator / P6 consumer / win-naji | ' + query + ' |'
    if line.startswith('| ') and 'Exact actual head/8b+9b ancestry verified; TRAIN6C and receipt-backed native terminal qualification pending; no Root MERGE ACK yet' in line:
        lines[i] = line.replace('Exact actual head/8b+9b ancestry verified; TRAIN6C and receipt-backed native terminal qualification pending; no Root MERGE ACK yet', 'Exact head/ancestry prequalified; native5223+261+current1449 source receipts accepted; TRAIN6E authoritative full gate/source receipt RUNNING, no Root MERGE ACK yet')
start = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم')) + 2
end = next(i for i, x in enumerate(lines[start:], start) if x.startswith('- **2026-11-07 طلبك:**'))
lines[start:end] = [
    '- ٥ و٦ ما زالتا مفتوحتين: الربط التنفيذي الكامل وPAPER وSI9 والخزنة والنشر والقبول الشامل لم تكتمل. نجاح المكوّنات لا يغلق مرحلة.',
    '- TRAIN6E الشامل يعمل عند كلاودي بعد إصلاح اختبارَي PAPER وSI5؛ الراوتر اجتاز١٤٤٩ حالة على مصدره المطابق، إضافة إلى٥٢٢٣و٢٦١ سابقًا. موافقات الدمج تنتظر نتيجته الكاملة الفعلية، وTRAIN6D الأحمر محفوظ.',
    '- مسار الانتظار التنفيذي PR153 اجتاز٢٧ حالة جديدة ومتأثرة ومراجعة المكوّن مغلقة؛ أُدمج تطويريًا في فرع PAPER، والمالك الفعلي والربط الافتراضي لم يكتملَا. فحص ربط التشغيل الآخر اجتاز١٠من١٠.',
    '- فحص التقوية الكامل قبل نقل خوارزمية QUERY نجح١٣٢٥حالة؛ E11 يكتب المنتج الحقيقي الآن. P6 يربط التسوية والحماية والحفظ الفعلي، وUID يبني مصدر PAPER الحقيقي. لا إعادة للفحوص الناجحة.',
    '- Root دفع إصلاح قراءة الحالة المالية مع٤ ضوابط جديدة وفحوص أنواع وتنسيق ناجحة؛ المراجعة والاختبارات الفعلية باقية. كل فحوص Docker الجديدة متوقفة مؤقتًا بطلب كلاودي حتى ينتهي TRAIN6E، والعمل على الكود مستمر.',
    '- الحماية المجمّعة سُلّمت بعد إصلاح الإلغاء وتغيّر المالك ونجاح ضوابطها؛ حفظ تعديل الحماية اجتاز١٥، وربط الإدارة والسلامة اجتاز١٥، وتتبع الحماية اجتاز٣٢. هذه نتائج مكوّنات محفوظة، لا قبول شامل.',
    '',
]
for i, line in enumerate(lines):
    if line.startswith('- **الدفعة ٥**'):
        lines[i] = line.replace('إصلاح PAPER وتشخيص قفل SI5 ثم الدفعة التالية وموافقات الدمج بعد نجاحها.', 'إصلاحا PAPER وSI5 جاهزان وTRAIN6E على f8bc009c9 يعمل الآن؛ موافقات الدمج بعد نجاحه الكامل وإيصال المصدر.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
a = R / 'AGENTS.md'
before = a.read_bytes()
text = before.decode('utf-8')
marker = '- Live coordination between assistants '
assert text.count(marker) == 1 and '(29) Native financial metadata reads' not in text
rule = '  (29) Native financial metadata reads never wait on a lock spanning FULL Store I/O. Publish one coherent immutable finalized root/digest under a short no-I/O lock, including clock/market root assignments. A prior finalized view is detached DATA, never permission to bypass the original final CAS, actual Store head, native custody or current-admission checks. Controller write publication and post-COMMIT physical finalization remain separate obligations.\n'
text = text.replace(marker, rule + marker, 1)
assert a.read_bytes() == before
a.write_text(text, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'AGENTS.md', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: record metadata liveness fix rule and qualified hardening baseline'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)

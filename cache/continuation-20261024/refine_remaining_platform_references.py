from pathlib import Path
import ast
import difflib
import hashlib
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation')
v2 = base/'reference-candidate-v2'
out = base/'reference-candidate-v3'
assert not out.exists()
out.mkdir()
records = []
patches = []
for p in sorted((v2/'candidate').rglob('*')):
    if not p.is_file():
        continue
    rel = p.relative_to(v2/'candidate')
    name = rel.as_posix()
    raw = (v2/'originals'/rel).read_bytes()
    old = raw.decode('utf-8')
    text = p.read_text(encoding='utf-8')
    edits = []
    def replace(a, b):
        global text
        n = text.count(a)
        assert n, (name, a)
        text = text.replace(a, b)
        edits.append({'before': a, 'after': b, 'count': n})
    if name == 'docs/README.md':
        replace('**الفكرة.** تطبيق سطح مكتب لنظام Windows 11 يعمل على حاسوبك دون VPS.', '**الفكرة.** منصة تعمل بالكامل على Linux داخل حاويات الراوتر CCR2116؛ اللابتوب للتطوير والفحوص والمزامنة والتصفح فقط.')
        replace('أي برنامج يعمل بحساب Windows الخاص بك يستطيع قراءة مفتاح التداول واستدعاء GO LIVE', 'أي برنامج يخترق هوية Linux المخولة للوصول إلى خزنة CORE وقناة الإدارة قد يستطيع الوصول إلى المفتاح واستدعاء GO LIVE؛ ويحتاج هذا الحد إلى إثبات فعلي على Linux')
        replace('والحاسوب المحمول ليس خادمًا دائمًا: النوم أو إغلاق الغطاء أو تحديث Windows يوقف التطبيق، ولا يعمل شيء بين إعادة تشغيل Windows وتسجيل دخولك التالي.', 'استمرارية المنتج تخص الراوتر وحاوياته وخدمات Linux؛ نوم اللابتوب أو إغلاقه أو تسجيل الخروج منه لا يوقف المنتج. انقطاع الراوتر أو الخدمة أو الشبكة يستدعي الاستعادة الآمنة والمطابقة قبل استئناف المسار المسموح.')
        replace('<div dir="rtl" lang="ar">', '<div dir="rtl" lang="ar">\n\n**التشغيل المعتمد الآن (2026-10-25).** كل مكونات المنتج تعمل على Linux في حاويات الراوتر، واللابتوب عميل للتطوير والفحوص والمزامنة والتصفح. اكتمل تصحيح وصف المكان؛ اعتماد CLI القديم على خزنة ويندوز ما زال إصلاحًا تقنيًا مفتوحًا في HANDOFF.\n\n**سجل تاريخي (2026-10-09).** الفقرات التالية تحفظ ملخص المسودة والأجوبة القديمة. أوصاف المرحلة الأولى وملكية الحدود والتأكيد والعزل والتنبيهات فيها ليست الحالة الحالية أو تفويضًا جديدًا؛ المواصفة وقواعد الأولوية وتعديلاتها اللاحقة تحكم، وHANDOFF يسجل التقدم الحالي.')
        replace('Job Object supervisor', 'native Linux IMAGE/supervisor')
        replace("(items 1 and 2 are the user's exact sentences, item 3 is the existing sentence, items 4 to 7 are fixed by content, not by wording)", '(historical package record: item 1 below is a Linux-platform adaptation of the retired Windows disclosure, not a verbatim user quotation; current package and authorization requirements are governed by RULES-PRECEDENCE and later amendments)')
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if line.startswith('| RD-F-01 |'):
                updated = line.replace('Per-user install without administrator, then the 10-step wizard:', 'Approved Linux router/container deployment, then the same 10-step wizard:')
                start = updated.index('Optional elevated steps that remain')
                end = updated.rindex(' | DP 3 |')
                updated = updated[:start]+'The original Windows Time/power/elevation and L2/WSL recipes are retired historical mechanisms; use the approved Linux deployment/time/profile operations. Non-platform authorization follows RULES-PRECEDENCE and later amendments.'+updated[end:]
                edits.append({'before': line, 'after': updated})
                lines[i] = updated
            elif line.startswith('| RD-L-05 |'):
                original = next(s for s in old.splitlines() if s.startswith('| RD-L-05 |'))
                start = original.index('the exchange dead-man switch stays off')
                end = original.index(' USER DEPARTURE 2026-10-09 (RD-Q-44)', start)
                retained = original[start:end]
                updated = line.replace('During a complete runtime outage', 'The existing recorded non-platform limitation is retained: '+retained+' During a complete runtime outage', 1)
                assert retained in updated
                edits.append({'before': line, 'after': updated, 'retained_original_deadman_clause': retained})
                lines[i] = updated
        text = '\n'.join(lines)+'\n'
    elif name == 'docs/AI_PROVIDERS.md':
        replace('| Provider | Historical quota windows [V] | Readable by the app |', '| Provider | Quota windows [V] | Readable by the app |')
    elif name == 'docs/EXECUTION.md':
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if line.startswith('| EX-RV-08 |'):
                lines[i] = line.replace('| EX-RV-08 |', '| EX-RV-08 | **Historical Windows storage target (retired).** Current durability/flush and filesystem behavior must be proved on the actual Linux router storage; NTFS/FlushFileBuffers/VHD/laptop observations below are historical only, with no transferred Linux pass. ', 1)
                edits.append({'before': line, 'after': lines[i]})
        text = '\n'.join(lines)+'\n'
    elif name == 'docs/RECONCILIATION.md':
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if line.startswith('| RC-A14 |'):
                lines[i] = line.replace('| RC-A14 |', '| RC-A14 | **Historical Windows storage assumption (retired).** Current slot durability requires actual native Linux router/filesystem/storage evidence; NTFS/laptop measurements below do not establish it. ', 1)
                edits.append({'before': line, 'after': lines[i]})
        text = '\n'.join(lines)+'\n'
    # The single contract fixture edit must be only one literal, with no semantic changes.
    if name.endswith('contracts.py'):
        restored = text.replace('AR-B-01: credential backends stay within the admin package', 'AR-B-01: only the admin package may reach the Credential Manager')
        assert ast.dump(ast.parse(restored), include_attributes=False) == ast.dump(ast.parse(old), include_attributes=False)
    for parent, body in ((out/'originals', raw), (out/'candidate', text.encode('utf-8'))):
        dest = parent/rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    patches.append(''.join(difflib.unified_diff(old.splitlines(keepends=True), text.splitlines(keepends=True), fromfile='a/'+name, tofile='b/'+name)))
    records.append({'path': name, 'before_sha256': hashlib.sha256(raw).hexdigest(), 'after_sha256': hashlib.sha256(text.encode()).hexdigest(), 'v2_review_corrections': edits})
patch = ''.join(patches)
(out/'changes.patch').write_text(patch, encoding='utf-8', newline='\n')
receipt = {'status': 'FROZEN_V3_AFTER_ACTIONABLE_INDEPENDENT_REVIEW_ROOT_APPLY_PENDING', 'v2_proposal_sha256': 'ca5c4f932ca34179b37f602ca593409030c6088e8591bbd9222c96575b22f8c5', 'records': records, 'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(), 'contract_fixture_ast_exact_except_display_name': True, 'runtime_code_or_tests_executed': 0}
(out/'proposal.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding='utf-8', newline='\n')
print(json.dumps({'paths': len(records), 'proposal_sha256': hashlib.sha256((out/'proposal.json').read_bytes()).hexdigest(), 'patch_sha256': receipt['patch_sha256']}, indent=2))

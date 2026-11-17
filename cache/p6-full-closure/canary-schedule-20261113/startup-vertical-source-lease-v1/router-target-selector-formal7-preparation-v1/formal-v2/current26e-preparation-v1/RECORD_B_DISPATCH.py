from pathlib import Path
import json
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
assert json.loads((C / 'b-legs-preparation-v1/actual-b-full7-b-v1/RELEASE.json').read_text(encoding='utf-8')) == json.loads((C / 'b-legs-preparation-v1/RELEASE.json').read_text(encoding='utf-8'))
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-b-dispatch.md').write_bytes(raw)
text = raw.decode('utf-8')
pairs = {
    'PR206 CURRENT DEFAULT PG QUALIFIED / B AWAITS ROOT A-REUSE.': 'PR206 CURRENT B DISPATCH RUNNING / ROOT A-REUSE QUALIFIED.',
    'B-only controller97ff1db3 source C0c425d4b0 is closed; fixed release draft151a935a remains nonexecutable until Root A-reuse/queue admission. NEXT obtain that factual admission, seal the current qualified release and run only x86B plus native test3B;':
    'Root A-reuse admission0e117c79 qualifies the preserved old raw A evidence for current41a7 after the full2487 hash bridge37401974, source/docIR8ab, currentPG/AFTER and reader joins; old f849/ea11 remain UNQUALIFIED without alteration. B queuecc0b621f and B source C0c425d4b0 are released. Sealed releasebabd6416 started exact97ff1db3 B-only dispatcher, preparing two fresh RAW-fenced copies under b-legs-preparation-v1/actual-b-full7-b-v1. Only x86B and native test3B may run, max1 per platform, .3 remains P5. NEXT await both actual B terminal receipts and source/cleanup/metrics qualification, then final integrated component review and Root-P5 verified ordinary merge;',
    'Root reports actual get_usage_limits 86% used /14% remaining, window10080min, so no stop threshold now.':
    'Root latest get_usage_limits reports91% used /9% remaining, window10080min, so no98% stop threshold now.'
}
for old, new in pairs.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
old_row = 'BcontrollerC0c425/97ff ready; RootA-reuse/queuepending, noBdispatch.'
new_row = 'RootA-reuse0e117/queuecc0b qualified; BcontrollerC0c425/97ff actualdispatchRUNNING/releasebabd. Onlyx86B+test3B, max1each; terminalspending.'
assert text.count(old_row) == 1
text = text.replace(old_row, new_row, 1)
old_summary = '- تأهل الفحص الافتراضي لنسخة٢٠٦ الحالية والتحقق البعدي الكامل من مدخلاته. نتائج A القديمة وتنظيفها محفوظة؛ بقي اعتماد إعادة استخدامها وتشغيل B بمشغّل تمت مراجعته، ثم المراجعة النهائية والدمج. المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- اعتُمدت إعادة استخدام نتائج A للنسخة الحالية، وبدأ تشغيل B على Docker وtest3 بعد تأهيل الفحص الافتراضي ومدخلاته. بقيت نتائج B والتحقق النهائي والدمج المحقق؛ إخفاق سير العمل القديم محفوظ والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record qualified A reuse and current PR206 B-leg dispatch')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

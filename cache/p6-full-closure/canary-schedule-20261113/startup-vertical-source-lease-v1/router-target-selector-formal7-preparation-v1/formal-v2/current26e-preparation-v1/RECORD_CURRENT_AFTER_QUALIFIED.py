from pathlib import Path
import json
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
assert json.loads((C / 'DEFAULT_PG_QUALIFIED.json').read_text(encoding='utf-8'))['status'] == 'QUALIFIED_DEFAULT_FULL_GREEN'
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-current-after-qualified.md').write_bytes(raw)
text = raw.decode('utf-8')
pairs = {
    'PR206 CURRENT DEFAULT PG TERMINAL / AFTER INPUT RUNNING.': 'PR206 CURRENT DEFAULT PG QUALIFIED / B AWAITS ROOT A-REUSE.',
    'Full no-resume INPUT_AFTER26E capture is now RUNNING through reviewed4586/fixed6f; current final input qualification still awaits it.':
    'Full no-resume INPUT_AFTER26E capture db527a48 completed exit0 through reviewed4586/fixed6f. AFTER_INPUT_QUALIFICATION1b7065d4 and current DEFAULT_PG_QUALIFIED8cfb6eb9/readercef3befe now join exact immutable before/after inputs, revalidated mutable caches, all2487 RAW and current26e ref/base. No stale source or proxy ref admission.',
    'NEXT finish full AFTER input qualification and Root-approved A-reuse/B packet;':
    'B-only controller97ff1db3 source C0c425d4b0 is closed; fixed release draft151a935a remains nonexecutable until Root A-reuse/queue admission. NEXT obtain that factual admission, seal the current qualified release and run only x86B plus native test3B;'
}
for old, new in pairs.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
old_row = 'CurrentDEFAULTFULL terminalGREEN525870cd/sourcebeforeafterexact; AFTER26EfullcaptureRUNNING. BindingsC0d51/23744 andreader29561 held; exact7scope. Prelaunchrefusal saved, noPG replay.'
new_row = 'CurrentDEFAULTFULL qualified8cfb6eb9/raw525870, AFTER1b7065d4/actualdb527, readercef3befe, exact7scope. BcontrollerC0c425/97ff ready; RootA-reuse/queuepending, noBdispatch. Prelaunchrefusal andoldoriginfailures saved.'
assert text.count(old_row) == 1
text = text.replace(old_row, new_row, 1)
old_summary = '- نجح الفحص الافتراضي لنسخة٢٠٦ الحالية وثبتت الملفات قبل التشغيل وبعده؛ يجري التحقق البعدي الكامل من المدخلات. نتائج A القديمة وتنظيفها محفوظة، وبقي اعتماد إعادة استخدامها وتشغيل B والمراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- تأهل الفحص الافتراضي لنسخة٢٠٦ الحالية والتحقق البعدي الكامل من مدخلاته. نتائج A القديمة وتنظيفها محفوظة؛ بقي اعتماد إعادة استخدامها وتشغيل B بمشغّل تمت مراجعته، ثم المراجعة النهائية والدمج. المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Qualify current PR206 default gate and complete after-input closure')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

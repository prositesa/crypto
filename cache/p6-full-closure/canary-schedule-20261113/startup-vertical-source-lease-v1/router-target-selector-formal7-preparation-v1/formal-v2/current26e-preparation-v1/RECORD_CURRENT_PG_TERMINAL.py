from pathlib import Path
import hashlib
import json
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
raw_pg = (C / 'DEFAULT_PG_RESULT.json').read_bytes()
pg = json.loads(raw_pg)
assert hashlib.sha256(raw_pg).hexdigest() == '525870cda5aa68c75350218048150173da2870a7384d1ee5da0d86980bffb730'
assert pg['exit'] == 0 and pg['primary_error'] is None and not pg['after_errors'] and pg['source_before_after_equal']
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-current-pg-terminal.md').write_bytes(raw)
text = raw.decode('utf-8')
pairs = {
    'PR206 CURRENT DEFAULT PG DISPATCH / BOTH OLD A RAW GREEN.': 'PR206 CURRENT DEFAULT PG TERMINAL / AFTER INPUT RUNNING.',
    'New DEFAULTFULL dispatcher16051aeb is RUNNING with original42/F-only argv after its raw source boundary capture.':
    'New original42 DEFAULTFULL is terminalGREEN525870cd on41a7/b8a6/2487 withcurrentorigin/base26e, exit0/no primary or after error, all RAW/index/HEAD before-after exact. The actual emitted scope is the same exact7 paths. Full no-resume INPUT_AFTER26E capture is now RUNNING through reviewed4586/fixed6f; current final input qualification still awaits it.',
    'NEXT qualify actual current DEFAULTFULL and full AFTER inputs, then Root-approved A-reuse/B packet;':
    'NEXT finish full AFTER input qualification and Root-approved A-reuse/B packet;'
}
for old, new in pairs.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
old_row = 'BindingsC0d51/23744; metadata/tail/GitPASS, reader29561 qualified; currentDEFAULTFULL dispatcherRUNNING. Prelaunchflagrefusal saved, noPG replay.'
new_row = 'CurrentDEFAULTFULL terminalGREEN525870cd/sourcebeforeafterexact; AFTER26EfullcaptureRUNNING. BindingsC0d51/23744 andreader29561 held; exact7scope. Prelaunchrefusal saved, noPG replay.'
assert text.count(old_row) == 1
text = text.replace(old_row, new_row, 1)
old_summary = '- اكتمل تأهيل مدخلات نسخة٢٠٦ الجديدة وبدأ الفحص الافتراضي عليها. نتائج A القديمة وتنظيفها محفوظة مع رفض تأهيل سير العمل بسبب المرجع؛ بقي الفحص والتحقق البعدي ثم اعتماد إعادة استخدام A وتشغيل B والمراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- نجح الفحص الافتراضي لنسخة٢٠٦ الحالية وثبتت الملفات قبل التشغيل وبعده؛ يجري التحقق البعدي الكامل من المدخلات. نتائج A القديمة وتنظيفها محفوظة، وبقي اعتماد إعادة استخدامها وتشغيل B والمراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record current PR206 default gate pass and full after-input capture')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

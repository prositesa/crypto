from pathlib import Path
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-current-pg-start.md').write_bytes(raw)
text = raw.decode('utf-8')
pairs = {
    'PR206 CURRENT INPUT CAPTURE RUNNING / BOTH OLD A RAW GREEN.': 'PR206 CURRENT DEFAULT PG DISPATCH / BOTH OLD A RAW GREEN.',
    'Actual current metadata and tailcapture are RUNNING; Git context passed. Reuse static61 facts, recheck every current cache SHA and authenticate changed bytecode only. Qualifier binding review and actual input join remain pending; no PG/B yet.':
    'Actual current metadata befc66d1 (30 qualified trees), tailcapture8394ba9b and Git context passed. Static61 facts were reused with current cache SHA checks; no static replay. Root qualifier binding C023744d2d is closed and actual reader admission29561e23/PG release4aa33ab6 qualified source41a7/current26e. New DEFAULTFULL dispatcher16051aeb is RUNNING with original42/F-only argv after its raw source boundary capture. The first wrapper call omitted --execute and was refused before any PG work; PG_DISPATCH_ARG_REFUSAL.json preserves that prelaunch error, corrected only at wrapper invocation. No B yet.',
    'NEXT finalize current metadata/tail input qualification and qualifier review, run new original DEFAULTFULL after the actual input join, then qualified A-reuse/B packet;':
    'NEXT qualify actual current DEFAULTFULL and full AFTER inputs, then Root-approved A-reuse/B packet;'
}
for old, new in pairs.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
old_row = 'ExecutionbindingC0d51; currentmetadata/tailRUNNING, GitPASS; qualifierspending/noPG.'
assert text.count(old_row) == 1
text = text.replace(old_row, 'BindingsC0d51/23744; metadata/tail/GitPASS, reader29561 qualified; currentDEFAULTFULL dispatcherRUNNING. Prelaunchflagrefusal saved, noPG replay.', 1)
old_summary = '- بدأت قراءة مدخلات نسخة٢٠٦ الجديدة بعد اعتماد أدوات الربط، مع إعادة استخدام إثباتات الحزم السليمة. نتائج A القديمة وتنظيفها محفوظة مع رفض تأهيل سير العمل بسبب المرجع؛ بقي تأهيل المدخلات والفحص الافتراضي الجديد ثم B والمراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- اكتمل تأهيل مدخلات نسخة٢٠٦ الجديدة وبدأ الفحص الافتراضي عليها. نتائج A القديمة وتنظيفها محفوظة مع رفض تأهيل سير العمل بسبب المرجع؛ بقي الفحص والتحقق البعدي ثم اعتماد إعادة استخدام A وتشغيل B والمراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record current PR206 input qualification and new default gate dispatch')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

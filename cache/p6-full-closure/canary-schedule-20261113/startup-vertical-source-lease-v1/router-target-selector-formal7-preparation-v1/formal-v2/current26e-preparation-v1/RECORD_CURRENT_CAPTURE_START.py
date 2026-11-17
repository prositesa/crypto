from pathlib import Path
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-current-capture-start.md').write_bytes(raw)
text = raw.decode('utf-8')
pairs = {
    'PR206 CURRENT 26E FROZEN / BOTH A RAW GREEN.': 'PR206 CURRENT INPUT CAPTURE RUNNING / BOTH OLD A RAW GREEN.',
    'New PG/tail/AFTER minimal bindings16051aeb/c50ce6f2/4586b5f8 and metadata/Git binding packetb88f4192 are prepared for Root review, NOT executed.':
    'Root execution-binding C0d51c94a9 closed for PG/tail/AFTER/runner16051aeb/c50ce6f2/4586b5f8/68e3e510 and metadata/Git bindings. Current static lease11e15e83, metadata contract34ae4857 and tail contract5692bb1f are sealed. Actual current metadata and tailcapture are RUNNING; Git context passed. Reuse static61 facts, recheck every current cache SHA and authenticate changed bytecode only. Qualifier binding review and actual input join remain pending; no PG/B yet.',
    'NEXT complete old terminal preservation, close current binding/input qualification, run new original DEFAULTFULL only after Root binding review, then qualified A-reuse/B packet;':
    'Old terminal independent reviewfd33d2a6 is complete. NEXT finalize current metadata/tail input qualification and qualifier review, run new original DEFAULTFULL after the actual input join, then qualified A-reuse/B packet;'
}
for old, new in pairs.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
old_row = 'Newbindings pendingreview/noPG.'
assert text.count(old_row) == 1
text = text.replace(old_row, 'ExecutionbindingC0d51; currentmetadata/tailRUNNING, GitPASS; qualifierspending/noPG.', 1)
old_summary = '- نجح A الخام على Docker والراوتر، وأغلق التنظيف وفحص ثبات الملفات؛ رفض تأهيل سير العمل بسبب المرجع محفوظ. ثُبتت نسخة٢٠٦ الجديدة وأغلقت مراجعة الشفرة والتوثيق؛ بقي تأهيل المدخلات والفحص الافتراضي الجديد ثم B وإكمال المراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- بدأت قراءة مدخلات نسخة٢٠٦ الجديدة بعد اعتماد أدوات الربط، مع إعادة استخدام إثباتات الحزم السليمة. نتائج A القديمة وتنظيفها محفوظة مع رفض تأهيل سير العمل بسبب المرجع؛ بقي تأهيل المدخلات والفحص الافتراضي الجديد ثم B والمراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record reviewed current-cut input capture and preserved A audit')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

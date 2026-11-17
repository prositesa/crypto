from pathlib import Path
import json
import subprocess

C = Path(__file__).parent
O = C / 'b-legs-preparation-v1/actual-b-full7-b-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
processes = {key: json.loads((O / key / 'PROCESS.json').read_text(encoding='utf-8'))['pid'] for key in ('x86B', 'armB')}
assert processes == {'x86B': 389024, 'armB': 411588}
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-b-processes.md').write_bytes(raw)
text = raw.decode('utf-8')
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT B DISPATCH RUNNING / ROOT A-REUSE QUALIFIED.' in line]
assert len(lines) == 1
addition = (' Actual B process records: x86B PID389024 at .claude/worktrees/p6-target206-b-full7-b-v1-x86b-41a7dcedf '
            'and nativeB PID411588 at .claude/worktrees/p6-target206-b-full7-b-v1-armb-41a7dcedf; '
            'labels FORMAL206-x86B-41a7dcedf and FORMAL206-armB-41a7dcedf. Both began only after '
            'their full2487 RAW before captures; terminal outcomes pending in the existing actual-b-full7-b-v1 directory.')
text = text.replace(lines[0], lines[0] + addition, 1)
row = [line for line in text.splitlines() if line.startswith('| P56 standalone router target selector |')]
assert len(row) == 1
text = text.replace(row[0], row[0].replace('Onlyx86B+test3B, max1each; terminalspending.', 'Actualx86B389024+test3B411588 RUNNING, max1each; terminalspending.'), 1)
old_summary = '- اعتُمدت إعادة استخدام نتائج A للنسخة الحالية، وبدأ تشغيل B على Docker وtest3 بعد تأهيل الفحص الافتراضي ومدخلاته. بقيت نتائج B والتحقق النهائي والدمج المحقق؛ إخفاق سير العمل القديم محفوظ والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- يعمل اختبارا B فعلياً على Docker وtest3 بعد تأهيل الفحص الافتراضي ومدخلاته واعتماد نتائج A للنسخة الحالية. بقيت نتائج B والتحقق النهائي والدمج المحقق؛ إخفاق سير العمل القديم محفوظ والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record actual PR206 B processes and frozen worktrees')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

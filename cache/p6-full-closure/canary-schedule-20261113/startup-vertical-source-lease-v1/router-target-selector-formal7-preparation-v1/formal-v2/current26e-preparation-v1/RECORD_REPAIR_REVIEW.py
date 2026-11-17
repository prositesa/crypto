from pathlib import Path
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-archive-repair-review.md').write_bytes(raw)
text = raw.decode('utf-8')
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT X86 B RAW GREEN / ARCHIVE PATH FAILURE;' in line]
assert len(lines) == 1
addition = (' Root source C0b40efb0b is closed for the new short-path archive repair6b0591b0 at '
            'router-target-selector-b-archive-repair-v1; it requires both B terminals, clean '
            'controller/source/metrics and only archive Win206 errors before copying, then full '
            'inventory/hash and original receipt/report checks. Run-id r1 is reserved; no actual '
            'copy yet while nativeB runs. Original failed records will remain unchanged.')
text = text.replace(lines[0], lines[0] + addition, 1)
old_usage = 'Root latest get_usage_limits reports91% used /9% remaining, window10080min, so no98% stop threshold now.'
new_usage = 'Latest actual get_usage_limits read by current executor reports93% used /7% remaining, window10080min, below the98% stop threshold.'
assert text.count(old_usage) == 1
text = text.replace(old_usage, new_usage, 1)
rows = [line for line in text.splitlines() if line.startswith('| P56 standalone router target selector |')]
assert len(rows) == 1
text = text.replace(rows[0], rows[0].replace('reviewed short-path archive repair; no testreplay.', 'short-path archive repair6b059/C0b40 ready afterterminal; no testreplay.'), 1)
old_summary = '- نجح Docker B خاماً، لكن مسار أرشيفه تجاوز حد Windows؛ النتيجة والإخفاق محفوظان ويُجهز إصلاح حفظ الأدلة بمسار أقصر دون إعادة الاختبار. راوتر B يعمل؛ بقي التنظيف والتحقق النهائي والدمج، والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- نجح Docker B خاماً، وإصلاح حفظ أرشيفه بمسار أقصر اجتاز المراجعة وينتظر انتهاء راوتر B. تبقى النتائج والإخفاقات الأصلية محفوظة دون إعادة الاختبارات؛ بقي التنظيف والتحقق النهائي والدمج، والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record reviewed short-path archive repair and current usage checkpoint')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

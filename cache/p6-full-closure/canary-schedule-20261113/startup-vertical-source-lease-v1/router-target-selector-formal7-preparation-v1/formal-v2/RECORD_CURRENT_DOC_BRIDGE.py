from pathlib import Path
import subprocess

P = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(P / 'source-cut-v1/HANDOFF.before-current26e-docbridge.md').write_bytes(raw)
text = raw.decode('utf-8')
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT X86 A TERMINAL / ORIGIN DRIFT.' in line]
assert len(lines) == 1
addition = (' Later origin26e25763635393fbf231bfbbd94b194acb3bc5be adds only the administrative '
            'handover clarification: current26e-docbridge-v1/METADATA.json2345cc1e proves all '
            '2485 non-HF/readme files equal to c187, and DOC_DELTAS.jsona0525286 pins exact '
            'public HF/readme bytes and diffs. Root reader/source qualification is pending; '
            'this evidence does not waive original ref-fence failure or admit B.')
text = text.replace(lines[0], lines[0] + addition, 1)
row = [line for line in text.splitlines() if line.startswith('| P56 standalone router target selector |')]
assert len(row) == 1
text = text.replace(row[0], row[0].replace('Full5/6 OPEN. |', 'Current26e docbridge2345/deltaa052 prepared; sourcequalification pending, no B admission. Full5/6 OPEN. |'), 1)
summary = '- نجح Docker A لنسخة٢٠٦ خاماً (١٩٨٢ نجاحاً وتخطٍ معتمد)، لكن تأهيله مرفوض بسبب تغير مرجع GitHub. راوتر A يعمل وB لم يبدأ؛ نحفظ النتائج والتنظيف قبل معالجة المرجع. سُجلت قاعدة التسليم إلى Claude عند بقاء٢٪؛ المرحلتان٥ و٦ مفتوحتان.'
assert text.count(summary) == 1
text = text.replace(summary, summary + ' حُفظت فروق التوثيق الإداري للمرجع الحالي لمراجعة تأهيل المصدر.', 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record current administrative doc bridge for PR206 review')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

from pathlib import Path
import json
import subprocess

C = Path(__file__).parent
O = C / 'b-legs-preparation-v1/actual-b-full7-b-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
for key in ('x86B', 'armB'):
    result = json.loads((O / key / 'RESULT.json').read_text(encoding='utf-8'))
    assert result['exit'] == 0 and result['primary_error'] is None and result['qualified'] is False
    assert len(result['finalization_errors']) == 1 and 'WinError 206' in result['finalization_errors'][0]['archive']['message']
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-b-terminals.md').write_bytes(raw)
text = raw.decode('utf-8')
old = 'PR206 CURRENT X86 B RAW GREEN / ARCHIVE PATH FAILURE; NATIVE B RUNNING.'
assert text.count(old) == 1
text = text.replace(old, 'PR206 CURRENT BOTH B RAW GREEN / ARCHIVE REPAIR PENDING.', 1)
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT BOTH B RAW GREEN / ARCHIVE REPAIR PENDING.' in line]
assert len(lines) == 1
addition = (' NativeB is now terminal rawGREEN1983PASS/no skips, all5 steps0/2487files and '
            'removedtrue; receipt735c55a2, original resultb4693ebe retains the same sole Win206 '
            'archive failure. Both B tests are complete; controller78707 still finishes its two '
            'RAW after captures and final metrics record. NEXT execute already-reviewed short '
            'archive repair6b0591b0/run r1 only after complete terminal/source/cleanup checks, '
            'then independent manifest-byte review and Root final component admission. '
            'Conditional official threshold-cleanup helper381408e4 was reviewed for fresh '
            'API98% evidence only; no stop was invoked, and nativeB is now terminal/no-op.')
text = text.replace(lines[0], lines[0] + addition, 1)
old_usage = 'Latest actual get_usage_limits read by current executor reports93% used /7% remaining, window10080min, below the98% stop threshold.'
assert text.count(old_usage) == 1
text = text.replace(old_usage, 'Latest actual get_usage_limits read by current executor reports94% used /6% remaining, window10080min, below the98% stop threshold.', 1)
rows = [line for line in text.splitlines() if line.startswith('| P56 standalone router target selector |')]
assert len(rows) == 1
text = text.replace(rows[0], rows[0].replace('x86B rawGREEN1982+approvedskip but f4archive Win206 UNQUALIFIED; native test3B411588 RUNNING.',
    'Both B rawGREEN: x861982+approvedskip, native1983/no skips/removedtrue; f4Win206 archive-only UNQUALIFIED. Controllerfinalfences then reviewedshortarchive repair pending.'), 1)
old_summary = '- نجح Docker B خاماً، وإصلاح حفظ أرشيفه بمسار أقصر اجتاز المراجعة وينتظر انتهاء راوتر B. تبقى النتائج والإخفاقات الأصلية محفوظة دون إعادة الاختبارات؛ بقي التنظيف والتحقق النهائي والدمج، والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- نجح B الخام على Docker والراوتر واكتمل تنظيف الراوتر. بقي إغلاق فحص الملفات وحفظ أرشيف B بالمسار القصير المعتمد ثم المراجعة والدمج؛ تبقى إخفاقات الأرشفة الأصلية محفوظة، والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record both PR206 B test passes and pending archive-only repair')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

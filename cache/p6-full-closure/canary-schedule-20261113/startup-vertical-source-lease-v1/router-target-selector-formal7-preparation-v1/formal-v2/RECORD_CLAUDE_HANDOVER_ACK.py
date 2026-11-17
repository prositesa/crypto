from pathlib import Path
import re
import subprocess

P = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(P / 'source-cut-v1/HANDOFF.before-claude-handover-ack.md').write_bytes(raw)
text = raw.decode('utf-8')
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT FORMAL LEGS RUNNING WITH ORIGIN DRIFT.' in line]
assert len(lines) == 1
addition = (' RootCodex01a187fc ACK CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117: Root reports actual '
            'get_usage_limits 86% used /14% remaining, window10080min, so no stop threshold now. '
            'At98% used, stop and deliver ONE complete handover to Claude85437152 with all claims, '
            'PR heads, receipts, exact next commands, active processes and orphan cleanup. '
            'No unpause7-20 before full5/6. This ACK does not qualify the origin-drifted run; '
            'current A jobs drain for evidence without B, no source/tool mutation.')
text = text.replace(lines[0], lines[0] + addition, 1)
row_marker = '| P56 standalone router target selector |'
rows = [line for line in text.splitlines() if line.startswith(row_marker)]
assert len(rows) == 1
row = rows[0].replace('Full5/6 OPEN. |', 'Claude98%-handover ACK recorded; Root reports14%remaining, no thresholdstop now. Full5/6 OPEN. |')
assert row != rows[0]
text = text.replace(rows[0], row, 1)
old_summary = '- يعمل اختبارا A لنسخة٢٠٦، لكن مرجع GitHub تغيّر أثناء التشغيل. نحفظ النتائج والتنظيف ونتحقق من التعارض قبل احتسابها أو استكمال B؛ الفحص الافتراضي محفوظ بمدخلاته الأصلية، والمرحلتان٥ و٦ مفتوحتان.'
new_summary = old_summary + ' سُجل استلام قاعدة التسليم إلى Claude عند بقاء٢٪؛ المتبقي المبلغ عنه حالياً١٤٪.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Acknowledge Claude usage-threshold handover during PR206 drain')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

from pathlib import Path
import datetime
import json
import re
import subprocess

P = Path(__file__).parent
D = P / 'source-cut-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
result = json.loads((P / 'actual-sequential-full7-v1/x86A/RESULT.json').read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['qualified'] is False
assert result['finalization_errors'] == [{'qualification': {'type': 'RuntimeError', 'message': 'origin drift'}}]
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(D / 'HANDOFF.before-x86-a-terminal.md').write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT FORMAL LEGS RUNNING WITH ORIGIN DRIFT.' in line]
assert len(old) == 1
ack = old[0].split(' RootCodex01a187fc ACK ', 1)[1]
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT X86 A TERMINAL / ORIGIN DRIFT. '
    'Original x86A finished exit0/GREEN with1982PASS and the exact approved SI5 latency skip; '
    'receipt a334138d proves frozen ba89/1b1bd8c7/2487 unchanged and original seven-path scope '
    'at basec187. Strict f4 RESULT ea11bf9e is UNQUALIFIED solely because final refs check '
    'detected origin/main4da83b instead of releasedc187. Original result/summary/receipt/logs '
    'are preserved under formal-v2/actual-sequential-full7-v1/x86A; no GREEN component claim '
    'and no replay. Native test2A PID410756 is still running; both B legs remain unstarted. '
    'Current canonical HEAD and actual merge-base remainc187. 4da changes only HF plus the '
    'administrative Claude handover decision in readme; metadata89010d3a and drift observation '
    'remain preserved. NEXT drain nativeA and all source/cleanup/metrics evidence, then Root '
    'coordinates exact current-cut admission; do not restore refs, mutate live source/tools '
    'or launch B. DEFAULTFULL/AFTER evidence remains bounded to c187 inputs. Source3 unchanged; '
    'owner RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji; .3 reserved P5; global sync '
    'unsafe; full5/6 OPEN. RootCodex01a187fc ACK ' + ack)
text = text.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'x86A rawGREEN1982PASS+1approvedskip/receipt a334, strictresult ea11 UNQUALIFIED onlyorigin drift c187-to-4da. '
       'Native test2A RUNNING; BsUNRUN. Preserve/drain then Root coordinates currentcut; no refsrestore/replay. '
       'Claude98%-handover ACK recorded; Root reports14%remaining. Full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
old_summary = '- يعمل اختبارا A لنسخة٢٠٦، لكن مرجع GitHub تغيّر أثناء التشغيل. نحفظ النتائج والتنظيف ونتحقق من التعارض قبل احتسابها أو استكمال B؛ الفحص الافتراضي محفوظ بمدخلاته الأصلية، والمرحلتان٥ و٦ مفتوحتان. سُجل استلام قاعدة التسليم إلى Claude عند بقاء٢٪؛ المتبقي المبلغ عنه حالياً١٤٪.'
new_summary = '- نجح Docker A لنسخة٢٠٦ خاماً (١٩٨٢ نجاحاً وتخطٍ معتمد)، لكن تأهيله مرفوض بسبب تغير مرجع GitHub. راوتر A يعمل وB لم يبدأ؛ نحفظ النتائج والتنظيف قبل معالجة المرجع. سُجلت قاعدة التسليم إلى Claude عند بقاء٢٪؛ المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Preserve PR206 x86 A pass and failed origin-fence qualification')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

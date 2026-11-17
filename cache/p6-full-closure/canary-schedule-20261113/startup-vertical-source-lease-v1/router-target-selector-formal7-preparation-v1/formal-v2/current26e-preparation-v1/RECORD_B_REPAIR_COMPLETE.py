from pathlib import Path
import hashlib
import json
import subprocess

C = Path(__file__).parent
B = C.parent.parent.parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
repair = B / 'router-target-selector-b-archive-repair-v1/r1/RESULT.json'
raw_repair = repair.read_bytes()
assert hashlib.sha256(raw_repair).hexdigest() == 'f532cbe461a9431473c16784e70052c76bda2303f5dfde1194389adcc57160a8'
result = json.loads(raw_repair)
assert result['status'] == 'ARCHIVE_COPIES_AND_ORIGINAL_B_RECEIPTS_QUALIFIED' and result['primary_error'] is None and not result['after_errors']
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-b-repair-complete.md').write_bytes(raw)
text = raw.decode('utf-8')
old = 'PR206 CURRENT BOTH B RAW GREEN / ARCHIVE REPAIR PENDING.'
assert text.count(old) == 1
text = text.replace(old, 'PR206 CURRENT ALL RAW GATES GREEN / B ARCHIVE REPAIRED; FINAL REVIEW PENDING.', 1)
lines = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT ALL RAW GATES GREEN / B ARCHIVE REPAIRED;' in line]
assert len(lines) == 1
addition = (' B controller is terminal4cd7acd7 with both2487 RAW after captures exact, owned '
            'chains drained, native post metrics clean and no finalization errors. Its original '
            'status remains INCOMPLETE_OR_UNQUALIFIED_B_LEGS because both archive writes hit '
            'Win206. The reviewed short-path repair6b0591/C0b40 ran once at '
            'router-target-selector-b-archive-repair-v1/r1/RESULT.jsonf532cbe4: all3 x86 and6 '
            'native artifact files copied with full inventory/hash fences; both original '
            'receipt/report validators PASS; no primary or after error. Originalfailed records '
            'were byte-preserved. NEXT independent repaired-manifest/byte audit and Root final '
            'component admission, final current-head/source bridge and ready packet for Root-P5 '
            'verified merge. No tests repeated and no phase closure claimed.')
text = text.replace(lines[0], lines[0] + addition, 1)
rows = [line for line in text.splitlines() if line.startswith('| P56 standalone router target selector |')]
assert len(rows) == 1
new_row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
           'All4 rawlegsGREEN, currentPG8cfb+AFTER1b706 qualified, A-reuse0e117. Bcontroller4cd7 archive-only '
           'UNQUALIFIED preserved; repairf532 complete all3+6files/strictreceipts, source/cleanup exact. '
           'NEXT independentrepair audit, Rootfinaladmission, readyhead bridge and Root-P5 verifiedmerge. '
           'Source3 unchanged; full5/6 OPEN. |')
text = text.replace(rows[0], new_row, 1)
old_summary = '- نجح B الخام على Docker والراوتر واكتمل تنظيف الراوتر. بقي إغلاق فحص الملفات وحفظ أرشيف B بالمسار القصير المعتمد ثم المراجعة والدمج؛ تبقى إخفاقات الأرشفة الأصلية محفوظة، والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- نجحت اختبارات A وB الخام، واكتمل فحص الملفات والتنظيف وحُفظ أرشيف B بالمسار القصير مع مطابقة الإيصالات. بقيت المراجعة المستقلة الأخيرة وحزمة المراجعة النهائية للدمج؛ الإخفاقات الأصلية محفوظة والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record completed PR206 B archive repair and pending final admission')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

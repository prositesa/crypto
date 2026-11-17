from pathlib import Path
import hashlib
import json
import subprocess

C = Path(__file__).parent
P = C.parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
result_path = P / 'actual-sequential-full7-v1/RESULT.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
assert hashlib.sha256(result_path.read_bytes()).hexdigest() == 'f849e7cb1f69b0024179ffecb202a1feb59fabd302b0147f0bd6faf8ede75689'
assert result['status'] == 'INCOMPLETE_OR_UNQUALIFIED' and result['owned_chains_drained']
assert all(result['source_after_equal'].values()) and len(result['source_after_equal']) == 4
assert result['job_status']['x86B'] == result['job_status']['armB'] == 'UNRUN'
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-old-controller-terminal.md').write_bytes(raw)
text = raw.decode('utf-8')
old = 'Strict f4 results ea11bf9e/f3b2139d remain UNQUALIFIED solelyorigin drift; controller final RAW/metrics join still drains.'
new = ('Strict f4 results ea11bf9e/f3b2139d remain UNQUALIFIED solelyorigin drift; old controller is terminal '
       'exit1/INCOMPLETE_OR_UNQUALIFIED f849e7cb, owned chains drained, all four2487 RAW captures equal '
       'before/after, native post metrics qualified with no cleanup/sample error. Independent A audits '
       '431cd845/5a0b2ee9 preserve all pass counts and receipt/source/cleanup evidence.')
assert text.count(old) == 1
text = text.replace(old, new, 1)
old_row = 'Controllerafterjoin pending; BsUNRUN.'
assert text.count(old_row) == 1
text = text.replace(old_row, 'Oldcontrollerterminal f849 UNQUALIFIEDorigin-only; allRAWstable/cleanupcomplete; BsUNRUN.', 1)
old_summary = '- نجح A الخام على Docker والراوتر، مع حفظ رفض تأهيل سير العمل بسبب المرجع. ثُبتت نسخة٢٠٦ الجديدة وأغلقت مراجعة الشفرة والتوثيق؛ بقي تأهيل المدخلات والفحص الافتراضي الجديد ثم B وإكمال المراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- نجح A الخام على Docker والراوتر، وأغلق التنظيف وفحص ثبات الملفات؛ رفض تأهيل سير العمل بسبب المرجع محفوظ. ثُبتت نسخة٢٠٦ الجديدة وأغلقت مراجعة الشفرة والتوثيق؛ بقي تأهيل المدخلات والفحص الافتراضي الجديد ثم B وإكمال المراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Close PR206 original controller drain while preserving origin failure')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

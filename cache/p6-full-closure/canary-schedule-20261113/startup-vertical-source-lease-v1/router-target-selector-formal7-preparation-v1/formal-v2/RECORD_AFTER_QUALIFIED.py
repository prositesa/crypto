from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
backup = P / 'source-cut-v1/HANDOFF.before-after-qualified.md'
assert not backup.exists()
backup.write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT DEFAULT PG TERMINAL.' in line]
assert len(old) == 1
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT DEFAULT PG QUALIFIED. '
    'Original42 DEFAULTFULL on frozen ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3 / '
    'tree1b1bd8c7d6273422a23c63e1a1e6bb80610c7823 /2487 is qualified GREEN: actual '
    'result eec5a181, Root independent review f466d014, source/index/HEAD RAW equality, '
    'full fresh INPUT_AFTER5 f9003e61 and after qualification6cf4ff5b. The exact immutable '
    'static/config/startup/Rsrc inputs match before/after; mutable caches were independently '
    'revalidated without a blanket immutability claim. Joined PG2ae901fe and reader3005635d '
    'are saved in formal-v2/source-cut-v1. Preserved qualifier KeyError313f70e9 was corrected '
    'only by explicit origin_main schema adaptation a6a7f902; no PG/capture replay or raw '
    'receipt mutation. All earlier capture refusals remain historical unqualified evidence. '
    'Actual affected scope remains seven paths; all four required legs are UNRUN. NEXT use '
    'reviewed two-chain controller3e1ff32f for x86A thenB in one Docker slot, and native '
    'test2A then test3B in one native slot; these platform chains may overlap. Keep .3 '
    'reserved for P5, then integrated review and Root-P5 verified ordinary merge. '
    'RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji owns this branch; source3 and '
    'review713731c2 unchanged, origin c187 fixed, unsafe global-sync debt retained; full5/6 OPEN.')
text = text.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'Frozenba89/1b1bd8c7/2487 DEFAULTFULL qualifiedGREEN2ae901fe (raw eec5a181, RootIRf466d014); '
       'fullAFTER f9003e61 qualified6cf4ff5b, reader3005635d. Preserved schema-only KeyError313f70; '
       'no replay. Actualaffected7; x86A/B and native test2A/test3B UNRUN. NEXT reviewed controller '
       'two serial platformchains, integratedIR/Root-P5 verifiedmerge. Source3 unchanged; full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
old_summary = '- نجح الفحص الافتراضي لنسخة٢٠٦ وثبتت ملفاتها قبل التشغيل وبعده. يجري استكمال التحقق البعدي من مدخلاته؛ اختبارات Linux والراوتر والدمج ما زالت باقية.'
new_summary = '- اكتمل تأهيل الفحص الافتراضي لنسخة٢٠٦ ومدخلاته قبل التشغيل وبعده. بقيت اختبارات النطاق المتأثر على Linux والراوتر، ثم المراجعة والدمج المحقق؛ المرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Qualify PR206 default pre-gate with complete after-input evidence')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

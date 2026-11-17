from pathlib import Path
import datetime
import json
import re
import subprocess

P = Path(__file__).parent
D = P / 'source-cut-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
started = P / 'actual-sequential-full7-v1/RELEASE.json'
assert started.exists()
assert started.read_bytes() == (D / 'FORMAL_RELEASE.json').read_bytes()
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(D / 'HANDOFF.before-formal-start.md').write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT DEFAULT PG QUALIFIED.' in line]
assert len(old) == 1
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT FORMAL LEGS STARTED. '
    'The reviewed controller3e1ff32f (Root C0 2afd7446) actually started with sealed release0abcbd81, '
    'source ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3 / tree1b1bd8c7d6273422a23c63e1a1e6bb80610c7823 /2487, '
    'base/origin c187. Evidence is formal-v2/actual-sequential-full7-v1. Fresh copies are screened '
    'before materialization and captured RAW before/after. Queued chains are x86A thenB in one '
    'Docker slot and native test2A then test3B in one native slot; the two platform chains may '
    'overlap, .3 stays reserved for P5, with fail-fast for unstarted legs and complete draining '
    'and evidence for started legs. Original42 DEFAULTFULL is qualifiedGREEN2ae901fe/raw eec5a181 '
    '(RootIRf466d014), fullAFTER f9003e61/qualification6cf4ff5b, reader3005635d. All capture '
    'refusals and schema-only KeyError313f70 are preserved; no repeated PG or phase credit. '
    'NEXT await actual four terminal results and source/cleanup/metrics qualification, then '
    'integrated review and Root-P5 verified ordinary merge. Source3/review713731c2 unchanged; '
    'RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji owns branch, unsafe global-sync debt '
    'retained; full5/6 OPEN.')
text = text.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'Actual formal controller3e1f/C02afd started, release0abc/sourceba89/2487/origin c187. '
       'Two chains x86A-to-B and native test2A-to-test3B, max1 each; four terminal results pending. '
       'DefaultPG qualified2ae901fe/raw eec5, AFTER6cf4, reader300563. NEXT terminal source/metrics '
       'join, integratedIR and Root-P5 verifiedmerge. Source3 unchanged; full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
old_summary = '- اكتمل تأهيل الفحص الافتراضي لنسخة٢٠٦ ومدخلاته قبل التشغيل وبعده. بقيت اختبارات النطاق المتأثر على Linux والراوتر، ثم المراجعة والدمج المحقق؛ المرحلتان٥ و٦ مفتوحتان.'
new_summary = '- بدأت اختبارات النطاق المتأثر لنسخة٢٠٦ على Linux والراوتر بالمصدر المثبت؛ النتائج النهائية والمراجعة والدمج المحقق ما زالت باقية. الفحص الافتراضي ومدخلاته مؤهلان، والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record PR206 formal affected-scope gate dispatch')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

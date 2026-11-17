from pathlib import Path
import datetime
import difflib
import hashlib
import importlib.util
import json
import re
import subprocess

C = Path(__file__).parent
P = C.parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
path = W / 'docs/HANDOFF.md'
conflict = path.read_bytes()
assert conflict == (C / 'HANDOFF.conflict.md').read_bytes()
base = (C / 'HANDOFF.stage1.md').read_text(encoding='utf-8').splitlines(keepends=True)
own = (C / 'HANDOFF.stage2.md').read_text(encoding='utf-8')
theirs = (C / 'HANDOFF.stage3.md').read_text(encoding='utf-8').splitlines(keepends=True)
inserts = []
for tag, a, b, c, d in difflib.SequenceMatcher(a=base, b=theirs, autojunk=False).get_opcodes():
    if tag == 'equal':
        continue
    assert tag == 'insert', (tag, a, b, c, d)
    inserts.extend(line for line in theirs[c:d] if line.strip())
assert len(inserts) == 2
arabic = [line for line in inserts if line.startswith('- قرار المستخدم:')]
claude = [line for line in inserts if line.startswith('- **TO ROOT/CODEX 01a187fc FROM CLAUDE 85437152')]
assert len(arabic) == len(claude) == 1
for marker, line in (('## ملخص للمستخدم (Arabic summary for the user)\n\n', arabic[0]), ('## Now (current entries only)\n\n', claude[0])):
    assert own.count(marker) == 1 and line not in own
    own = own.replace(marker, marker + line, 1)
old = [line for line in own.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT X86 A TERMINAL / ORIGIN DRIFT.' in line]
assert len(old) == 1
ack = old[0].split(' RootCodex01a187fc ACK ', 1)[1].split(' Later origin26e', 1)[0]
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT 26E DEPENDENCY JOIN. '
    'Ordinary doc join of main26e25763635393fbf231bfbbd94b194acb3bc5be into the same PR206 branch '
    'preserves exact source3 and all existing Now/ACK/results, and adds the full Claude98%-handover '
    'instruction. All HF conflict stages/original bytes are saved in formal-v2/current26e-preparation-v1. '
    'Effective amendment is CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117 and its same-day clarification; '
    'product inputs remain identical outside HF/readme as shown by2345cc1e/a0525286. NEXT claim/freeze '
    'one new current26e source cut and obtain reviewed current binding before original DEFAULTFULL; '
    'no PG or B dispatch yet. Historical ba89 native test2A PID410756 still drains; x86A rawGREEN '
    '1982PASS+approvedskip/receipta334 remains separate from strict ea11 UNQUALIFIED origin-fence '
    'failure. Preserve all old source/gate/input artifacts; do not rerun A without a concrete cause. '
    'No mutation of Fba89 or fixed tools/controller; .3 reserved P5; global-sync remains unsafe; '
    'RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji owns this branch; full5/6 OPEN. '
    'RootCodex01a187fc ACK ' + ack)
own = own.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'Ordinary main26e doc join; source3 unchanged, HF stages/Now/ClaudeACK preserved. '
       'NEXT newcurrentcut claim/freeze and reviewedPGbinding; noPG/B yet. Oldba89 x86A rawGREEN1982+1approvedskip '
       'but ea11 UNQUALIFIED origin-only; nativeA drains. Oldevidence retained, full5/6 OPEN. |')
own, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, own, flags=re.M)
assert count == 1
summary = '- نجح Docker A لنسخة٢٠٦ خاماً (١٩٨٢ نجاحاً وتخطٍ معتمد)، لكن تأهيله مرفوض بسبب تغير مرجع GitHub. راوتر A يعمل وB لم يبدأ؛ نحفظ النتائج والتنظيف قبل معالجة المرجع. سُجلت قاعدة التسليم إلى Claude عند بقاء٢٪؛ المرحلتان٥ و٦ مفتوحتان. حُفظت فروق التوثيق الإداري للمرجع الحالي لمراجعة تأهيل المصدر.'
replacement = '- دُمج تحديث التوثيق الإداري الحالي في فرع٢٠٦ مع حفظ الشفرة والنتائج والتعارضات. يجري تثبيت نسخة جديدة قبل الفحص الافتراضي؛ اختبار الراوتر القديم يستكمل التنظيف وB لم يبدأ. نتيجة Docker الخام محفوظة مع رفض تأهيلها بسبب المرجع؛ المرحلتان٥ و٦ مفتوحتان.'
assert own.count(summary) == 1
own = own.replace(summary, replacement, 1)
assert not any(marker in own for marker in ('<<<<<<<', '=======\n', '>>>>>>>'))
assert claude[0] in own and arabic[0] in own and 'RootCodex01a187fc ACK ' + ack in own
assert path.read_bytes() == conflict
path.write_bytes(own.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Merge current administrative main docs into PR206 preserving gate evidence')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args])
spec = importlib.util.spec_from_file_location('current_join_check', P / 'DISPATCHER.py')
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
head, tree = git('rev-parse', 'HEAD', 'HEAD^{tree}').decode().splitlines()
rows = d.metadata(git('ls-tree', '-r', '-z', 'HEAD'))
assert len(rows) == 2487 and d.metadata(git('ls-files', '--stage', '-z'), index=True) == rows
source3 = {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in d.SOURCE3}
assert source3 == d.SOURCE3
parents = git('rev-list', '--parents', '-n', '1', 'HEAD').decode().split()[1:]
assert parents == ['02267e5406657259eaf9013068e9d03b85562768', '26e25763635393fbf231bfbbd94b194acb3bc5be']
result = {'status': 'ORDINARY_CURRENT26E_JOIN_COMPLETE_NEW_FREEZE_PENDING', 'head': head, 'tree': tree,
          'count': len(rows), 'parents': parents, 'source3_sha256': source3, 'preserved_claude_ack': True,
          'all_HF_stages_preserved': True, 'current_amendment': 'CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117'}
(C / 'JOIN_RESULT.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(result))

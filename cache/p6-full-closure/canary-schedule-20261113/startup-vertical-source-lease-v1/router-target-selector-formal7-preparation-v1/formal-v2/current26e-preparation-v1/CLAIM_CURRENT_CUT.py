from pathlib import Path
import datetime
import hashlib
import importlib.util
import json
import re
import subprocess

C = Path(__file__).parent
P = C.parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
SOURCE = {'head': '41a7dcedfafbb21a93f618e206925989a8153444', 'tree': 'b8a630efb05eee4eac333963ae540b37483fa6bd', 'count': 2487}
MAIN = '26e25763635393fbf231bfbbd94b194acb3bc5be'
spec = importlib.util.spec_from_file_location('new_cut_metadata', P / 'DISPATCHER.py')
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args])
assert git('rev-parse', 'HEAD', 'HEAD^{tree}').decode().splitlines() == [SOURCE['head'], SOURCE['tree']]
assert git('rev-parse', 'refs/remotes/origin/main').decode().strip() == MAIN
rows = d.metadata(git('ls-tree', '-r', '-z', 'HEAD'))
main = d.metadata(git('ls-tree', '-r', '-z', MAIN))
assert len(rows) == SOURCE['count'] and set(rows) == set(main)
changes = [name for name in rows if rows[name] != main[name]]
assert set(changes) == {'docs/HANDOFF.md', *d.SOURCE3}
claim = {**SOURCE, 'source3_sha256': d.SOURCE3, 'effective_current203_docs_qualified': True,
         'default_origin_main': MAIN, 'default_merge_base': MAIN, 'source_claim_before_materialization': True,
         'effective_pr_diff_vs_main': changes,
         'current_amendment': 'CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117 with same-day clarification',
         'owner': 'Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji',
         'unchanged_main_inputs_except_owned_scope': 2483,
         'new_default_pg_required': True, 'old_A_reuse_requires_source_doc_qualification': True}
(C / 'CLAIM.json').write_text(json.dumps(claim, indent=2)+'\n', encoding='utf-8')
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-current-cut-claim.md').write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT 26E DEPENDENCY JOIN.' in line]
assert len(old) == 1
ack = old[0].split(' RootCodex01a187fc ACK ', 1)[1]
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT 26E SOURCE CUT CLAIM. '
    'Before new materialization/defaultPG, claim exact source41a7dcedfafbb21a93f618e206925989a8153444 / '
    'treeb8a630efb05eee4eac333963ae540b37483fa6bd /2487, ordinary-joined to main26e25763635393fbf231bfbbd94b194acb3bc5be. '
    'Effective PR scope remains original3 code/test paths plus ownedHF; all2483 other tracked inputs equal '
    'currentmain, including current administrative98%-handover amendment/clarification and latestAGENTS, '
    'readme, mistakes and P5report. Source3SHA/review713731c2 remain exact. Claim is saved in '
    'formal-v2/current26e-preparation-v1/CLAIM.json; this following carrier commit changesHF only. '
    'NEXT materialize/capture this new cut, review new input/defaultPG binding, then run original '
    'DEFAULTFULL only when released. No PG/B yet. Historicalba89 nativeA still drains; x86A '
    'raw1982PASS+approvedskip/receipta334 preserved separately from ea11 UNQUALIFIED origin-fence. '
    'A reuse requires source/doc qualification and native terminal; no automatic retag or replay. '
    'All previousclaims/RAW/stages/Now/ACK preserved, Fba89/fixedtools/controller untouched, '
    '.3 reservedP5, global sync unsafe, full5/6 OPEN. RootCodex01a187fc ACK ' + ack)
text = text.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'Claimednewsource41a7dced/treeb8a630ef/2487 beforefreeze; base/origin26e. '
       'Only3ownedcodepaths+HF differ; source3same. NewDEFAULTFULL/inputbinding pending review; noPG/B. '
       'OldA results/drain preserved, reuse conditional; ea11 remainsUNQUALIFIED. Full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
summary = '- دُمج تحديث التوثيق الإداري الحالي في فرع٢٠٦ مع حفظ الشفرة والنتائج والتعارضات. يجري تثبيت نسخة جديدة قبل الفحص الافتراضي؛ اختبار الراوتر القديم يستكمل التنظيف وB لم يبدأ. نتيجة Docker الخام محفوظة مع رفض تأهيلها بسبب المرجع؛ المرحلتان٥ و٦ مفتوحتان.'
replacement = '- ثُبتت هوية نسخة٢٠٦ الجديدة على آخر توثيق إداري دون تغيير الشفرة، قبل تجهيز الفحص الافتراضي الجديد. نتائج A القديمة محفوظة ولا يعاد تصنيفها تلقائياً؛ اختبار الراوتر يستكمل عمله وB لم يبدأ، والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(summary) == 1
text = text.replace(summary, replacement, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Claim PR206 current-main source cut before new default gate binding')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
carrier = git('rev-parse', 'HEAD').decode().strip()
bridge = d.metadata(git('ls-tree', '-r', '-z', carrier))
assert [name for name in rows if rows[name] != bridge[name]] == ['docs/HANDOFF.md']
(C / 'CLAIM_CARRIER.json').write_text(json.dumps({'head': carrier, 'frozen_source': SOURCE, 'only_HF_changed': True}, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'carrier': carrier, 'source': SOURCE, 'claim_sha256': hashlib.sha256((C / 'CLAIM.json').read_bytes()).hexdigest()}))

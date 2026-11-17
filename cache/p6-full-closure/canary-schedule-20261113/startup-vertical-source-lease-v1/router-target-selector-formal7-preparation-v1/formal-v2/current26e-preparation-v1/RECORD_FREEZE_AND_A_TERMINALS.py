from pathlib import Path
import datetime
import json
import re
import subprocess

C = Path(__file__).parent
P = C.parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
frozen = json.loads((C / 'FROZEN.json').read_text(encoding='utf-8'))
assert frozen['source']['head'] == '41a7dcedfafbb21a93f618e206925989a8153444'
native = json.loads((P / 'actual-sequential-full7-v1/armA/RESULT.json').read_text(encoding='utf-8'))
assert native['exit'] == 0 and native['qualified'] is False
assert native['finalization_errors'] == [{'qualification': {'type': 'RuntimeError', 'message': 'origin drift'}}]
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-freeze-and-a-terminals.md').write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT 26E SOURCE CUT CLAIM.' in line]
assert len(old) == 1
ack = old[0].split(' RootCodex01a187fc ACK ', 1)[1]
entry = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT 26E FROZEN / BOTH A RAW GREEN. '
    'New claimed source41a7dcedfafbb21a93f618e206925989a8153444 /treeb8a630efb05eee4eac333963ae540b37483fa6bd /2487 '
    'is materialized at .claude/worktrees/p6-target206-default-41a7dcedf; full RAW/index/HEAD before '
    'capture and empty initial tool-cache proof are complete (current26e-preparation-v1/FROZEN.jsonb20104dc). '
    'Source3 unchanged, currentmain/base26e, effective98%-handover amendment retained. Root integrated '
    'source3/current-doc review closed without findings at router-target-selector-integrated-batch-review-v1/RESULT.json8ab94341; '
    'runtime/current-reader join remains pending. New PG/tail/AFTER minimal bindings16051aeb/c50ce6f2/4586b5f8 '
    'and metadata/Git binding packetb88f4192 are prepared for Root review, NOT executed. Historicalba89 '
    'x86A rawGREEN1982PASS+approvedskip/receipta334 and native test2A rawGREEN1983PASS/no skips/receipta0b53f3f '
    'are terminal. Native original reports exact2487 pack, all5 steps0, removedtrue. Strict f4 results '
    'ea11bf9e/f3b2139d remain UNQUALIFIED solelyorigin drift; controller final RAW/metrics join still '
    'drains. Both B legs UNRUN. NEXT complete old terminal preservation, close current binding/input '
    'qualification, run new original DEFAULTFULL only after Root binding review, then qualified '
    'A-reuse/B packet; do not repeat passed A or relabel old workflow failures. All prior evidence '
    'and HF conflict stages retained; fixed tools/Fba89 untouched; .3 reservedP5; global sync unsafe; '
    'full5/6 OPEN. RootCodex01a187fc ACK ' + ack)
text = text.replace(old[0], entry, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | '
       'New41a7/b8a6/2487 frozenb201 onmain26e; source/docIR8ab943 closed. Newbindings pendingreview/noPG. '
       'Oldba89 A rawGREEN: x861982+approvedskip, native1983/no skips; strictea11/f3b2 remainoriginUNQUALIFIED. '
       'Controllerafterjoin pending; BsUNRUN. NEXT currentreader/defaultPG then approvedA-reuse/B, full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
summary = '- ثُبتت هوية نسخة٢٠٦ الجديدة على آخر توثيق إداري دون تغيير الشفرة، قبل تجهيز الفحص الافتراضي الجديد. نتائج A القديمة محفوظة ولا يعاد تصنيفها تلقائياً؛ اختبار الراوتر يستكمل عمله وB لم يبدأ، والمرحلتان٥ و٦ مفتوحتان.'
replacement = '- نجح A الخام على Docker والراوتر، مع حفظ رفض تأهيل سير العمل بسبب المرجع. ثُبتت نسخة٢٠٦ الجديدة وأغلقت مراجعة الشفرة والتوثيق؛ بقي تأهيل المدخلات والفحص الافتراضي الجديد ثم B وإكمال المراجعة والدمج. المرحلتان٥ و٦ مفتوحتان.'
assert text.count(summary) == 1
text = text.replace(summary, replacement, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Record PR206 current freeze, integrated source review and both A outcomes')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

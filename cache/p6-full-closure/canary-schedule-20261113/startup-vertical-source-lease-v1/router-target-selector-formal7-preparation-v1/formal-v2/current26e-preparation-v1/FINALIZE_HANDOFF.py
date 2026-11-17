from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

C = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
admission_path = C / 'root-final-component-admission-v1/RESULT.json'
assert hashlib.sha256(admission_path.read_bytes()).hexdigest() == '3b5da5fd28761e1442c9df55970d72d52eecaab379e34a21abca14784dfdd1a0'
assert json.loads(admission_path.read_text(encoding='utf-8'))['status'] == 'COMPONENT_ACCEPTED_READY_FOR_FINAL_HEAD_BRIDGE'
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
(C / 'HANDOFF.before-final-ready.md').write_bytes(raw)
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('ANSWER ') and 'PR206 CURRENT ALL RAW GATES GREEN / B ARCHIVE REPAIRED;' in line]
assert len(old) == 1
now = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT COMPONENT ACCEPTED / READY FOR VERIFIED MERGE. '
    'Root final integrated admission3b5da5fd accepts exact source41a7dcedfafbb21a93f618e206925989a8153444 / '
    'treeb8a630efb05eee4eac333963ae540b37483fa6bd /2487 on main26e25763635393fbf231bfbbd94b194acb3bc5be. '
    'Original3 source hashes and batch review remain unchanged. Current DEFAULTFULL8cfb6eb9 (raw525870cd), '
    'full AFTER1b7065d4 and readercef3befe are qualified on that cut. Required exact7 affected paths passed '
    'x86 A/B each1982PASS+one approved SI5 latency skip, native A.test2/B.test3 each1983PASS with no skips; '
    'Root A-reuse0e117c79 explicitly bridges only administrative HF/readme changes. Native source/runtime, '
    'removed directories, blank locks, stable data/venv and zero new OOM are verified; no owned test process remains. '
    'Original origin-failed workflowf849 and archive-failed workflow4cd7 remain historical UNQUALIFIED, '
    'unchanged. Short-path archive repairf532cbe4 and independent byte auditda7102bd close all3+6 copied '
    'artifact files; no test was replayed to repair bookkeeping. COMPONENT_EVIDENCE.json71f1523f binds27 '
    'reviewed JSON references. NEXT final HF-only exact-head bridge and READY.json, then Root-P5 checks '
    'the actual PR head and performs the ordinary verified merge. This final carrier changes HF only; '
    'executor owns no further source edits or active jobs. No global sync was run because the registered '
    'legacy-worktree privacy hold persists; direct branch push is verified, no mirror credit. Full5/6 '
    'remain OPEN and7-20 PAUSED; no3-heavy, production, LIVE orpaid acceptance. Owner '
    'RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji hands the ready component to Root-P5. '
    'CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117 ACK remains active; latest actual usage95%used/5%remaining, '
    'window10080min, below98%; no threshold stop was invoked. At98% hand all state to Claude85437152 '
    'with exact processes/claims/PR heads/receipts/next commands as the recorded user decision requires.')
text = text.replace(old[0], now, 1)
row = ('| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 ready to Root-P5 | '
       'COMPONENT ACCEPTED3b5da5fd on41a7/b8a6/2487, currentmain26e. DEFAULTFULL8cfb/AFTER1b706/readercef3; '
       'x86A/B1982+approvedskip, nativeA/B1983; A-reuse0e117, archive repairf532/IRda710. '
       'Originalworkflow failures retained. NEXT HF-onlyheadbridge/READY then Root-P5 verifiedordinarymerge; '
       'noactivejobs/globalunsafe-synchold, full5/6 OPEN. |')
text, count = re.subn(r'^\| P56 standalone router target selector \|[^\r\n]*', row, text, flags=re.M)
assert count == 1
old_summary = '- نجحت اختبارات A وB الخام، واكتمل فحص الملفات والتنظيف وحُفظ أرشيف B بالمسار القصير مع مطابقة الإيصالات. بقيت المراجعة المستقلة الأخيرة وحزمة المراجعة النهائية للدمج؛ الإخفاقات الأصلية محفوظة والمرحلتان٥ و٦ مفتوحتان.'
new_summary = '- اكتمل قبول مكوّن اختيار حاويات الاختبار في PR206: الفحص الافتراضي واختبارات A وB والمراجعة والتنظيف مؤهلة، والأرشيف مطابق. بقي التحقق من رأس الفرع والدمج المحقق لدى Root-P5؛ الإخفاقات الأصلية محفوظة والمرحلتان٥ و٦ مفتوحتان.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
history = ('\n\n### Historical PR206 verification checkpoints (superseded current state)\n\n'
    '- The ba89 cut retained DEFAULTFULL eec5 and full before/after input proofs. Its A legs passed, '
    'but external origin moved c187→4da→26e during the old formal workflow; f849/ea11/f3b2 stay UNQUALIFIED. '
    'Root reviewed the administrative-only documentation delta and explicitly admitted old A on the new cut through0e117.\n'
    '- The fresh41a7 cut reran DEFAULTFULL on current26e and completed the full AFTER input capture. '
    'B tests passed, but the new nested archive destination exceeded Windows MAX_PATH. Original4cd7 and '
    'per-leg archive failures remain unchanged; short-path repairf532 and independent byte auditda710 restore '
    'the complete artifact package without rerunning tests. Earlier input refusals, schema/dispatch refusals, '
    'HF stages and original current-state bytes remain under formal-v2 and current26e-preparation-v1.\n')
assert '### Historical PR206 verification checkpoints (superseded current state)' not in text
text = text.rstrip() + history
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
for args in (('add', '--', 'docs/HANDOFF.md'), ('commit', '-m', 'Mark PR206 component accepted and ready for verified merge')):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(W), *args], check=True)
print(subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD']).decode().strip())

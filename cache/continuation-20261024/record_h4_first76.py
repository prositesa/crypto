from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
receipt = cache / 'h4-execution/acceptance/first76.json'
assert hashlib.sha256(receipt.read_bytes()).hexdigest() == '2e2d3ca309e593505241809f477551876ac22f02789c7cd1d0280c9b0aba45d1'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: H4 FIRST76 BOUNDED KILLS ACCEPTED, no whole acceptance.
  Own20 exec35314/PID28460 TERMINAL EXIT0; independent runtime013d7949 CLOSED:20 genuine
  designated call kills (18 AssertionError+2 DIDNOTRAISE),14 green baseline groups,34 fresh PIDs,
  exact native origins/profile/JUnit/collection/mutant hashes and full1257 source/private restores.
  Novelty/source reviewc1dbf507 closed: the >=20 new risk-critical H4 obligation has concrete
  evidence, not donated old KR1/H3 credit. Five evaluator code-boundary kills retain safe
  verifier refusal; do not describe them as unsafe approvals. Four unexecuted candidates stay0.
  R10 exec64762/PID14236 TERMINAL EXIT0; independent runtime61da8454 CLOSED:56 actual causal
  reapplications,115 primary call failures(106AssertionError+9DIDNOTRAISE),48 green baseline
  groups/169distinct baseline cases/215executions,104 fresh PIDs. Original2SESSION-NS
  equivalents unexecuted0credit. BRAKE-TIE is normal-form-only; approvals/quantity.576/verifier
  controls reached before tuple-spelling mismatch, later fingerprint assertions not reached.
  Root bounded kill table h4-execution/acceptance/first76.json SHA2e2d3ca3 contains exact IDs,
  source/mutant hashes, actual log references, independent receipt pins and scope limits.
  Source0431127/1257 remains unchanged; no runtime/product/grant/profile/ledger/limit edit.

  ACTUAL remaining native job: R9-0431127 PID23456/exec66056, bundle5b9ede4f,
 130eligible rows,10equivalents0credit,071/076BLOCKED for H2 per_unit native-domain proof.
  Read terminal launchers/R9-0431127-result.json before launching anything; handoff_audit owns
  read-only raw audit. Old OWN20/R10 running checkpoints are superseded; never relaunch them.
  Remaining-reviewed bundle1640eb01 is PREPARED NOT RUN:110 originals preserved,94unique
  eligible full-byte edits,4shared-payload aliases with union oracles0extra count,8exact MV14c
  report duplicates0credit,4CTX semantic-call exception-policy debt BLOCKED. kr4 independently
  reviews dedup/union only. R0-R8 normalized174eligible/32BLOCKED, no native execution yet.
  R11 original468+41 exclusions preserved:11C2 eligible; remaining457 actual-oracle review
  continues in a new frozen extension. Two C3 valid-input ValueError regressions are semantic
  call-exception policy concerns, not import faults; no new tests to satisfy tool wording.
  NEXT finish R9 raw result/audit, release reviewed unique remaining packs, close genuine
  unresolved semantics without repeated successful tests. H4 other rows/full table/gate and
  final V twice/ARM/thorough/scope, SI1/production3facts/user commands remain OPEN.
'''
arabic = '- 2026-10-24، تقدمH4 فعلي:اعتمدت مراجعة مستقلة كشف20تحويرًا جديدًا و56من تحويراتR10 المطلوبة بالخطة، مع استعادة الملفات كاملة.إصلاحات التكامل السابقة234نجاحًا محفوظة ولا تُعاد.حزمةR9 جارية؛بقيةH4والقبول النهائي للمرحلة4مفتوحان.\n'
message = cache / 'h4-execution/first76-message.txt'
message.write_text('docs: accept first 76 causal H4 kills and record remaining execution\n', encoding='utf-8')
record = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'H4 FIRST76 BOUNDED KILLS ACCEPTED' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    heading = '## ملخص للمستخدم (Arabic summary for the user)\n'
    text = text.replace(heading, heading + '\n' + arabic, 1)
    old = next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text = text.replace(old, '| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | Bounded76 accepted (20new+56R10), independent runtime reviews/source1257 unchanged. Own20/R10 terminalclosed; R9 PID23456/exec66056 active130rows. Other reviewed packs notrun; blockers/full kill table/H4 gate/V pending. |', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    record.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST H4 first76 independently accepted' not in text
memory.write_text(text + '\n\n2026-10-24 LATEST H4 first76 independently accepted onimmutable0431127/1257.\nOwn20actual20newkills/14greenbaselines/34freshPIDs, peer013d7949 CLOSED; own20noveltyc1dbf507.\nR10actual56reapplykills/48greenbaselinegroups/104freshPIDs, peer61da8454 CLOSED;2equiv0credit,\nBRAKE-TIE normalformonly. Rootkilltableacceptance/first76.json2e2d3ca3; fullrestores/sourcepins.\nExec35314/PID28460 and64762/PID14236 CLOSED EXIT0: NEVER relaunch, noneoftheseiswholeH4acceptance.\nR9actualRUNNINGPID23456/exec66056 bundle5b9ede4f130ready10equiv2blocked; readterminalreceiptfirst.\nRemainingbundle1640eb01 PREPAREDNOTRUN94uniqueedits/110originrows,4sharealiases+8reportdupes0,\n4CTXsemanticcallpolicyblocked; kr4reviewdedup. R0-R8prepared174ready32blocked0run. R11extension\nreviewsunreviewed457; C3ValueError semanticregressionsareNOTimportinfra, noforcedtestrewrites.\nH4othertables/blockers/gate and finalV/SI1/productionfacts/usercommandsremainOPEN.\n', encoding='utf-8', newline='\n')
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
old = '- جُمعت PR11/12 في فرع التكامل PR9 دون تغيير بصمات ملفاتها. H4 محجوز الآن: إعادة التحويرات\n  التي تنص عليها الخطة وإضافة20جديدة على الأقل، ضمن حزم Linux معزولة واستعادة دقيقة.'
new = '- جُمعت PR11/12 في PR9 دون تغيير بصماتها.بدأH4 فعليًا:20تحويرًا جديدًا و56إعادةR10\n  كُشفت واعتمدت بمراجعتين مستقلتين في نطاقها،مع ثبات1257ملفًا واستعادة دقيقة.حزمةR9جارية؛\n  بقية القوائم والحالات غير المحسومة وبوابةH4والقبول النهائي باقية.لا تُعاد الحملات المغلقة.'
assert text.count(old) == 1
roadmap.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
(cache / 'h4-execution/first76-checkpoints.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)

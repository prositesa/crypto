from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
integration = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
out = cache / 'linux-archives/P4-INTEGRATED'
cancel = json.loads((out / 'whole-cancellation-result.json').read_text(encoding='utf-8'))
assert cancel['docker_stop_exit'] == 0 and cancel['source_unchanged_after_stop']
arm = json.loads((out / 'arm64-P4-INTEGRATED-ARM-result.json').read_text(encoding='utf-8'))
assert arm['exit'] == 1 and arm['source_unchanged']
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: integrated1f ARM terminal RED851PASS/75FAIL/0skip,
  all75 failures in test_determinism.py pinned output bytes (wrapper76findings). Raw retained,
 1255sourcepins unchanged. ONE firstfailednode also actualFAIL on native x64 with EXACT same
  actualhashes, input/policy/derived hashes still identical. Decision APPROVED_CLIPPED, qty15,
  reasons/binding and independentverify unchanged before hashassert; no architecture fault shown.
  Old0525 outputs match originalgoldens. Bounded semantic leafdiff shows only positioncount
  utilization VENUE row: used17->3, headroom-11->3 atlimit6 inbothcases; dependenthashes follow.
  RK-S4b PLAN864 defines distinctsymbols, H2 correctly reports2existing+1new rather thanqty15.
  Existing H2 arithmetic167 independently counts3; no poolcost or quantity/leverage delta.
  Root CLAIMS ONLY integration tests/unit/risk/test_determinism.py for justified10hashliterals
  plus explicit literalcount3/limit6/headroom3 oracle after strictleafwhitelist review. Preserve
  allinput/policy/derivedpins and originalrawRED; no production/ledger/policy edits. handoff_audit
  independently reviews finaldiff before targetedfailedcases/nativeARM. Never blindregenerate.
  Known-failing fullgatePID34204 explicitlyCANCELLED after freshCIMargv and ONLY verified A/B
  container/source/label proofs; parent95644 terminal4294967295,1255pinsunchanged,0acceptance.
  P4-INTEGRATED/whole-cancellation-{request,result}.json preserveswhy; tools/rawpartial retained.
  OldR14thorough continues; P5native10000PASS proof reused. KR6newpublicfiles proceed separately.
  NEXT close pins against independently justified count correction, failed/affected nativechecks
  and currentARM, then launch authoritative fullgate only after those green. PhaseapprovalOPEN.
'''
for folder in (root, integration):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'integrated1f ARM terminal RED851PASS/75FAIL/0skip' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| Coherent phase4/venue integration review |'):
            lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration PR9 | Frozen1f ARM RED851/75 allpinned outputbytes; firstx64node sameFAIL. Intendedcount report17->3 proven; root owns only justified test_determinism pins+numericoracle, independentreview next. Whole deliberatelycancelled/sourceunchanged, notapproval. |'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
message = cache / 'determinism-claim-message.txt'
message.write_text('docs: preserve integrated ARM red and claim justified count pin repair\n', encoding='utf-8')
for folder, branch in ((root, 'claude/project-status-remaining-dd262f'), (integration, 'codex/phase4-integration')):
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only')
    assert git('status', '--porcelain=v1') == 'M docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=folder, check=True)
    print(branch, git('rev-parse', 'HEAD'))
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
text = text.replace('  أعيدت قراءتها دون تشغيل الاختبار ثانية. بوابة شاملة واحدة وARM للمصدر الحالي جاريان.',
                    '  أعيدت قراءتها دون تشغيل الاختبار ثانية. ARM الحالي RED:851نجاحًا و75اختلافًا\n  في بصمات النتائج بعد تصحيح عدّ الصفقات17إلى3؛ يجري إصلاح البصمات مع مرجع عددي مستقل.\n  أوقفت بوابة هذا المصدر بعد إثبات الخطأ نفسه في حالة Linux واحدة؛ النتيجة محفوظة بلا قبول.')
roadmap.write_text(text, encoding='utf-8', newline='\n')
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST integrated1f ARM RED851/75' not in text
text += '''

2026-10-24 LATEST integrated1f ARM RED851/75/0skip, all75determinism pinbytes. Native x64 first
node alsoFAIL samehashes. Inputs/policy/derived unchanged; qty15/decision/reasons/verifyTRUE.
Read-only old0525 oracle matches oldPINNED; ONLY semanticnumeric deltaVENUE openpositions used17->3,
headroom-11->3 atlimit6. RK-S4b distinctsymbols and existingH2countoracle require3; hashcascadefollows.
Rootclaimed integration test_determinism.py ONLY justified10literalpins+explicit3/6/3numericoracle,
independentstrictleafreview beforeedit/acceptance. NO blindregeneration, no production/policypatch.
Currentwhole34204 cancelled deliberately after x64sharedproof/freshPIDargv+exactA/Bids+sourcepinproof;
95644 terminal4294967295/sourceunchanged/0acceptance, receipts P4-INTEGRATED/whole-cancellation-*.
OldR14thorough22320stillrunning, P5native10kpassesproofreused. KR6offlinefoundation claimed/synced
a559branch, assignedkr4 onlynew2modules/tests, nofinancialfiles. NEXT justifiedpins+failedaffected
native/ARM thenoneauthoritativefullgate, followHANDOFF and allrawRED; currentphaseNOTaccepted.
'''
memory.write_text(text, encoding='utf-8', newline='\n')

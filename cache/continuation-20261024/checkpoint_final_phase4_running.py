from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, text=True, encoding='utf-8').strip()

assert git('branch', '--show-current') == 'claude/project-status-remaining-dd262f'
assert not git('diff', '--cached', '--name-only')
assert 'docs/HANDOFF.md' not in git('diff', '--name-only').splitlines()
path = root / 'docs/HANDOFF.md'
before = path.read_text(encoding='utf-8')
marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: final coherent Phase4 source dddaf3b505 frozen; gates running.
  Delivery PR9 .claude/worktrees/codex-phase4-integration / codex/phase4-integration is CLEAN,
  dddaf3b50576d68acd9c160b73c90c92e42835b2 pushed. ImmutableP4-R12-FINAL1278 files,
  manifest3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783,
  ZIPfeaeb1b092ab53feddee3bfd2d1056b72820fb2da08d43cf31de2ba6e6a537ab.
  KR12native84 +original14 causal mutations accepted into first1005/08504c29, no oldreruns.
  Clock two corrected native invalidation cases PASS/13.53s/all1278exact, receipt64b33abec;
  unavailable source remainsCLI4, supported SystemClock identities/ages unchanged. Historical
  unsupported custom-clock trials retained0full-previewacceptance, not literalexpiryproof.
  Meter native16PASS/1.60s/0fail/skip, all1278source exact7afc; receiptca99b3257.
  Finalbudgetfa6773b0 byteexact; no quota/Snapshot/_Charge change, Ticket four positionalABI.
  Actual unwrapped public CHECK FINAL completed native147.2s, realREJECTED/CLI1/ASCII,
  native lifetimeweight56 sampled AFTER hub/resources teardown; original below40 EXPECTATION
  NOT MET, not silently greened or turned into a quota. Resultcce277ac3450b09331bb7832049bfb7cb7a84e72a70e95effe229b332a30d78a.
  Rawshows3missing production facts +TIMEOUT listing/schedule/klines/depth; no approval or
  production readiness claimed. Original A70CLI4/119.4s/noverdict/UNKNOWNweight stays intact.
  Finalbatch source/runtime review ab1ccea0/1b803b61 finds no new source blocker; original
  H4-obligation disposition publication/rebind stillbeingsealed, no fakecount1005/1031.
  A70arm64 actualGREEN1102/loge4b5bbd6 retained with finalsource-only scopeapplicability.
  RUNNING final SAMEddd source gateP4-V1-FINAL session74198 andP4-V2-FINAL88293 under
  P4-R12-FINAL (process/result/logjson there). A70oldV1 session52697 and current40property
  thorough23033 continue unchanged; read actual terminal receipts before any restart.
  Latest user policy: NO per-slice review waits; ONE final integrated batch before verified
  assistant merge. Permanent GitHub auto-merge unavailable/readbackfalse; do verified merge
  directly when required acceptance passes, no routine permissionquestion. PR9stillDRAFT,
  main270653e7 unchanged; PR10foundation/PR13KimiPhase6 remain independent open work.
  NEXT consume actual finalpair/thorough40x10000 +completeobligation disposition/finalbatch,
  accurate report/formal fiveboolean phase-exit record, then verifiedPR9merge+sync. Phase4OPEN.
'''
assert 'final coherent Phase4 source dddaf3b505 frozen; gates running.' not in before
after = before.replace(marker, marker + block, 1)
oldrow = next(line for line in after.splitlines() if line.startswith('| P4 R12 whole-run weight meter |'))
newrow = '| P4 R12 whole-run weight meter | win-naji; Codex01a16a93 ROOT / handoff_audit; PR9 | FOCUSED GREEN native16/ca99b3257; source fa6773b0, final consumer dddaf3b505 after hub/resources teardown. Actual whole-run56, below40 expectation unmet. Final gates/batch OPEN. |'
after = after.replace(oldrow, newrow, 1)
summary_marker = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
summary = '- 2026-10-24: ربطKR12 واختباراته انتهيا، وإصلاح الساعة والقياس نجح في2+16حالة. الأمر الفعلي أصدر رفضًا ووزن56، أعلى من التوقع40. ARM1102ناجح؛ بوابتا المصدر النهائي واختبارات الخصائص والمراجعة الرسمية والدمج باقية. المرحلة4مفتوحة.\n\n'
assert after.count(summary_marker) == 1
after = after.replace(summary_marker, summary_marker + summary, 1)
assert path.read_text(encoding='utf-8') == before
path.write_text(after, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=root, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', 'docs/HANDOFF.md', '-m', 'docs: hand off frozen final phase4 gates and actual public verdict'], cwd=root, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'claude/project-status-remaining-dd262f'], cwd=root, check=True)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
old_memory = memory.read_bytes()
append = '''

2026-10-24 LATEST ROOT: PR9 frozen finaldddaf3b50576d68acd9c160b73c90c92e42835b2,
P4-R12-FINAL1278files manifest3a0e759c/ZIPfeaeb1b0. KR12source0691 integrateda70,
native84+original14causalmutants acceptedfirst1005/08504c29 (bounded, not phaseacceptance).
Guard174/INDEP02 realnativeq15/FakeGuardG6 proofs retained. Finalcore13/18guardpins unchangedA70;
source/runtimebatchreviewsab1ccea0/1b803b61 support sourceboundA70ARM1102GREEN reuse.
Clockfix genuineowned refresh_once whenNone; corrected supportednativeinvalidate2PASS64b33abec,
not literalexpiry/unknownactualA70initialcause. Originalunsupportedcustomclocktrials retained0.
Native lifetimebudget16PASSca99b3257 on7afc, byteexactfa677 final; no quota/window/Snapshotchange.
Actual final public nativeCHECK CLI1 realREJECTED/ASCII147.2s/lifetime56 AFTER teardown,
resultcce277ac; expectedbelow40 NOTmet, neverclaimbelow40orproductionready. Threeproduction
gaps+listing/schedule/klines/depthTIMEOUTs printed. OriginalA70CLI4/UNKNOWN unchanged.
RUNNING final SAMEddd gateP4-V1-FINAL74198 +P4-V2-FINAL88293; process/result/log inarchive.
A70oldgate52697 and40propertythorough23033 continue: readterminalbeforeanyrestart.
Final sourcebatchno newcodeblocker; fulloriginal1031obligation disposition/rebind stillpublishing,
not1005+26 arithmetic. Finalpair/thoroughactual10000each/batch/report/formalexit+mergeOPEN.
NEW USER REVIEWPOLICYreadme895: cancel per-slice review blocking; ONE final integratedreview
beforemerge, continue fromexistingwork withoutnewpeerwait/oldpassedcampaignreplays.
Userauthorizes VERIFIEDassistantmerge withoutnewpermission; permanentAllowauto-merge readback
false/privateplan, so directverifiedmergewhenGREEN. PR9DRAFT; main270653e7; duplicate5/6/7/8/11/12
closedpreserved; PR10partialKR6/PR13KimiPhase6 independentopen. No router/LIVE. See newestHANDOFF.
'''.encode('utf-8')
assert b'LATEST ROOT: PR9 frozen finaldddaf3b505' not in old_memory
assert memory.read_bytes() == old_memory
with memory.open('ab') as stream:
    stream.write(append)
print(json.dumps({'canonical_head': git('rev-parse', 'HEAD'), 'shared_memory_updated_in_place': True, 'delivery_source_changed': False, 'phase4_complete': False}), flush=True)

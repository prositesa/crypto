"""Close focus in the existing HANDOFF/SAME2 and claim one original whole gate."""
import hashlib
import json
import subprocess
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
pins = {'actual2-focus-completed-root-review-v1.json': 'd761d21105f1b51a85647471d968832a75d588464fc0dcd70c0a1020e66170a5',
 'actual-focused-independent-completed-peer-r11-v1.json': '624b648329bee4b95c68c159175945015467edaf71d24fb62816181bcd535692'}
assert all(sha(H / n) == d for n, d in pins.items())
f = load(H / 'actual2-focus-before-root-v1.json')
assert all(sha(R / n) == d for n, d in f['pins'].items())
assert all(sha(Path(n)) == d for n, d in f['shared_memory_pins'].items())
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == f['head']
assert git('status', '--porcelain') == f['status']
hf = R / 'docs/HANDOFF.md'
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index, topic = memory / 'MEMORY.md', memory / 'project_ai-trader-desktop.md'
before = {str(p): sha(p) for p in [hf, index, topic]}
text = hf.read_bytes().decode()
anchor = '## ملخص للمستخدم (Arabic summary for the user)'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n\n- 2026-10-22: أُضيفت أداة تدقيق سجلات المعايرة واختبارها؛ الاختبار الفعلي\n  نجح في78 حالة (74 للأداة و4 لقواعد المشروع) وأُغلقت مراجعتان للنتائج.\n  التالي البوابة الشاملة؛ لم تُفعّل معايرة أو تعلّم تشغيلي بعد.\n  GitHub متزامن؛ آخر فحص نشر لم يجد ملفات تنتظر النسخ على الراوتر.\n', 1)
now = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert text.count(now) == 1
entry = '''

- 2026-10-22 SAME root01a16039 COHORT ACTUAL2 FOCUS DUAL-CLOSED/WHOLE CLAIM.
  Claim published main7704e440/SYNC0 before exact2 copy. New L0 source69c9237f
  and test2d5f3186 adopted byte-exact; all prior982 files unchanged. Original
  normal Linux legB R11-RECORDED-COHORT-FOCUS-B/run0001 EXIT0:78PASS,0FAIL/
  skip/deselect/collection errors, uniquevv78=NEWmodule74+4actual global
  CLK/HYG/scope/no-code-noqa. Freeze0e73c323/hostb89080ed/rootd761d211/
  independent624b6483 CLOSED actual984/SAME2/whole985/hash-onlyClaudeextra/
  HEADorigin7704/status2untracked exact. Originalimageb04f/Python3.14.8/
  ledger0e2b/locks/baseline41f3 exact. _single has no successful3phase/XML or
  per-container image receipt; no such credit invented. New69c actual74 is
  observed here, not transferred from oldcache4b68's74. Old REDs immutable.
  NEXT commit exact2+thisHF/SAME2 and normalSYNC, then ONE original normal
  gate --label R11-RECORDED-COHORT-CANONICAL. Whole root+different-peer closure
  required before bounded2 acceptance or subsequent actual/HF/SAME2 edits.
  Pure submitted recorded GENESIS/head/join/conflict/coverage evidence audit
  only; TIMING/CLI_MAJOR remain UNQUALIFIED. No eligible rows/n_eff/fit/
  activation/Autopsy/Lessons/Champion/scoring/sourceClockUTCtruth/economics.
  Prior FACTS9 whole24625 accepted, fullR11/69/18P/ENTRY/SI3/orders/protection/
  providers/nativeClock/UTC/operationalLE/financialauthority still incomplete.
  Parallel cache prep: B8v2continuation metadata root0ab4bee3/peerd37cbdc6
  CLOSED source/staticpair3fa4/b840; NO runtime yet. Fresh3+old63union66,
  other3full66 forecast201; no single66AMD-A claim. Causal6 metadata
  root4ee9005b/peerfd367824 CLOSED; root-only path/inverse STOP scripts
  preserved, no source/harness change/runtime. Freshactualguard after this
  checkpoint required (filtered983,total984), old981/head84ef invalid now.
  DurationSCOPEstage prep0bd32cde/peer664f72b2 ready, exact2ARMSCOPE only,
  13flush fences/no newhashpass/noClockprobe/no300/5srelax. Still no runtime
  or diagnosed cause; old46each/3RED retained. No actual B8 CFE-S01 waiver.
  Router remains SSH-unreachable/away, Git normalSYNC0. Original16manifest
  directhash/nothingtodeploy observation retained; no router writes/restarts.
  Root sole actual/HF/SAME2/git writer, same main/shared project memory.
'''
text = text.replace(now, now + entry, 1)
lines = text.splitlines(keepends=True)
changes = {
 '| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) |': '| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) | SAME win-naji/Codex01a16039; disjoint cache helpers | ACTIVE SAME. ActualL0cohort2 focused78GREEN duald761/624b; wholeclaimnext. B8v2metadata0ab4/d37c +causal6metadata4ee9/fd36 ready NO runtime/CFEopening; durationSCOPEprep0bd3/664f ready noexecution. No operationalLE/economics. |',
 '| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) |': '| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) | SAME win-naji/Codex01a16039-a535-7ca0-9f5f-3036fa31388a; root sole actual writer | ACTIVE COHORT2FOCUS78 duald761/624b CLOSED; exact2+HF/SAME2commit/SYNC thenONEoriginalwhole R11-RECORDED-COHORT-CANONICAL. Priorfundingwhole24625accepted; fullR11/69/18P/ENTRY/nativeClock/UTC/operationalLE/financial authority incomplete. |'}
for prefix, replacement in changes.items():
 hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]; assert len(hits) == 1
 i = hits[0]; ending = '\r\n' if lines[i].endswith('\r\n') else '\n'
 lines[i] = replacement + ending
hf_bytes = ''.join(lines).encode()
index_bytes = ('- [AI trader desktop app](project_ai-trader-desktop.md) - SAME actualcohort2 source69c/test2d5f focused78 duald761/624b; commit+SYNC thenoriginalwhole. B8continuation/causal6 +durationSCOPE metadata ready, NO runtime; routeraway (2026-10-22)\n'.encode() + index.read_bytes().split(b'\n', 1)[1])
topic_bytes = topic.read_bytes() + ('\n\nSAME2026-10-22 root01a16039 COHORTACTUAL2FOCUS CLOSED: claimmain7704/SYNC0 before2copy, actualsource69c9237f/test2d5f3186+old982unchanged. OriginalnormalB R11-RECORDED-COHORT-FOCUS-B/run0001 observed78PASS=NEW74+global4/noothers, freeze0e73/hostb890/rootd761/peer624b exactactual984/SAME2/whole985/hashonly/headorigin7704/status2untracked. No invented3phase/XML/_singleimage telemetry; originalimage/locks/ledger0e2b/baseline41f3 exact. NEXTcommit2+HF/SAME2/SYNC thenONEoriginalwhole R11-RECORDED-COHORT-CANONICAL;bounded2acceptance onlydualwholeGREEN. PureL0submittedrecordedGENESIS/head/join/conflict/coverageauditonly/TIMING+CLI_MAJORUNQUALIFIED; noLE/eligiblecohort/n_eff/fit/scoring/activation/sourceClockUTCtruth/economics. FullR11/69/18P/ENTRY/SI3/orders/protection/providers/nativeClockUTClearningincomplete. B8v2continuationmetadata0ab4/d37c+sourcepair3fa4/b840 readyNO runtime;fresh3+old63union66NOTsingle66,other3full66/fresh201FORECAST. Finitecausal6metadata4ee9/fd36 CLOSED/rootreviewerpath+BC03deleteinverseSTOPspreserved;6snapshotsnotexecuted. DurationSCOPEstageprep0bd3/peer664f readyexact2ARM/noextra981hashpass/13flush/300and5sunchanged/old46each3REDretained;causeUNPROVEN/no runtime. Anynewprivatejobfreshguardaftercheckpointfiltered983/total984/newhead/SAME2;old981head84efnotreusable. RouterawaySSHunreachable/GitSYNC0/prior16manifestmatchesnothingtodeploy/no routerwrites. Rootsoleactual/HF/SAME2/gitwriter/samemain/sharedmemory.\n').encode()
assert all(sha(Path(n)) == d for n, d in before.items())
hf.write_bytes(hf_bytes); index.write_bytes(index_bytes); topic.write_bytes(topic_bytes)
out = H / 'actual2-focus-checkpoint-and-whole-claim-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'FOCUS_DUAL_CLOSED_EXACT2_AND_WHOLE_CLAIM_READY_TO_COMMIT_SYNC',
 'focus_review_pins': pins, 'candidate_pins': f['candidate_pins'], 'head_before_commit': f['head'],
 'HF_and_SAME2_after_pins': {str(p): sha(p) for p in [hf, index, topic]},
 'whole_label': 'R11-RECORDED-COHORT-CANONICAL', 'no_new_user_product_decision': True}, indent=2) + '\n').encode())
print(json.dumps({'checkpoint_sha256': sha(out), 'tracked_diff': git('diff', '--name-only'), 'status': git('status', '--porcelain')}))

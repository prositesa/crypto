"""After all terminal reviews close, update only the existing HANDOFF and SAME2."""
import hashlib
import json
import subprocess
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
B = H.parents[1] / 'actual-b8-owner-cache5-v1'; F = B / 'finite-causal6-v1'
D = R / '.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1'
N = R / '.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
wr = H / 'actual2-whole-completed-root-audit-v1.json'; wp = H / 'whole-independent-completed-peer-r11-v1.json'
assert load(wr)['whole_green_component_acceptance_eligible'] and load(wp)['acceptance_eligible']
fixed = {B / 'runtime-continuation-completed-root-review-v2.json': '113fd26e700e71b57e35bf9e91bc11d796828b16dbb38da7cf4e66549e9abce9',
 B / 'continuation-runtime-completed-independent-peer-r11-v2.json': '25ef9d3cd49695abc517589b2f118da5d731d74f1d590eabad489d613fd05b22',
 F / 'six-once-only-first-oracle-observations-root-v1.json': 'ca75117559c4e24b10f07113cea4c117cd349a4799e9773b2dd71eacad6157f2',
 F / 'continuation-v3/runtime-completed-root-review-v3.json': '974a4092cfe2c409f8685dca360111a4faceedbac7eea415d8195fade0a80788',
 F / 'continuation-v3/completed-execution-independent-peer-linux-01a16039-v3.json': '1fc0725848263912ae592ca95b26294808a7e4b00cb447bae99ec30bc4cab330',
 D / 'scope-stage-runtime-RED-completed-root-review-v1.json': 'e059dce53d75f438c572b2502756414c81890a07653a39b12e22251cfbbca038',
 D / 'scope-stage-runtime-completed-independent-execution-peer-r11-v1.json': '0064f8c5958a048bf99f6ce2fa5008a8e755fe3a564b3e5a748f023349e16db8',
 N / 'funding-native-provenance-cutset-v1/defining-birth-seal-handoff-addendum-independent-r11-v1.json': '1a9bed9ec8d4b50c5b47a8f72b22df5314f511dbb8e8021305350f61e8f08f90',
 D / 'scope-stream-source-complexity-diagnosis-worker-v1.json': '792697bc16f4bde9f2408b8746fa61b03337cc257a27d5cb656204ab38a0802d'}
assert all(sha(p) == v for p, v in fixed.items())
freeze = load(H / 'actual2-whole-before-root-v1.json')
assert all(sha(R / n) == v for n, v in freeze['pins'].items()) and len(freeze['pins']) == 984
assert all(sha(Path(n)) == v for n, v in freeze['shared_memory_pins'].items())
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] and not git('status', '--porcelain')
summary = load(R / '.cache/linux-gate/R11-RECORDED-COHORT-CANONICAL/run-0001/summary.json')
counts = summary['counts']; assert counts['pytest-A']['passed'] == counts['pytest-B']['passed']
passed = counts['pytest-A']['passed']
hf = R / 'docs/HANDOFF.md'; memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index, topic = memory / 'MEMORY.md', memory / 'project_ai-trader-desktop.md'
before = {str(p): sha(p) for p in [hf, index, topic]}
def raw_recipe(name, raw, commit):
 canon = raw.replace(b'\r\n', b'\n'); assert b'\r' not in canon
 offsets = []; ci = 0; i = 0
 while i < len(raw):
  if raw[i:i+2] == b'\r\n': offsets.append(ci); i += 1
  ci += 1; i += 1
 rebuilt = bytearray(canon)
 for offset in reversed(offsets): rebuilt[offset:offset] = b'\r'
 assert bytes(rebuilt) == raw
 out = N / name; assert not out.exists()
 out.write_bytes((json.dumps({'path': 'docs/HANDOFF.md', 'main_commit': commit,
  'raw_sha256': hashlib.sha256(raw).hexdigest(), 'canonical_LF_sha256': hashlib.sha256(canon).hexdigest(),
  'raw_bytes': len(raw), 'CR_before_canonical_LF_offsets': offsets,
  'exact_reconstruction_verified': True, 'no_second_active_handoff_copy': True}, indent=2) + '\n').encode())
 return out
oldrecipe = raw_recipe('cohort-whole-epoch95036-HF-raw-recovery-root-v1.json', hf.read_bytes(), freeze['head'])
text = hf.read_bytes().decode()
arabic = '## ملخص للمستخدم (Arabic summary for the user)'; now = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert text.count(arabic) == text.count(now) == 1
text = text.replace(arabic, arabic + f'\n\n- 2026-10-22: البوابة الشاملة لأداة تدقيق سجلات المعايرة GREEN بمراجعتين،\n  مع{passed:,} نجاحًا لكل مسار والديون القديمة المطابقة. اكتملت اختبارات\n  B8 المعزولة (201 حالة جديدة)؛ تفعيل B8 والتعلّم التشغيلي لم يكتمل بعد.\n  تشخيص ARM بقي RED؛ النتيجة محفوظة دون رفع المهلة أو احتساب نجاح جزئي.\n  آخر فحص نشر ناجح لم يجد ملفات تنتظر النسخ على الراوتر؛ SSH غائب حاليًا.\n', 1)
entry = f'''

- 2026-10-22 SAME root01a16039 COHORT2 WHOLE DUAL-CLOSED/BOUNDED ACCEPTED.
  main95036b51 exact source69c9237f/test2d5f3186; ordinary original gate
  R11-RECORDED-COHORT-CANONICAL/run0001 GREEN with{passed}PASS each leg,
  known5FAIL+3collect/115skip/6mypy exact, ledger0e2b/baseline41f3/imageb04f/
  lockedtools unchanged. Root{sha(wr)[:8]}/independent{sha(wp)[:8]} CLOSED
  actual984/SAME2/whole985/hash-onlyClaudeextra/HEADorigin95036clean beforeafter.
  Focus78=NEW74+4globalarch closed earlier d761/624b; no oldcache74 transfer.
  Bounded pureL0submittedrecorded GENESIS/head/join/conflict/coverage audit2
  accepted ONLY; TIMING+CLI_MAJOR remainUNQUALIFIED. No eligiblecohort/n_eff/
  fit/scoring/activation/operationalAutopsy/Lessons/Champion/sourceClockUTCtruth/
  financial authority. Prior FACTS9 accepted; fullR11/69/18P/ENTRY/nativeClock/
  UTC/nonflat/orders/protection/providers/SI3/LE/economics remainINCOMPLETE.
  B8continuation epoch1792662468954753300 all4GREEN root113fd26e/peer25ef9d3c:
  fresh3/66/66/66=201actualcases603completephases/vv/hooks/XML exact; AMD-A
  old63+fresh3 disjoint66 across epochs NOTsingle66run. Source-v2/frozen29/
  runtime30/actualfiltered983/SAME2/head95036 exact; all4ownednames absent.
  Actual trader.agent.brain/CFE-S01 stillNONCLEAR; no actual B8/B7/delivery/
  qualified Clock/provider/phase authority. Original first65RED remainsRED.
  Finite6 all selectedcases executedONCE across3epochs; aggregateca751175
  joins root+differentpeer closures. Officialkills ONLY03/04/05=3, original
  official0 for01/02/06 retained/all3terminalsRED. All6 plannedfirstoracles
  observed but NOT6officialkills or laterassertcredit. Nativepytest text
  variants reject classliteral/classrepr/prefix assumptions; diagnosed and
  immutable. No remainingunstarted finitecase, no baseline/BC01/02/06 rerun.
  v3root974a4092/peer1fc07258/diagnosisb759808e closed4cases12phases/4absence.
  Dscope-stage epoch1792664267269334200 root e059dce5/peer0064f8c5 CLOSED RED:
  ARM-A timeout124/hard300/host303.059 includingcleanup;0vv/completephase/
  XML/proof, Bnotrun. Only PYTEST_ENTER fence/collected1; no pytest return.
  Original120s faulthandler sample scope.py920 _stream_findings is a sampled
  point, NOT causal latency/loop/performance proof. Kill0/query0/ownedabsent,
  private981/actualfiltered983/SAME2/head exact; retained46each NO47union.
  No source/policy/config/300/product5srelax or actual SI3 acceptance.
  Scanner source-only diagnosis792697bc identifies repeated typework/nested
  Add folding complexity; no measuredcause. Cache-only bounded2 prototype
  under D/scope-stream-cache2-v1 was authorized PREPONLY, never actual edits/
  scanner imports/runtime/benchmarks; inspect its finalpacket or countermodel
  before any later source/static/functional grant. Preserve finding order,
  subclasses/dynamic aliases, all original laws/controls; no allowlist waiver.
  KCF addendum1a9bed9e: BIRTH-HANDOFF01 original seal custody remainsOPEN;
  currentalias/getter cannot selfauthenticate definingbirth. 23 lowerbound
  NOTsufficiency or implementationgrant; preloadedunanchored native route
  unavailable, genericFACTS9 legal. No copied validator/probe/Clock/418429/
  budgetrefund/cleanup changes. Existing20filecandidate stillBLOCKED.
  Router currentSSH unreachable/away; last16directmanifesthashes matched,
  ordinarydeploydryrunEXIT0 nothingtodeploy. No router writes/restarts/new
  account/model calls. DeepSeek15s runtime/version readiness stillunaccepted,
  live router performance waits home network. Other RC-KR2 session untouched.
  NEXT commit this HF/SAME2+normalSYNC, finish selected publication audit.
  Reuse this acceptedwhole/focus/B8/finite/heldauth98x4/oldproofs; no completed
  functional reruns without new source/failure/concrete concern. Continue
  SAME R11 from bounded scanner PREP or native birth-owner barrier, no phase
  opening/second checkout/memory. Root soleactual/HF/SAME2/git writer.
'''
text = text.replace(now, now + entry, 1)
lines = text.splitlines(keepends=True)
updates = {
 '| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) |': '| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) | SAME win-naji/Codex01a16039; disjoint cache helpers | ACTIVE SAME. Cohort2 originalwhole GREEN dualclosed/BOUNDEDaccepted; B8cachefresh201/603 dual113f/25ef; finite6once official3kills+3metadatazero/REDretained. ActualB8/CFE/LE incomplete; no economics. |',
 '| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) |': f'| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) | SAME win-naji/Codex01a16039-a535-7ca0-9f5f-3036fa31388a; root sole actual writer | ACTIVE SAME. Cohort2whole{passed}each dualGREEN/BOUNDEDaccepted; originalknown debts unchanged. DstageRED0/retained46each, scanner2cachePREPonly; KCFBIRTH-HANDOFF01open. FullR11/69/18P/ENTRY/nativeClock/UTC/SI3/LE/financialauthority incomplete. |'}
for prefix, replacement in updates.items():
 hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]; assert len(hits) == 1
 i = hits[0]; ending = '\r\n' if lines[i].endswith('\r\n') else '\n'
 lines[i] = replacement + ending
newhf = ''.join(lines).encode()
newindex = (f'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME cohort2whole{passed}/leg dualGREEN boundedaccepted; B8cache201/603 closed; finite6once official3+3metadata0; DstageRED/scanner2PREP; KCFbirthcustodyOPEN/routeraway (2026-10-22)\n'.encode() + index.read_bytes().split(b'\n', 1)[1])
newtopic = topic.read_bytes() + (f'\n\nSAME2026-10-22 root01a16039 FINALparallelcheckpoint: actualcohort2source69c/test2d5f originalwhole R11-RECORDED-COHORT-CANONICAL/run0001 GREEN{passed}PASSperleg/known5FAIL3collect115skip6mypyexact/root{sha(wr)[:8]}/peer{sha(wp)[:8]},actual984SAME2whole985/hashonly/headorigin95036clean/imageb04f/ledger0e2bbaseline41f3locksunchanged. BoundedpureL0submittedrecordedaudit2acceptedonly/TIMINGCLI_MAJORUNQUALIFIED/noLE/eligiblecohort/n_eff/fit/scoring/activation/sourceClockUTCtruth/financialauthority. PriorFACTS9accepted/fullR11/69/18P/ENTRY/SI3/nativeClockUTC/nonflat/orders/protection/providers/LEeconomicsINCOMPLETE. B8privatecontinuationepoch1792662468954753300 3/66/66/66=201fresh603phases/root113f/peer25ef/source29frozen29runtime30/filteredactual983SAME2exact/4ownedabsent;AMD-Aold63+fresh3union66NOTsingle66;CFE-S01actualpackageNONCLEAR/noB7/delivery/phaseauthority. Finite6allonce/3epochsaggregateca751 official03/04/05=3kills,01/02/06original0/REDretained;allplannedfirstoraclesobservedNO6officialkill/laterassertcredit/no remainingunstarted/no functionalrerun. v3root974a/peer1fc0/diagb759 nativeprefixformatterdebt. Dscope-stageepoch1792664267269334200 root e059/peer0064 RED124300/host303.059/0vv0completeXMLproof/Bnotrun/onlyPYTEST_ENTER;120s stackscope.py920 samplednotlatencycause;killquery0/ownedabsent/private981current983SAME2exact/old46eachretained/no47/300or5srelax. Scannerdiagnosis7926 source-onlytheoreticalrepeatedwork, bounded2cacheprototype D/scope-stream-cache2-v1 PREPauthorizednoactual/runtime/static/benchmark;inspectfinalpacket/countermodel beforegrant, preservealllaws/order/subclass/dynamicalias. KCFaddendum1a9b BIRTH-HANDOFF01seal-custodyOPEN/23lowerboundNOTgrant/preloadedunanchorednativeUNAVAILABLE/genericFACTS9legal/noClockprobe/418429refundchanges. RouterawaySSHunreachable,last16manifestdirecthashmatches/deploydryrun0nothingtodeploy,no writes/restarts/accounts/models;DeepSeekruntime15snotREADY/liveperformancewaitshome/otherRCsessionuntouched. NEXTcommitHF/SAME2+normalSYNC then selectedpublicationaudit, reuseclosedchecks, continueSAME R11scannerPREP/nativebirthbarrier withoutnewcheckout/memory/phasewaiver.\n').encode()
assert all(sha(Path(n)) == v for n, v in before.items())
hf.write_bytes(newhf); index.write_bytes(newindex); topic.write_bytes(newtopic)
newrecipe = raw_recipe('cohort-final-HF-raw-recovery-root-v1.json', newhf, 'PENDING_FINAL_COMMIT')
out = H / 'whole-and-parallel-final-checkpoint-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'WHOLE_AND_PARALLEL_TERMINALS_DUAL_CLOSED_HF_SAME2_READY_COMMIT_SYNC',
 'whole_root_peer_pins': {str(wr): sha(wr), str(wp): sha(wp)}, 'completed_basis_pins': {str(p): v for p, v in fixed.items()},
 'observed_counts': counts, 'HF_SAME2_after_pins': {str(p): sha(p) for p in [hf, index, topic]},
 'raw_HF_recovery_recipes': {str(oldrecipe): sha(oldrecipe), str(newrecipe): sha(newrecipe)},
 'new_user_product_decision': False}, indent=2) + '\n').encode())
print(json.dumps({'checkpoint_sha256': sha(out), 'counts': counts, 'tracked_changed': git('diff', '--name-only')}))

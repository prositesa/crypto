"""Publish exact2 claim in the existing HANDOFF/SAME2 before source adoption."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
B8 = HERE.parents[1] / "actual-b8-owner-cache5-v1"
assert ROOT.name == "CRYPTO"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
pins = {
    HERE / "source-static-packet.json": "e124b842adf77eb80f70d66917a91fad6822c1aa2abf175066f7c80444a3fc3e",
    HERE / "source-static-completed-root-review-v1.json": "44f86b5455cec7789efbdebc50add93dd5af0b4781acf1250324c9df6bd488f8",
    HERE / "source-static-independent-peer-r11-v1.json": "ad424581a045c7911c9f7d63761e8c43d1748318a61715054af18bb05cf866c8",
    B8 / "runtime-first-RED-completed-root-review-v1.json": "d38c4287b4faa2ed5540f5aa65764b57f46614ff3b1b333c6efd638ecd6fbc7a",
    B8 / "runtime-first-RED-independent-execution-peer-r11-v1.json": "c15bf02096128e7a3c1b6c50b3cf2a9d9a7317f2178f940a2df8c88ab1ac952f",
    B8 / "test-repair-source-static-completed-root-review-v1.json": "3fa4c853bf95d8dab0ad25c49ad5df7d7dc50c7a35bd2aa47dddf0a5f0dae1e9",
    B8 / "test-repair-source-static-independent-peer-r11-v1.json": "b840ef2cef488855eddcca8c6087ed81d0a1607c733909f96911610f444356d5",
}
for path, digest in pins.items():
    assert sha(path) == digest, path
guard = load(B8 / "actual-guard-root-v1.json")
assert len(guard["actual_source_pins"]) == 981
assert all(sha(ROOT / name) == digest for name, digest in guard["actual_source_pins"].items())
assert all(sha(Path(name)) == digest for name, digest in guard["shared_memory_pins"].items())
git = lambda *args: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()
head = git("rev-parse", "HEAD")
assert head == git("rev-parse", "origin/main") == "84efdf16ac878e6fa3f432f1a9cece830b5005e2" and not git("status", "--porcelain")
targets = {
    "src/trader_domain/brain_calibration_cohort.py": "69c9237f7f0c6721b86a4ed19845555f4b03e05ee56241c36df3216e6457f399",
    "tests/unit/brain/test_calibration_cohort.py": "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177"}
assert all(not (ROOT / name).exists() and sha(HERE / "source" / name) == digest for name, digest in targets.items())
claim_path = HERE / "actual2-pre-adoption-root-claim-v1.json"
assert not claim_path.exists()
claim = {
    "status": "ROOT_EXACT_ACTUAL2_CLAIM_BEFORE_ANY_SOURCE_COPY_OR_TEST",
    "session": "win-naji/Codex01a16039-a535-7ca0-9f5f-3036fa31388a SAME R11",
    "head_before_claim_commit": head,
    "paired_source_static_pins": {str(path.relative_to(ROOT)): digest for path, digest in pins.items()},
    "new_paths_and_desired_raw_sha256": targets,
    "preimages": {name: "ABSENT" for name in targets},
    "scope": "Pure L0 deterministic submitted GENESIS-record/head/join/conflict/coverage audit prerequisite only. Original code behavior from closed cache4b68/test2d5f preserved except3 docstrings; new69c hash gets no automatic74 runtime transfer.",
    "barriers": "No operational LE/Autopsy/Lessons/Champion/ScoreBook, qualified rows/n_eff/fit/scoring/activation, source truth/availability/Clock/UTC/currentness, provider/model or financial authority. No old file/policy/ledger/limit/spec change.",
    "before_adoption": "Commit existing HANDOFF and normal sync this exact claim before copying only2 new files. Both source/static reviews already closed.",
    "focused_then_whole": "Freeze actual984/SAME2/whole985; normal Linux pytest legB new test module plus actual global CLK/HYG/scope/no-suppression architecture cases. Root+different peer completed audit before edits. Then commit exact2/results+sync and ONE original normal whole R11-RECORDED-COHORT-CANONICAL with original image/locks/ledger/baseline. No bounded acceptance until that whole dualcloses GREEN.",
    "actual_adoption_or_functional_credit_already_done": False,
    "B8": "First65 RED63PASS+2fixtureFAIL dualclosed; test-only v2 paired3fa4/b840 changes only expected oracle argument plus one genuinely B1-valid CONTEXT case,66FORECAST. Continuation metadata b14a/d37c ready but NOT released/executed; root fresh guard after next checkpoint. v1source/static268/raw16/RED immutable.",
    "no_new_user_product_decision": True}
claim_path.write_bytes((json.dumps(claim, indent=2) + "\n").encode())
handoff = ROOT / "docs/HANDOFF.md"
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
index, topic = memory / "MEMORY.md", memory / "project_ai-trader-desktop.md"
before = {str(p): sha(p) for p in (handoff, index, topic)}
text = handoff.read_bytes().decode("utf-8")
anchor = "## ملخص للمستخدم (Arabic summary for the user)"
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + "\n\n- 2026-10-22: تجهيز ربط الـprompts نجح في63 حالة وبقي خطأ توقع في حالتين؛\n  صُحح الاختبار وأُضيف ضابط ربط حزمة صالح، والتشغيل التالي لم يبدأ بعد.\n  اكتملت مراجعتان لأداة تدقيق سجلات المعايرة؛ إدخال ملفيها الفعليين هو التالي.\n  GitHub متزامن حتى مع انقطاع SSH عن الراوتر، ولا نشر جديد عليه.\n", 1)
now_anchor = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)"
assert text.count(now_anchor) == 1
new = """

- 2026-10-22 SAME win-naji/Codex01a16039 EXACT ACTUAL2 COHORT CLAIM BEFORE ADOPTION.
  Existing original-record-cohort-v1/current-adoption-doc-only-v1/actual2-pre-adoption-root-claim-v1.json
  pins ONLY new src/trader_domain/brain_calibration_cohort.py=69c9237f and
  tests/unit/brain/test_calibration_cohort.py=2d5f3186, both absent now.
  Doc-only candidate e124b842/root44f86b54/independentad424581 CLOSED source/static:
  current27raw/25AST+source29 exact, original code4b68 restored byte-for-byte by
  only module+two-method doc inverse; test2d5f unchanged. Warnings=error prose
  corrected, no algorithm/import/assert/threshold/schema/selector change.
  Linux changed-source Ruff/format/strict3 zero; original Windows executable-bind
  staticRED retained/source unchanged. No74 runtime credit transferred to69c.
  Pure L0 submitted-record GENESIS-chain/head/join/conflict/coverage evidence
  utility under SAME R11, not operational LE. All observations TIMING_UNQUALIFIED
  and CLI_MAJOR_UNQUALIFIED: recordedUTC/head equality do not prove true source,
  authorship/availability/eligible cohorts/n_eff/fit/scoring/activation/economics.
  No trader.learn/agent opening or new Clock/risk/financial authority.
  NEXT commit this existing HF/SAME2 claim+normalSYNC BEFORE exact2 copy; freeze
  actual984/SAME2/whole985; normal Linux legB new74past-cache module plus actual
  global CLK/HYG/scope/no-code-noqa checks (new observed counts only). Dual close
  focused artifacts, commit exact2+results/HF/SAME2+SYNC, then ONE original whole
  R11-RECORDED-COHORT-CANONICAL originalimage/locks/ledger0e2b/baseline41f3.
  Bounded2 acceptance waits dualwholeGREEN; fullR11/69/18P/ENTRY/UTC/learning/
  providers/orders/protection/economics remain incomplete. Prior whole24625
  bounded FACTS9/hash-policy acceptance and all RED artifacts remain unchanged.

  B8 private first runtime epoch1792657970823371700 TERMINAL RED: AMD-A65
  collected,63callPASS+2callFAIL, allsetup65+teardown65PASS/195reports/vv/XML.
  Failures only bad_template_context[pack_sha256]/[pack_ref] INPUT vs expected
  CONTEXT: original B1 consistent hash/ref pair is violated before context.
  Terminale3afe254/packet29283db9/rootd38c4287/peerc15bf020 CLOSED source29/
  frozen29/runtime30/actual981/SAME2/headoriginstatus, ownedname absent;
  remaining3 legs notrun. Host XML failure-element AssertionError is metadata
  rejection of real failures, not missing proof. Failed later assertions0credit.
  Test-only v2 grant9a07/source509a/test99ec6332/root3fa4c853/peerb840ef2c CLOSED:
  sole old expected argument becomesINPUT; purpose case unchanged; only added
  pack_ref_of import+one strictB1-valid wrongpair CONTEXT/prerender control.
  WholeASTinverse/oldasserts/params/IDs exact, other28 bytes exact; statics1 zero.
  Source-v2/frozen-v2 separate evidence epoch; v1static268/raw16 all immutable.
  Continuation harness b14aa807/metadatapeerd37cbdc6 ready NOT EXECUTED/released.
  Future firstAMD-A exact3 only+retained original63 projection => disjoint66,
  NOTsingle66run; other3 previouslyunstarted full66 each once. Fresh total201
  cases is FORECAST ONLY. Root freshguard after this/next checkpoint required;
  CFE-S01 actualpackage2NONCLEAR, no actual B8/durableB7/Clock/READY/delivery.
  Causal6 prep71be7110/203pins/six isolated30/oneASTedit each, selected6 actual
  baselinePASS bound; NO mutations/runtime/kill credit observed. The six mutants
  are cache snapshots only; original65 remains RED. Metadata peer/root pending.
  Duration SCOPE-stage diagnostics preparation only; oldARM46each/RED retained,
  no retry/300sraise/product5srelax or actual SI3 owner. Heldauth98x4 retained.

  Publication latestselected391 at main84ef/sync-state7d15267:390RAW_EXACT,
  HFalone29CRLF RAW_DIFFERENT but canonicalLF equal. Worker668f12c2/root7cde46bb
  verifies localjoins plus exact offset-only recipe; all391 originalbytes
  recoverable, NOT391rawmirrored/fullcache/new B8runtime proof. NormalSYNC retry
 37109 EXIT0/up0down0conflict0/skipped6541; earlier6397 LockBusy preserved,
  background holder untouched. Router now SSH-unreachable (away), Git sync still
  succeeds. Earlier16 directmanifesthashes/nothingtodeploy observation retained;
  no routerwrites/account/model calls/new approval or productdecision.
  Root sole actual/HF/SAME2/git writer; same main/checkout/sharedmemory/claim.
"""
text = text.replace(now_anchor, now_anchor + new, 1)
rows = text.splitlines(keepends=True)
replacements = {
    "| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) |": "| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) | SAME win-naji/Codex01a16039; disjoint cache helpers | ACTIVE SAME. B8first65RED63PASS2fixtureFAIL dualclosed; test-onlyv2source509a/root3fa4/peerb840 CLOSED/66forecast. Continuationharnessb14a/d37c ready,no runtime/CFEopening; causal6prep71be noexecution. Cohortdoc69c/test2d5f paired44f8/ad42 ready for exactactual2 claim; no operationalLE/economics. |",
    "| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) |": "| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) | SAME win-naji/Codex01a16039-a535-7ca0-9f5f-3036fa31388a; root sole actual writer | ACTIVE EXACTactual2CLAIM newL0cohort69c/test2d5f after sourcepair44f8/ad42; commitHF/SAME2+SYNC BEFOREcopy, actualfocused+originalwhole next. Priorfundingwhole24625boundedaccepted; fullR11/69/18P/ENTRY/nativeClock/UTC/operationalLE/financial authority incomplete. |"}
for prefix, replacement in replacements.items():
    hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(hits) == 1
    i = hits[0]
    ending = "\r\n" if rows[i].endswith("\r\n") else "\n"
    rows[i] = replacement + ending
new_handoff = "".join(rows).encode("utf-8")
index_raw = index.read_bytes()
new_index = ("- [AI trader desktop app](project_ai-trader-desktop.md) - SAME exactactual2cohort CLAIM69c/2d5f pair44f8/ad42; commit+SYNC beforecopy/focused+whole. B8testfixpaired66forecast/runtimepending, routeraway/GitSYNC0 (2026-10-22)\n".encode() + index_raw.split(b"\n", 1)[1])
new_topic = topic.read_bytes() + ("\n\nSAME 2026-10-22 root01a16039 EXACTactual2COHORTCLAIM BEFOREadoption in existingHF+current-adoption-doc-only-v1/actual2-pre-adoption-root-claim-v1.json: NEWsrc/trader_domain/brain_calibration_cohort.py69c9237f/test2d5f3186 absent; source/static e124/root44f86b54/peerad424581 CLOSED/current27raw25AST/source29/doc3inverseRAW4b68/testunchanged/changedsourceLinux3zero/oldmodeREDretained. PureL0recordedGENESIS/head/join/coverage auditonly/TIMING+CLI_MAJOR_UNQUALIFIED, noLE/qualifiedrows/n_eff/fit/activation/sourceClockUTCtruth/economics. No74runtime transfer tonew69c. NEXTcommitHF/SAME2+normalSYNC BEFORE2copy, actual984/SAME2/whole985 focusednormalB newmodule+4actualarch;dualclose;commit2+results/SYNC thenONEoriginalwhole R11-RECORDED-COHORT-CANONICAL/imageledgerbaselineunchanged. Priorfundingwhole24625boundedaccepted/fullR11incomplete. B8first65RED actual63PASS2fixtureFAIL/195phases/XML terminale3afe/packet2928/rootd38c/peerc15b CLOSED/other3notrun/ownedabsent/source29frozen29runtime30/actual981SAME2headclean; expectedCONTEXTfailedB1pairbeforecontext. v2cachetestonly99ec/packet509a/root3fa4/peerb840 CLOSED wholeASTinverse/other28exact/oldassertsparamsIDs;expected2INPUT+NEW1strictwirevalidwrongpairCONTEXT/prerenderspy. v1static268/raw16 preserved. Continuationharnessb14a/peerd37c preparedNOTRELEASED/no runtime: futurefreshAMDA3+retained63=66unionNOTsingle66,other3full66once/fresh201FORECAST;freshactualguardaftercheckpoint. CFEactualNONCLEAR/noB7/Clock/READY/authority. Causal6prep71be/203pins/sixprivate30 snapshots only/noexecution/kills,baseline6boundto63PASS/original65stillRED. Durationstagefenceprepnoexecution/oldARM46eachRED+heldauth98x4retained. Latestpublication391:worker668f/root7cde390raw+HF29CRLFoffsetrecoverable,not391rawmirrored/fullcache/newB8runtime. NormalSYNC37109EXIT0/mainorigin84ef/state0/skipped6541/routerSSHunreachableaway;priorLockBusy6397preserved/backgrounduntouched. No routerwrites/models/accounts/newdecision. Rootsoleactual/HF/SAME2/gitwriter/main/samecheckout/sharedmemory.\n").encode()
assert all(sha(Path(name)) == digest for name, digest in before.items())
handoff.write_bytes(new_handoff)
index.write_bytes(new_index)
topic.write_bytes(new_topic)
print(json.dumps({"claim_sha256": sha(claim_path), "tracked_changed": git("diff", "--name-only"), "new_source_copied": False}))

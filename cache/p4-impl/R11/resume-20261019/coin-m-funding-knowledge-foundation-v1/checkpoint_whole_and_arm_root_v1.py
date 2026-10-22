"""Update only the existing HANDOFF and SAME2 after both runtime guards close."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
assert ROOT.name == "CRYPTO"
DURATION = ROOT / ".cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
NATIVE = HERE.parent / "native-quality-producer-v1"
QUALITY = ROOT / ".cache/brain-design/quality-uplift-20261022"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
records = {
    HERE / "facts-whole-host-result-root-v1.json": "fa064f901ff80261b54e2762500eac63296afc28bee54e4e4d0ff7c12c38d87b",
    HERE / "facts-whole-completed-root-audit-v1.json": "aa887cd159641e7b725e24bef95964ee5c59d664d0d17e615981ad3d671b92fc",
    HERE / "facts-whole-independent-completed-peer-r11-v1.json": "b69b7d9b1f5f47b1ab52f379c56d9e1042ac3bd1a4fa3c5023497068a53d5ba3",
    DURATION / "arm-split-runtime-RED-completed-root-v1.json": "93587714ac69b55c8e384c86f87c7cb9a7b01989360c9c678bb86b0000c2eb2b",
    DURATION / "arm-split-runtime-completed-independent-peer-linux-01a16039-v1.json": "02d4782194ef165e2839db3733d25a8ec9d0d41b22ed60e1bdd8e2b4d1cad62a",
    DURATION / "arm-single-runtime-RED-completed-root-v1.json": "1807303a48dca3e4f34c59399dee79d8aa5380e0ee8c9750afeee999ee9c9bb7",
    DURATION / "arm-single-runtime-completed-independent-peer-linux-01a16039-v1.json": "0b893a9d6fcdfd41379627d0fbe6c55d62a2f6c17eb7c04739ddcae424dfda23",
    QUALITY / "actual-b8-owner-cache5-v1/source-static-preparation-packet-linux-01a16039-v1.json": "4a7cdd8e08b859bfda4a69b0accb3ee1945fd475de31d4b15beaf1c4f098800f",
    QUALITY / "actual-b8-owner-cache5-v1/source-static-completed-root-review-v1.json": "0f7758dd62765c612493bb1ad48b5133abc0a2ed4d829b8f2f2d773ec520bc3f",
    NATIVE / "selected-facts-held-duration-publication-worker-v1.json": "ebf18dfd0ac9eefe13df7bb8c7b2f46eb2537430fc7f7f6afc6a02535a34b9f9",
    NATIVE / "selected-publication-and-recovery-completed-root-v1.json": "da114717d25836cf6b32ceef782cd7a4a14f69338ce746e59378dd2a33341c65",
    NATIVE / "selected-HANDOFF-exact-newline-reconstruction-root-v1.json": "c23af12cfdb5625f79caa2536bd482afe6a957eafdbed5427dc31428332cfd38",
    NATIVE / "funding-native-provenance-cutset-v1/contract-worker-v2.json": "0a4546aa38af3c4ca3719af302b8160e5ae342f30d6b15923b148547c8195e1a",
    NATIVE / "funding-native-provenance-cutset-v1/contract-pregrant-root-review-v2.json": "abb3ac63b7d6007cb49967882317661345232cffaa52e9fda29fe66173bbea0a",
    NATIVE / "funding-native-provenance-cutset-v1/defining-birth-boundary-independent-peer-r11-v1.json": "7ecf232d7ded3b3a991117efdeda77d2b0848f3374e7971729e665f697b115a9",
    NATIVE / "funding-native-provenance-cutset-v1/clock-choice-compatibility-worker-v1.json": "d1b5ea18e63ba7d2a25f2991c7f0002359ba899caacb64a382ae6dcccd41724c",
    NATIVE / "learning-calibration-owner-gap-worker-v1.json": "495f00b4953571e3218da7fe57f306709c240f17501c0cd9a0e8dfc5ca4e17e8",
}
for path, digest in records.items():
    assert sha(path) == digest, str(path)
freeze = load(HERE / "facts-whole-before-root-v1.json")
assert len(freeze["pins"]) == 982 and all(sha(ROOT / name) == digest for name, digest in freeze["pins"].items())
assert len(freeze["shared_memory_pins"]) == 2
assert all(sha(Path(name)) == digest for name, digest in freeze["shared_memory_pins"].items())
git = lambda *args: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()
assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == freeze["head"]
assert not git("status", "--porcelain")
root_whole = load(HERE / "facts-whole-completed-root-audit-v1.json")
assert root_whole["whole_green_component_acceptance_eligible"] is True
assert root_whole["gate_verdict"] == "GREEN"
assert load(DURATION / "arm-single-runtime-RED-completed-root-v1.json")["complete_cases_per_ARM_leg_from_distinct_cohorts"] == 46

handoff = ROOT / "docs/HANDOFF.md"
memory_dir = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
index, topic = memory_dir / "MEMORY.md", memory_dir / "project_ai-trader-desktop.md"
before = {str(path): sha(path) for path in (handoff, index, topic)}
# Bytes.decode preserves the existing mixed line endings. Never read_text and
# rewrite this shared document through universal-newline normalization.
text = handoff.read_bytes().decode("utf-8")
summary_anchor = "## ملخص للمستخدم (Arabic summary for the user)"
assert text.count(summary_anchor) == 1
summary = """

- 2026-10-22: البوابة الشاملة لتعديلات التمويل GREEN بمراجعتين، مع24,625 نجاحًا
  لكل مسار والديون القديمة المطابقة فقط. لا ملفات تنتظر النسخ على الراوتر؛
  DeepSeek وفحوص التشغيل باقية. ARM:46 حالة مكتملة لكل مسار، وفحص SCOPE
  توقف بالمهلة؛ لم يُحتسب نجاحًا كاملًا. تطوير الـprompts مستمر داخل cache فقط.
"""
text = text.replace(summary_anchor, summary_anchor + summary, 1)
now_anchor = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)"
assert text.count(now_anchor) == 1
now = """

- 2026-10-22 SAME win-naji/Codex01a16039 ACTIVE, combined funding-knowledge whole CLOSED.
  Published a81f5fbd+SYNC0 preceded original normal gate
  R11-FUNDING-KNOWLEDGE-CANONICAL/run0001 on actual982/SAME2/whole983.
  TERMINAL GREEN ledger-exact: EACH24625PASS/5knownFAIL/3knowncollect/115skip/
  0deselect, original8fail fingerprints/skips and6mypy errors exact. All three
  raw reports, imageb04f/locks/ledger0e2b8548/baseline41f3dfa9 unchanged;
  hostfa064f90/rootaa887cd1/independentb69b7d9b CLOSED before these edits.
  Bounded FACTS9 and exact sha256 import-policy repair now ACCEPTED alongside
  prior components. FullR11/69=38T+4A+18P+9K (18P is a subset), ENTRY/nativeClock/
  UTC-dependent consumers/nonflat/durableorders/protection/providers/learning/
  economics remain INCOMPLETE. No successful individual IDs invented from -q whole.
  Original focusRED3368+1 and all prior RED/metadata stops remain immutable.

  DurationCACHE6: original AMD47x2 complete retained. First ARM split43+4
  epoch1792653792425973900 RED: complete A43 only; GLOBAL4 timeout after2vv,
  no full hook/XML/privateafter; B not started. Root93587714/peer02d47821 CLOSED.
  Nine-cohort continuation epoch1792654839615281300 separately root-releasedf64a:
  seven fresh cohorts49 complete cases, plus reused complete A43 => disjoint46
  complete IDs EACH ARMleg across cohorts, NOT single47run. A-SCOPE timeout124/
  301.385s after1vvPASS but no finalhook/XML/innerprivateafter; zero completion
  or phase credit. B-SCOPE not started. Terminalab55644b/packet04cca835/
  root1807303a/independentexecutionpeer0b893a9d CLOSED private981 and actual
  filtered981 distinct epochs/SAME2/HEADclean, all8 owned names absent.
  Peerlinux authored duration source but is independent of r11 runtime/harness;
  source independence was already root+r11. Original120s faulthandler stderr
  retained; timeout cause UNPROVEN/no product assertion failure proved.
  No retry/300s increase/product5s relaxation/actual policy/SI3 owner acceptance.
  A later narrow harness-stage diagnosis needs separate review/release, not rerun47.

  Heldauth98x4 remains dualclosed9302d1d2/rootcebe7ab9/peer08182048; no kernel53
  rerun/fullowner/SI3/5s/nonce/latestness/powerloss acceptance. Selective publication
  at sync-state25bedda6:1913 selected,1894 RAW_EXACT,18 cache copies REMOTE_MISSING
  but all18 original bytes exact in Git ab15454a ancestor ofa81f; HF canonicalLF
  equal but raw differs29CRLF. Worker ebf18dfd/recovery6e3f7d53/rootda114717 and
  offset-only HF recipe c23af12c together recover all1913 original byte strings.
  Do NOT claim1913 raw mirrored or fullcache published. This excludes later
  unfinished/new whole/ARM9/B8 receipts; next normal sync publishes eligible files.

  B8 privateNEW5 cache source/static packet4a7cdd8e/root0f7758dd CLOSED rootreview;
  independent source/static review in progress, NEW65 is AST FORECAST ONLY/0runtime.
  Exact original24+NEW5=source29/frozen29/268evidence pins; Ruff5/format5/strict5
  all0, original HYG/scope source findings[], actualpackage2SCOPE-EMPTY remains
  NONCLEAR CFE-S01. Fullpack/SelfReview/textpair/headerinclusiveframe distinct;
  one pending reservation, reentry refusal, explicit C9 reapplied afterBEGIN,
  same canonical context, real B1/B2 result only after successful terminal sink.
  Fake journal is observational, no invented AI_CALL/ABSTAIN/UTC/delivery/READY.
  NEXT source/static peer, reviewed private harness for onlyNEW2modules, then
  separate root runtime release/fresh actualguard after this checkpoint+SYNC.
  No actual package opening/phase waiver or old52/139/87 rerun.

  KCF01 contractv2 0a4546aa/source rootabb3ac63 + BIRTH03 peer7ecf232d and
  Clock feasibilityd1b5ea18 preserve UNQUALIFIED. Defining-birth proof cannot
  come from a later import's current DTO/helper: funding_history/parsing/venues
  require defining-owner metadata at least;23 is LOWER BOUND, not sufficient
  scope/grant. Clock-owner SAME primitive/oneexistingevent direction conditional,
  taint latched, known418/429/status/refund/cleanup truth preserved, no UTC/probe.
  No20/23 candidate or runtime grant. Learning gap map495f00b4 is source-only:
  B3 math/SelfReview exist, Autopsy/Lessons/Champion-Challenger runtime planned.
  Its next two-file recorded-cohort adoption suggestion needs current root scope
  review/claim; no qualifiedrows/fit/n_eff/LE activation/economic evidence inferred.

  USER router-before-leaving result retained: normal deploy --dry-run exit0
  NOTHING TO DEPLOY, all16 manifest entries direct remote hashes match. Generic
  inventory drift6 is not6 pending installs. No router writes/restarts/account/
  model calls; DeepSeek runtime diagnosis and performance need home-network
  reachability later. Development/Docker continues away from router. Other active
  RC-KR2 claim/files untouched. Root sole actual/HF/SAME2/git writer, same main/
  checkout/sharedmemory; commit this checkpoint and normalSYNC before new guards.
"""
text = text.replace(now_anchor, now_anchor + now, 1)
rows = text.splitlines(keepends=True)
replacements = {
    "| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) |": "| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) | SAME win-naji/Codex01a16039; disjoint helpers under SAME continuation | ACTIVE CACHE. B8NEW5 source/static packet4a7cdd8e/root0f7758dd, independent peer pending/NEW65forecast0runtime; CFE-S01 NONCLEAR. Frame52x4/finite7 retained; learning495f00b4 source-only, no Autopsy/Lessons/Champion runtime/economics acceptance. |",
    "| Linux SAFE BOX foundation (existing SI3/SI7) |": "| Linux SAFE BOX foundation (existing SI3/SI7) | SAME win-naji/Codex01a16039; helperlinux under SAME claim | ACTIVE CACHE. Heldauth98x4 dualclosed9302/rootcebe/peer0818; durationAMD47x2 retained, ARM disjoint46IDs each/root1807303a/peer0b893a9d CLOSEDRED; SCOPEA timeout nofinalproof/Bnotrun. No retry/budgetraise/actual durationpolicy/fullowner5s/SI3 acceptance. |",
    "| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) |": "| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) | Codex desktop win-naji, successor 01a16039-a535-7ca0-9f5f-3036fa31388a; helper r11_feasibility under same claim | ACTIVE SAME. Normal R11-FUNDING-KNOWLEDGE-CANONICAL/run0001 GREEN24625 each+oldledgerdebt; hostfa064/rootaa887/peerb69b closed982/SAME2/983. FACTS9+exactsha256policy bounded ACCEPTED. FullR11/69/18P/ENTRY/nativeClock/UTC/financial authority incomplete; KCF01 BIRTH03 scope20blocked/lowerbound23 notgrant. |",
}
for prefix, replacement in replacements.items():
    hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(hits) == 1, prefix
    i = hits[0]
    ending = "\r\n" if rows[i].endswith("\r\n") else "\n"
    rows[i] = replacement + ending
new_handoff = "".join(rows).encode("utf-8")
index_bytes = index.read_bytes()
index_tail = index_bytes.split(b"\n", 1)[1]
new_index = ("- [AI trader desktop app](project_ai-trader-desktop.md) - SAME funding-knowledge whole GREEN24625 each dualclosed; ARM46each partial/SCOPEtimeout RED; B8NEW5 source/static review, router nothing to deploy (2026-10-22)\n".encode() + index_tail)
new_topic = topic.read_bytes() + b"\n\n" + (
    "SAME 2026-10-22 root01a16039 ACTIVE: normal R11-FUNDING-KNOWLEDGE-CANONICAL/run0001 onA81 GREEN EACH24625PASS/5oldF/3oldcollect/115skip/0deselect,6mypy exact; hostfa064/rootaa887/peerb69b CLOSED982/SAME2/983/headoriginstatus beforeedits. BoundedFACTS9+exactsha256policy ACCEPTED; fullR11/69/18Psubset/ENTRY/nativeClock/UTCconsumers/nonflat/durableorders/protection/providers/learning/economics INCOMPLETE. OriginalREDs immutable. ARMsplitRED root9358/peer02d4; ARM9 terminalab556/packet04cca/root1807303a/peer0b893a9d CLOSEDRED: fresh7cohorts49cases plusreusedA43=>46completeIDs EACHARMleg acrosscohorts, NOTsingle47; A-SCOPEtimeout124/301.385s/vv1ONLY/nohookXMLinnerafter=0completioncredit/Bnotrun/all8absent/private981/currentfiltered981/SAME2 exact. OldAMD47x2 retained/no retry300raise/5srelax/actualSI3owner. Heldauth98x4 remainsdualclosed9302/rootcebe/peer0818. Publicationselected1913:1894rawpublished+18exactGitab154recovery+HF29CRLFoffsetrecipe c23a, rootda114/worker ebf18 atsync25bedd; allselectedbytesrecoverable, NOTallrawmirrored/fullcache/latestnewreceipts. B8cacheNEW5 packet4a7cdd8e/root0f775 source/statics only/peerpending/NEW65ASTforecast0runtime/CFE2NONCLEAR; nextpeer+reviewedprivateharness+separaterootrelease afterthischeckpointSYNC/freshguard, noactualphasewaiver/old52-139-87rerun. KCFv2 0a454/rootabb3+peer7ecf/clockd1b5: BIRTH03 importedDTO/helpercapture later is not definingbirth; funding_history/parsing/venues minimum23 LOWERBOUND NOTsufficiency/grant, no20candidate. SameClockownerprimitive directionconditional/oneevent/latchedtaint/real418-429effects/noUTCprobe. Learningmap495f sourceonly B3math/SelfReview exist but actual Autopsy/Lessons/Champion runtimeplanned; any2filecohortadoption requiresrootreview/currentclaim, nofit/qualifiedrows/n_eff/economics. Userrouterleavingcheck retained dryrun0 NOTHINGTODEPLOY/all16directhashesmatch/drift6notpending6; no routerwrites/accounts/models. DeepSeekruntime/performance laterhome-network; developmentawayallowed/RCclaimuntouched. Rootsoleactual/HF/SAME2/gitwriter/samecheckoutmainmemory. NEXTcommitcheckpoint+normalSYNC then independentcachecontinuations; do notrepeatclosedwhole withoutsourcechange/newfailure.\n"
).encode()
# Re-read immediately before writing; no other session's changes may be lost.
assert all(sha(Path(name)) == digest for name, digest in before.items())
handoff.write_bytes(new_handoff)
index.write_bytes(new_index)
topic.write_bytes(new_topic)
receipt = HERE / "whole-and-arm-checkpoint-root-v1.json"
assert not receipt.exists()
receipt.write_bytes((json.dumps({
    "status": "EXISTING_HANDOFF_AND_SAME2_CHECKPOINT_WRITTEN_AFTER_DUAL_CLOSURES",
    "head_before_commit": freeze["head"],
    "timestamp_riyadh": datetime.now(timezone(timedelta(hours=3))).isoformat(),
    "evidence_pins": {str(path.relative_to(ROOT)): digest for path, digest in records.items()},
    "preimages": before,
    "postimages": {str(path): sha(path) for path in (handoff, index, topic)},
    "actual_product_source_modified": False,
    "whole_component_acceptance": True,
    "ARM_all47_or_fullowner_acceptance": False,
    "full_R11_or_B8_actual_activation": False,
    "new_user_product_decision": False,
    "next": "Commit only HANDOFF, normal sync; then fresh guard for separately reviewed cache runtime."
}, indent=2) + "\n").encode())
print(json.dumps({"checkpoint_sha256": sha(receipt), "tracked_changed": git("diff", "--name-only"), "same_memory_files": 2}))

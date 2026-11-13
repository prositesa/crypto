"""Prepare actual failed-one-only terminal HANDOFF, retaining original five passes."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
O = B / "root-fixture1-failed1-orchestration-v1"
E = B / "root-homes-pin-repair-v1"
H, T = "6022deb708bd66cd6e354048e1de45047edcab47", "b2098f9a7b0535c08485cfd54bbcf538952bbb34"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = (O / "RESULT.json").read_bytes()
result = json.loads(raw)
assert result["head"] == H and result["tree"] == T
source = json.loads((E / "fixture1-source-commit-v1/RESULT.json").read_bytes())
pins = source["source_pins"]
assert len(pins) == 33
review_raw = (B / "integrated-review-v1/DELTA_CORE_FIXTURE_SOURCE_REVIEW.json").read_bytes()
assert sha(review_raw) == "9ef259dada3b194d8aac04aeb7bae0714807d6b07999f477acd35f8c7283a8b9"
pg_path = O / "pregate/RESULT.json"
pg = json.loads(pg_path.read_bytes())
assert pg["head"] == H and pg["tree"] == T and pg["included_RAW_and_all_metadata_before_after_exact"] is True
pg_text = "Original3da default pre-gate exit" + str(pg["exit"]) + "/actualaffected" + str(len(pg["actual_affected_paths"])) + "/all2513RAWmetadata held/result" + sha(pg_path.read_bytes())
actual = None
if "actual_result_relative" in result:
    path = R / result["actual_result_relative"]
    assert path.is_relative_to(O)
    actual_raw = path.read_bytes()
    assert sha(actual_raw) == result["actual_result_sha256"]
    actual = json.loads(actual_raw)
    assert actual["head"] == H and actual["tree"] == T
    assert actual["scope"] == "DIAGNOSTIC_NOT_QUALIFYING" and actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    actual_text = "Original845 actual failedCore1-only " + json.dumps(actual["outcomes"], separators=(",", ":")) + "/exit" + str(actual["exit"])
    actual_text += "/CLEAN/all2513held/strictsummary+raw+receipt archived/result" + result["actual_result_sha256"]
else:
    actual_text = "FailedCore1 has no strict actual result; no successful execution inferred"
passed = result["exit"] == 0
status = "FAILED1-ONLY DIAGNOSTIC PASS" if passed else "HOLD/RED dependent sequence stopped"
detail = ""
if not passed:
    detail = "; actual failure " + json.dumps(actual["failures"] if actual is not None else result.get("failure"), separators=(",", ":"))
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP " + status + ". Actual source H" + H + "/T" + T
    + "/count2513/source33 held, protected bootstrap absent metadata only. " + pg_text + ". " + actual_text + detail + ". "
    "Only original failed selector test_original_constructor_and_completed_startup_have_no_signin_or_paid_side_effect selected; original passed5 NEVER replayed. "
    "Original HEALTHY6 source681 remains actualRED1FAIL5PASS/resulta7acbc83/receipt1b821/raw1a6cae9a, never rewritten or fabricated freshwhole6GREEN. "
    "If repaired1PASS, six distinct healthy cases exist across TWO source-bound diagnostic receipts only; formal54/remaining243 new5 not accepted. "
    "This commit HANDOFF ONLY/source33 unchanged. Fixture source9afe/packet33feb/proof8c4c/static1aa254 and all32 test AST/assertions+production/server8e79 "
    "unchanged; no guard/payload/grant/ABI/limit relaxation. ONE integrated original7fd4+pin71fa+Rootfixture9ef259 source-only C0/0findings retained "
    "and exact9afe mapped to current H; no native/default/provider/auth/cohort approval. OriginalHomes pin repair540f/cd702/MFe43/kinds/locks held. "
    "Evidence root-fixture1-failed1-orchestration-v1/RESULT.json SHA" + sha(raw) + "; source receipt132ef706 preserved. "
    "Workflow-only skips schema fix105108/4286 preserved/ASTonly/no priorREDupgrade, canonical3da/845/04a8/4ce1/da27 untouched. "
    "Latest original sync/status99892exit1LOCK_HELD/cachemirrorUNCONFIRMED/no lockbreak. DraftPR193 OPEN/DRAFT/noautoMerge. "
    "NO formal/full affected/whole/native/router/LIVE/paid/deploy action; source author owns any actual new RED and no automatic further source edit. "
    "Same delegated Root p6_gate_orchestrator WGit/HF lease returns after verified docs push. NEXT Root disposition actual result and release "
    "remaining new/current pre-gate-derived affected54 when ready; genuine startup/version/canary/default/Homes/provision/cohort/portal/TLS/SSE/reader/"
    "release/finaltrain/verifiedmerge/deploy/full6 OPEN."
)
summary = (
    "- نجحت الحالة المصححة وحدها بعد نجاح فحص المصدر، وحُفظت خمس النجاحات السابقة دون تكرارها. هذه ست حالات مميزة عبر تشغيلين موثقين؛ بقيت٢٤٣ حالة جديدة والنطاق المتأثر والتأهيل على الراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦."
    if passed else
    "- أُعيدت الحالة الفاشلة وحدها على المصدر المصحح وانتهت بإخفاق محفوظ؛ لم تُكرر النجاحات الخمس. توقفت الخطوات التالية دون تعديل شروط المنتج، والنتيجة عندRoot وصاحبها؛ باقي المتأثر والراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية."
)
event = {"expected_head": H, "evidence_leaf": "fixture1-terminal-commit-v1", "stage_files": [], "source_pins": pins,
         "now": now, "summary_prefix": "- حُفظ تصحيح اسم المقبس في تجهيز الحالة الفاشلة فقط", "summary": summary,
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator same task / win-naji; codex/p6-current-status-startup | " + status + "; actual source6022deb7/Tb2098f9a/2513/source33held. " + pg_text + ". " + actual_text + detail + ". OriginalHEALTHY6 1F5PRED preserved/5notreplayed, neverfreshwhole6GREEN. Fixture33feb/9afe/proof8c4c/static1aa254/rootreview9efC0 +prior7fd4/71fa held; MFe43/RootPolicycd702 fixed. Docs-only terminal record, source unchanged. NEXT Root currentremaining/affected54 release, no formal/native/default/portal/VERSION/release/finaltrain/merge/deploy/full6acceptance. Sync99892LOCK_HELD/cachemirrorunconfirmed. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |",
         "commit_message": "docs: record original failed startup control on corrected fixture",
         "scope": "DOCS_ONLY_FAILED_ONE_DIAGNOSTIC_RESULT_NO_PHASE_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_fixture1_terminal_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes()), "check_exit": result["exit"],
                  "actual_outcomes": actual["outcomes"] if actual is not None else None}))

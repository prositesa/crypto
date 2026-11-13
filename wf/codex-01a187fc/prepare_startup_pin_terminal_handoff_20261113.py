"""Prepare one docs-only event from actual post-repair terminal artifacts."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-homes-pin-repair-v1"
O = B / "root-pin-repair-healthy6-orchestration-v1"
H = "681dfb780f9d00994b13190ab4839d449fe3df7f"
T = "d5f9657f3a3b90cf7142f263a5fea5c7a88b0f59"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = (O / "RESULT.json").read_bytes()
overall = json.loads(raw)
assert overall["head"] == H and overall["tree"] == T and overall["composed_named_scope"] == 33
review_path = B / "integrated-review-v1/DELTA_HOMES_PIN_SOURCE_REVIEW.json"
review_raw = review_path.read_bytes()
assert sha(review_raw) == "71fa63a51932a559f03120229f4460be3bdd887a074d9e060491feb361dd6f97"
review = json.loads(review_raw)
assert review["reviewed_head"] == H and review["reviewed_tree"] == T
assert review["status"] == "SOURCE_ONLY_C0" and review["open_source_findings"] == 0
pins = review["composed_source_pins_sha256"]
assert len(pins) == 33
pg = json.loads((O / "pregate/RESULT.json").read_bytes())
assert pg["head"] == H and pg["tree"] == T and pg["included_RAW_and_all_metadata_before_after_exact"] is True
pg_sha = sha((O / "pregate/RESULT.json").read_bytes())
pg_status = "GREEN" if pg["exit"] == 0 else "RED"
pg_text = "Original3da default pre-gate " + pg_status + "/exit" + str(pg["exit"]) + "/all2513 RAW+metadata beforeafter exact/result" + pg_sha
pg_text += ("/actualaffected" + str(len(pg["actual_affected_paths"]))) if pg["exit"] == 0 else "/affected set not emitted under RED"
actual = None
if "actual_result_relative" in overall:
    path = R / overall["actual_result_relative"]
    assert path.is_relative_to(O)
    actual_raw = path.read_bytes()
    assert sha(actual_raw) == overall["actual_result_sha256"]
    actual = json.loads(actual_raw)
    assert actual["head"] == H and actual["tree"] == T and actual["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
    assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    runtime = "Original845 HEALTHY6 actual " + json.dumps(actual["outcomes"], separators=(",", ":")) + "/exit" + str(actual["exit"])
    runtime += "/CLEAN/all2513 held/actual receipt+strict summary+raw archived/result" + overall["actual_result_sha256"]
else:
    runtime = "HEALTHY6 has no strict actual result; no runtime or successful execution inferred"
status = "bounded HEALTHY6 diagnostic PASS ONLY" if overall["exit"] == 0 else "HOLD/RED dependent sequence stopped"
failure = "" if overall["exit"] == 0 else "; actual failure " + json.dumps(overall.get("failure"), separators=(",", ":"))
if actual is not None and actual["exit"] != 0:
    failure += "; strict failed IDs/reasons " + json.dumps(actual["failures"], separators=(",", ":"))
    failure += (
        "; observed fixture startup_data line228 constructs tmp_path/startup-brain.sock, while original BrainServer "
        "constructor server.py:731 requires path.name==brain.sock and raises BRAIN_SERVER_OWNER_REQUIRED before subject. "
        "No production guard relaxation. Native Unix positive +RunnerDATA +SafeBox2 +Rootgolden are FIVE actualPASS, "
        "not replayed; Root assigns exact fixture-only basename repair to original Core author, then failed1-only. "
        "Original actual1FAIL+5PASS remains RED, never fabricated whole6PASS"
    )
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP " + status + ". Actual repaired source H" + H + "/T" + T
    + "/count2513, protected bootstrap NAME absent metadata only, original29+dependency4/composed33 pins held. " + pg_text + ". " + runtime + failure + ". "
    "This commit records terminal facts in HANDOFF ONLY, no source edit. Original source8c752f pre-gate RED1/7diagnostics4files and raw evidence remain preserved, "
    "not relabelled. Exact prior six-literal/four-file repair CLAIMcd42/claim1597/source681/proof540f78be and Ruff-format-strictMypy4PASS reused; "
    "RootPolicy23f→cd702 baseline exception only accepted Homes identity, all other bytes/AST/functions/assertions/ABI/grants/limits/kinds fixed, MF321e43 unchanged. "
    "ONE integrated source batch original29 review7fd4600b +bounded companion4 delta71fa63a51932a559f03120229f4460be3bdd887a074d9e060491feb361dd6f97 "
    "SOURCE_ONLY_C0/0open findings on actual681H/T/all33 beforeafter held, no runtime/native/merge/phase acceptance implied. "
    "Frozen new5 census75functions249literal cases and healthy5 plain functions6cases held; native AccountStatusClient Unix control measures actual "
    "credentials/address/frame/SCM_RIGHTS/sealed-output/synthetic child EOF/cleanup, role/endpoint/corpus/installation/release leaves DATA, "
    "not native production roles/auth/provider login/cohort acceptance. No passed scope replayed. "
    "Overall evidence root-pin-repair-healthy6-orchestration-v1/RESULT.json SHA" + sha(raw) + "; prior source33 repair receipt3a5fa565 preserved. "
    "Latest original sync_state.py status execsession99892 TERMINALexit1 LOCK_HELD .git/sync-state/lock; no break/restore and cachemirrorUNCONFIRMED. "
    "NO complete affected/formal/whole gate or native/router/LIVE/paid/deploy action launched. Same delegated Root p6_gate_orchestrator W lease returns "
    "after this verified docs push. DraftPR193 OPEN/DRAFT/noautoMerge. NEXT Root disposition actual results, assign any actual RED to owner and release "
    "complete pre-gate-affected authoritative scope when ready; genuine startup/version/canary/default/Homes/provision/nativecohort/portal/TLS/SSE/"
    "reader/release/finaltrain/verifiedmerge/deploy/full6 remain OPEN. Core0073dc5/SBox06a45/RootHomes c0ed retained exact."
)
if overall["exit"] == 0:
    summary = "- نجح الفحص المجمّع وست حالات سليمة لمسارSTATUS عند الإقلاع، ومنها العميل الأصلي عبرUnix، على المصدر المصحح الثابت. المراجعة المصدرية مغلقة ضمن نطاقها؛ بقيت٢٤٣ حالة جديدة وباقي النطاق المتأثر والتأهيل على الراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦."
else:
    summary = "- نجح الفحص المجمّع وخمس حالات لمسارSTATUS عند الإقلاع. تعثرت حالةCore قبل هدفها بسبب اسم مقبس في التجهيز يخالف شرط المنشئ الأصلي؛ حُفظ الإخفاق وأُسند تصحيح التجهيز ثم إعادة الحالة وحدها، دون تكرار الخمس الناجحة. الراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية."
event = {"expected_head": H, "evidence_leaf": "terminal-commit-v1", "stage_files": [], "source_pins": pins,
         "now": now, "summary_prefix": "- صُححت ست بصمات في أربعة ملفات", "summary": summary,
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator same task / win-naji; codex/p6-current-status-startup | " + status + "; actual source681dfb78/Td5f9657f/2513/source33held. " + pg_text + ". " + runtime + failure + ". Docs-only terminal record/no source edit. Six-literal4repair/proof540f/static4PASS reused; original8c752PGRED preserved. ONE integrated review7fd4+delta71fa SOURCE_ONLY_C0/0findings, no phase acceptance. New5 AST249/healthy6; role/endpoint leaves DATA. NEXT Root actual disposition/formal affected release; no formal/native/default/portal/VERSION/release/finaltrain/merge/deploy/full6acceptance. Latest sync/status99892LOCK_HELD/cachemirrorunconfirmed. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |",
         "commit_message": "docs: record repaired startup pre-gate and bounded healthy result",
         "scope": "DOCS_ONLY_TERMINAL_DIAGNOSTIC_RESULT_NO_PHASE_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_homes_pin_terminal_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes()), "check_exit": overall["exit"],
                  "pg_exit": pg["exit"], "actual_outcomes": actual["outcomes"] if actual is not None else None}))

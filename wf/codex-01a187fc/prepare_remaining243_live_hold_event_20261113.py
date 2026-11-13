"""Document measured live concern without turning partial progress into a terminal verdict."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-remaining243-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
obs_raw = (E / "live-observation-v1/OBSERVATION.json").read_bytes()
assert sha(obs_raw) == "83c0c14fbaee15e22afbe1f8ecebc24b78c37966d6bf7fcdf8dd494f4da3ae96"
obs = json.loads(obs_raw)
pre = json.loads((E / "PREFLIGHT.json").read_bytes())
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP LIVE HOLD/CONCRETE CONCERN, NOTTERMINAL243VERDICT. "
    "Original845 remaining243 exactsource6022/Tb2098/count2513/currentPG2bda54GREEN still active in exact-labelled container7833ea38fa12/"
    "trader-linux-slot-0. Live log shows FOUR F markers and progress59%, then original120s faulthandler stack in SafeBox test_actual_core_denial_"
    "never_substitutes_for_unconfirmed_native_cleanup:1014; asyncio_0 blocked os.read in read_input:631, main eventloop selector. "
    "Saved read-only evidence root-remaining243-v1/live-observation-v1/OBSERVATION.json SHA83c0c14fbaee15e22afbe1f8ecebc24b78c37966d6bf7fcdf8dd494f4da3ae96, "
    "stdout559c2b01/stderre7f4482e. No complete failed-name/report set yet: strict plugin writes only at sessionfinish; partialF are not full243RED/"
    "qualified passcounts. Root released urgent read-only SafeBox diagnosis p6_safebox_failure; source33 allHOLD, no source edits or replay. "
    "Frozen runner5b8ddaeb contract: originalPYTEST_TIMEOUT21600s/broker21630 unchanged, create --rm/--init, run_container timeout/exceptBaseException "
    "uses original _kill then timer.cancel. No publiccancelCLI; no wrapper kill/Windows process signal/container exec/stop/kill/delete performed. "
    "Root disposition pending for bounded exact-label original-cleanup-path interruption if needed; do not wait unbounded on confirmedfixturedeadlock. "
    "Formal54 explicitly BLOCKED; prepared Rootadapter38382640 only/unchanged3da845. Preserved preparationV1 inverse refusal before targetwrite, "
    "corrected complete unique callanchor/V2 inverse+AST only, no source/test/formal effect. All prior5+1 diagnosticpasses/oldHEALTHY6RED/fixture9afe/"
    "sourceC07fd4+71fa+9ef remain scoped, source33/MFe43/CD702 fixed. Same delegated p6_gate_orchestrator WGit/HF owner, RootzeroW edits. "
    "NEXT original currentrun terminal or Root-released boundedcleanup, preserve actual interrupted/INFRA/partial distinctions+receipt/raw and currentHF; "
    "no formal fallthrough/no phase acceptance. Native/default/cohort/portal/VERSION/release/finaltrain/merge/deploy/full6 OPEN; DraftPR193DRAFT/"
    "noautoMerge; sync/status99892LOCK_HELD/cachemirrorUNCONFIRMED."
)
event = {"expected_head": "d1c43e406c2911ef50dd99977bb6e6488b58754a", "evidence_leaf": "remaining243-live-hold-commit-v1",
         "stage_files": [], "source_pins": pre["source33_pins"], "now": now,
         "summary_prefix": "- حُجز تشغيل٢٤٣ حالة جديدة متبقية",
         "summary": "- كشف التشغيل الجاري أربع علامات إخفاق وتعطل تنظيف تجهيز اختبار، وحُفظ تفريغ المكدس وأُسند التشخيص لصاحبه. النتيجة الكاملة للحالات٢٤٣ لم تصدر بعد؛ النطاق الأوسع محجوب، دون تغيير المصدر أو المهلة. الراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF +SafeBox read-only diagnosis / win-naji; codex/p6-current-status-startup | LIVEHOLD notterminal243: exact6022/2513/currentPG2bda54GREEN, container7833ea38fa12 stillactive, 4Fpartial/59%+120sstack testunconfirmedcleanup1014/read_input631. Evidence83c0c14f/live logs preserved; no qualifiedwhole243verdict/no sourceedit/no interrupt yet. Original6notreplayed, formal54BLOCKED. Rootread-onlydiagnosis active; original6hdeadline/cleanupcontract unchanged. NEXT boundedRootdisposition/currentterminal+actualpartial/INFRA/interrupted evidence/HF, nofallthrough. Source33/MFe43/reviews7fd4+71fa+9ef held; native/default/portal/VERSION/release/finaltrain/merge/deploy/full6OPEN, Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge; sync99892LOCK_HELD. |",
         "commit_message": "docs: preserve live startup control failures and blocked cleanup evidence",
         "scope": "LIVE_READONLY_OBSERVATION_NOT_TERMINAL_OR_PHASE_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_remaining243_live_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes())}))

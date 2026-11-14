"""Record the real current qualification failure and exact next ownership."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
ext = lambda p: Path("\\\\?\\" + str(p))
sha = lambda b: hashlib.sha256(b).hexdigest()
N = ext(C / "current-native-quote6-fix4-delta-pregate-r17-3")
raw = (N / "RESULT.json").read_bytes()
assert sha(raw) == "7aa2e32fe1adb480fb4977737e58015dc3877f151f383126a9cbcd7b85f7e318"
result = json.loads(raw)
assert result["exit"] == result["pregate_process_exit"] == 1
assert result["head"] == "e1cf1e59cca22da21855268cb1b15d96f856b988"
assert result["included_RAW_and_all_metadata_before_after_exact"]
assert result["actual_affected_paths"] == [] and not result["required_affected_obligations_present"]
assert result["git_metadata_count"] == 2591 and result["physical_included_count"] == 2590
stdout = (N / "PREGATE.stdout.log").read_bytes()
assert sha(stdout) == result["stdout_sha256"]
assert "Found 7 errors in 2 files (checked 6 source files)" in stdout.decode("utf-8")
for name, pin in (("BEFORE.json", result["before_sha256"]), ("AFTER.json", result["after_sha256"])):
    assert sha((N / name).read_bytes()) == pin
assert (N / "BEFORE.json").read_bytes() == (N / "AFTER.json").read_bytes()
review = ext(C / "first-unit-real-guard-account-producer-r17-v1/root-independent-source4-review-r17-v1/ROOT_SOURCE4_REVIEW.json")
assert sha(review.read_bytes()) == "8f5dee33a3f923edebddadb6cdfd8963ddf9bcb338970d3e32aca84620ffe5a3"
now = (
    "ANSWER " + datetime.now(timezone.utc).isoformat() +
    " TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. "
    "Current quote6 source e1cf1e59/44a9 Native4b1/PFSbca7/Service2b76/runtimeTestcba8/serviceTest1655/arch6b06; lower3 and Engineafa52 RAW held. "
    "Actual current SafePG6 TERMINAL RED7errors2files checked6, result7aa2e32f (stdout e06aeff6); all2591metadata2590publicRAW before/after held. "
    "Native remaining1 at5988 owned recovery_source; PFS remaining6 at1051/1058/1066/7172/7206/7306 owned postcommit_controls. Cache-only minimal corrections active; preserve same original-kind guards, roles/Root/retirement/financial math and no Any/cast/ignore/waiver. "
    "Original PG35RED93de and Native full14 diagnostic9372 preserved, no GREEN upgrade. Architecture+hardening REQUIRED but not reached; runtime14 UNRUN. "
    "Actual Engine-only failed54 on866c TERMINAL54PASS0other/CLEAN123.3s8868af; originalR16H9P55Ff27a and bounded9reuse4380 remain historical/narrow, no fresh63/64 or newNative runtime credit. "
    "Original failed E2 exact selector is tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]; UNIT guard/account stale on same committed cut, seven roots/freshmarket held. "
    "R17 first-flat MARKET/restart4 a0ae/3f4c/5dc9/d2ee frozen907011+5a322; independent whole4 source review CLOSED0/8f5dee33, not yet integrated/type/runtime. "
    "Factory cache R3 healthy globals-is typo and entry-only census blocking CLOSE found; author native_quote_integrated_review fixing R4, postcommit_controls independent reviewer. Full CoreOMS/admin wiring/Core-origin/candle-original-observation producers remain OPEN. "
    "Next fix remaining2files then current canonical qualification; integrate qualified R17 producer4 and run union NEW14+NEW4+actualfailedE2=19 once on changed dependencies, not old54 replay. "
    "FullPhase5/all17 exits/architecture/hardening/H1-H5/V/Linux+nativeARM/batchreview/verifiedmerges/requiredrelease-deploy/default/laptopoff/fills/protection/recovery/performance OPEN. "
    "Queue173->188->181 remains DRAFT/unready/noautomerge; external4reference-only8ae7 retained. P6 cache-only producer/schema leases adjacent, physical app/router/deploy/LIVE held. "
    "SYNC56094 LOCK_HELD1, ignored-cache/sharedmemory GitHub mirror UNCONFIRMED; ordinary tracked source/doc pushes verified. Protected bootstrap NAME/OID007 metadata only; unsafe original3da9 not executed."
)
rows = {
    "| Phase 5 full closure |": "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Actual Enginefailed54 PASS8868 on866c; original E2[commit] still REDf27a. Currentquote6 e1cf SafePG7errors2files7aa2; fixes owned, no runtime acceptance. R17 producer4 SOURCEreviewCLOSED0/8f5d; factory R4 correcting found defects. All17exits/gates/review/merges/release-deploy OPEN. |",
    "| P5 Native-owned PAPER quote consumer |": "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source Native +postcommit_controls PFS / win-naji; PR181 | Actual current strict6 RED7errors2files7aa2 on e1cf/44a9, all2591meta2590RAWheld. Four other selected files type-clean in failed batch, not whole acceptance. Minimal Native1/PFS6 cache repairs active. Original35RED93de/fullNative14-9372 retained. Architecture+hardening not reached/REQUIRED; runtime14 UNRUN. |",
    "| P5 first-flat native financial observation |": "| P5 first-flat native financial observation | RootCodex01a1d35d / postcommit_controls FROZEN / win-naji; PR181 | Source4 genuine pre-admission MARKET/pairedFULL +strictcoldrestart +4newcontrols frozen907011/5a322 with independent whole4 SOURCEreview CLOSED0/8f5dee33. Originalflatrefusal/math/oracles/ABIs unchanged. Typed-base derivative a0ae must carry latest PFS corrections; integration/types/runtime/default/fullacceptance OPEN. |",
    "| P5 genuine native PAPER input factory |": "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review author +postcommit_controls independent review / win-naji; PR181 | Cache-only4lease4e53. R1-R3 source UNQUALIFIED: actual healthy globals-is typo and INV20 entry-census blocksCLOSE; author correcting R4, originalcollect virtualchain auth required. No physicalfactoryintegration/runtime. FullCoreOMS/adminrouting/Core-origin/candle observation producer/default/phase acceptance OPEN. |"
}
checkpoint = (
    "Current checkpoint (2026-11-14): Phase5 and draft PR181 remain OPEN. "
    "نجحت اختبارات المخاطر الـ54 التي فشلت سابقا على تعديل Engine866c فقط (8868af، تنظيف سليم). "
    "المسار الكامل لم يحقق أول قبول PAPER: اختبار E2 الأصلي [commit] ما زال فاشلا بسبب تقادم الحالة المالية التي يعتمد عليها الحساب وضابط المخاطر. "
    "أدخلت إصلاحات Native/PFS/Service والاختبار الفعلي في e1cf؛ الفحص الحالي strict6 انتهى RED بسبعة أخطاء في ملفين (7aa2e32f)، مع تطابق جميع2591 بيانات Git و2590 ملفا عاما قبل الفحص وبعده. "
    "الأخطاء الـ35 السابقة وتشخيص Native14 محفوظة؛ العمارة والتحصين لم يصلا إلى التنفيذ، واختبارات14 لم تنفذ. "
    "إصلاح Native1 وPFS6 تحت مالكيهما. تعديل النشر المالي MARKET قبل القبول والاستعادة بعد إعادة التشغيل، ومعه4 اختبارات جديدة، اجتاز مراجعة المصدر المستقلة8f5dee33؛ دمجه وفحص أنواعه وتشغيله ما زالت مطلوبة. "
    "مراجعة وصلة البيانات الجديدة كشفت خطأ رفض المسار الصحيح وحجب CLOSE بسبب متطلبات ENTRY؛ نسخة R4 تصححهما، والنسخ السابقة غير مؤهلة. "
    "بعد تأهيل المصدر الحالي يدمج تعديل MARKET، ثم تنفذ مجموعة19 مرة واحدة:14 جديدة+4 جديدة+اختبار E2 الفاشل نفسه، مع إعادة تأهيل المدخلات المتأثرة. "
    "ربط Core/OMS/admin ومصدر هوية Core ومصدر زمن مشاهدة الشموع، وجميع17 شروط الإغلاق والبوابات الشاملة وARM والمراجعة والدمج والإصدار والنشر، تبقى OPEN. "
    "HANDOFF records exact owners and evidence; no component pass is whole-phase acceptance."
)
updates = []
for root in (W, R):
    path = root / "docs/HANDOFF.md"
    before = path.read_bytes()
    lines = before.decode("utf-8").splitlines()
    current = [i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line]
    assert len(current) == 1
    lines[current[0]] = now
    for prefix, value in rows.items():
        indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(indexes) == 1, prefix
        lines[indexes[0]] = value
    updates.append((path, before, ("\n".join(lines) + "\n").encode("utf-8")))
    path = root / "docs/evidence/phase-5/report.md"
    before = path.read_bytes()
    text = before.decode("utf-8")
    start = text.index("Current checkpoint (2026-11-14):")
    end = text.index("\n\nHistorical checkpoint below", start)
    updates.append((path, before, (text[:start] + checkpoint + text[end:]).encode("utf-8")))
for path, before, after in updates:
    assert path.read_bytes() == before
for path, before, after in updates:
    path.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "add", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=environment, check=True)
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "-m", "docs: preserve current seven quote typing errors and source review"], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
print("RESULT_RECORDED", sha(raw))

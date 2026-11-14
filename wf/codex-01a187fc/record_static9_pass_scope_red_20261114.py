"""Preserve the successful static checks and the rejected incomplete impact map."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
N = Path("\\\\?\\" + str(C / "current-native-quote9-pfs1-delta-pregate-r17-5"))
raw = (N / "RESULT.json").read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(raw) == "1185fb7ee0da7d23f5b20b640ce69bc3b6005c317e5ac83caf39cc7544b18b7e"
result = json.loads(raw)
assert result["head"] == "cdae8ce6922270d5574cba0fad74aa0abee2676d"
assert result["pregate_process_exit"] == 0 and result["exit"] == 1
assert result["included_RAW_and_all_metadata_before_after_exact"]
assert len(result["actual_affected_paths"]) == 36
assert "tests/architecture" in result["actual_affected_paths"]
assert "tests/hardening" not in result["actual_affected_paths"]
assert not result["required_affected_obligations_present"]
assert sha((N / "PREGATE.stdout.log").read_bytes()) == result["stdout_sha256"]
assert sha((N / "BEFORE.json").read_bytes()) == sha((N / "AFTER.json").read_bytes()) == result["before_sha256"] == result["after_sha256"]
now = (
    "ANSWER " + datetime.now(timezone.utc).isoformat() +
    " TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. "
    "CURRENT Source9 cdae8ce6/72d4/PFS8eff, Native3932/Service2b76/runtimeTestcba8/serviceTest1655/arch6b06/recovery3f4c/market5dc9/observedd2ee; Engineafa52/lower3RAW held. "
    "ACTUAL strict9/configured static checks PASSED originalSafeTool8c6f process0. Root qualification result1185fb7e remainsREDexit1 because actual36pathmap includesarchitecture but omits REQUIREDhardening (directfilename-onlydetector); all2591metadata2590RAW before/after held. No relabel/guard removal/skip or repeatedMypy. "
    "NEXT actual governedLinuxA tests/architecture AND tests/hardening UNCONDITIONAL underfreshDIAG-NATIVE-GRANT-AH-R17H-A; Rootrecoverymetadata preparing, notRUNNINGyet. RealAHreceipt plus actualstatic0 can form additive dependencyqualification without changing1185; onlythen release originalunion19 new14+new4+actualfailedstoreV2[commit]. "
    "HistoricalPG35RED93de/Native14diagnostic9372/PG7RED7aa2/PG9RED1d9f2 retained. LastminimalNEWcondition fix bf9a reads same originalcurrentmachine capturedby authenticated_snapshot and passedtochecker; no predicate/math/ABI waiver. "
    "R17realfirst-flatMARKET/pairedFULL/strictOPERATINGcoldrestart source4 review8f5d+combinede06efCLOSED0, runtime4 UNRUN. Engine-only actual54PASS/CLEAN8868 on866c plus bounded9reuse4380 historical/narrow; originalR16H9P55Ff27a/firstUNITsamecutstaleguard+account baseline retained, no firstapprovedPAPER. "
    "FactoryR4 cache88cc SOURCEUNQUAL F17-01 wrapperoperationcell notearlierrooted and classify_effect donation acrossactualcaptureawait; authorR5 fixingCORE-only guard and retirement withinlease4e53, postcontrolsreview. Coreowner originalproducer exists Source5 _CHECK_SOURCE/_SourceOrigin.core; readonlyreuseproposal, no newproducerfile/ABI authorization orfakehealthfirstsnapshot. "
    "All17exits/defaultCoreOMS/admin/candleoriginalobservation/oldformatclock/peer7926/fills/protection/recovery/performance/laptopoff/H1-H5/V/fullLinuxARM/batchreview/verifiedmerges/requiredrelease-deploy OPEN. "
    "Queue173->188->181 DRAFT/unready/noautomerge; external4reference-only8ae7 retained. P6x86actualjobfinished/freeRootwindow, noARM/router/deploy/LIVErelease. P6othercache-onlyleasesadjacent. "
    "SYNC56094LOCK_HELD1/ignored-cache-sharedmemorymirrorUNCONFIRMED; ordinarytrackedpushesverified. Sharedexistingmemorydurablenote updated04ac0d7/currentstatusonlyHANDOFF. ProtectedbootstrapNAME/OID007metadataonly."
)
rows = {
    "| Phase 5 full closure |": "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Source9cdae actual strict9/staticPASSED tool0; wrapper1185 remainsRED for omittedREQUIREDhardening inactual36pathmap. Next actualArchitecture+Hardening then additivequalification andnew19. OriginalEngine-only54PASS and allfailures retained; default/full17exits/gates/ARM/review/merges/release-deploy OPEN. |",
    "| P5 Native-owned PAPER quote consumer |": "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source metadata / win-naji; PR181 | Source9cdae/Native3932/PFS8eff actualstrict9+allstaticchecksPASS tool0;1185wrapperRED1 dueactual36missinghardening. RequiredexplicitArchitecture+Hardening actualLinuxA NEXT, no detector waiver/Mypy replay. New14+4+originalE2 union19 stillUNRUN. |",
    "| P5 first-flat native financial observation |": "| P5 first-flat native financial observation | RootCodex01a1d35d / sourceowners FROZEN / win-naji; PR181 | GenuineMARKET/FULL/restart4 sourceintegrated PFS8eff/recovery3f4c/market5dc9/observedd2ee; reviews8f5d/e06ef/bf9a, actualstrict9/static tool0. Rootscope1185RED forhardening omission: explicitactualAH thennew4/E2union19 remainrequired. NoapprovedPAPER/fullacceptance. |",
    "| P5 genuine native PAPER input factory |": "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review author +postcommit_controls review / win-naji; PR181 | Cache-only4lease4e53. R4freeze88cc sourceUNQUAL F17-01 wrapperoperationcell +classify_effect donation acrossoriginalcaptureawait; R5core-only custody/retirement fixactive. Source5alreadyretainsgenuineCoreowner, reuseproposalwithoutnewproducerfiles. FullCoreOMS/admin/candleobservation/positiveallregistered/type/runtime/default/phase acceptance OPEN. |"
}
checkpoint = (
    "Current checkpoint (2026-11-14): Phase5 and draft PR181 remain OPEN. "
    "اجتاز المصدر الحالي cdae8ce6 فحص الأنواع strict9 وجميع الفحوص الثابتة الأصلية (خروج الأداة0). "
    "نتيجة المنسق1185fb7e بقيت RED: قائمة الأثر الآلية تضم36مسارا وتشمل العمارة، لكنها لا تضم التحصين الإلزامي؛ جميع2591بياناتGit و2590ملفا عاما متطابقة قبل الفحص وبعده. "
    "لا تعديل لهذه النتيجة ولا حذف للشرط ولا إعادة للفحص الناجح. التالي تشغيل العمارة والتحصين صراحة علىLinuxA، ثم ربط دليلهما الفعلي بالفحص الثابت؛ بعد التأهيل فقط تشغّل19حالة:14جديدة+4جديدة+اختبارE2الفاشل الأصلي storeV2[commit]. "
    "دُمج النشر المالي MARKET قبل القبول والحفظ الفعلي المزدوج والاستعادة الصارمة، مع4اختبارات جديدة ومراجعات مصدر مستقلة مغلقة؛ تشغيلها وأول قبولPAPER لم يتحققا بعد. "
    "نجاح54اختبار مخاطرة علىEngine866c وحده (8868af، تنظيف سليم) نتيجة جزئية. نتائجPG35/Native14/PG7/PG9الأصلية وR16H9P55F/f27a محفوظة. "
    "مراجعة وصلة البيانات الافتراضيةR4 كشفت خلل حفظ دالة العملية وتبديل المصنف أثناء انتظار الالتقاط؛ R5 تصححه مع بقاءCLOSE مستقلا عن بياناتENTRY. "
    "مصدر هويةCoreالأصلي موجود بالفعل فيSource5، وإعادة استخدامه قيد التحديد؛ لا هوية مصطنعة من أولقراءةصحة. ربطCore/OMS/admin وزمن مشاهدة الشموع والقبول الافتراضي لم يكتملوا. "
    "جميع17شروط الإغلاق والبوابات الشاملة وARM والمراجعة والدمج والإصدار والنشر تبقى OPEN. HANDOFF records exact current owners and evidence."
)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    current = [i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line]
    assert len(current) == 1
    lines[current[0]] = now
    for prefix, value in rows.items():
        matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(matches) == 1
        lines[matches[0]] = value
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    start = text.index("Current checkpoint (2026-11-14):")
    end = text.index("\n\nHistorical checkpoint below", start)
    updates.append((p, before, (text[:start] + checkpoint + text[end:]).encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before
for p, before, after in updates:
    p.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    names = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"]
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: preserve static pass and require actual hardening scope", "--", *names], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
print("STATIC_RESULT_RECORDED", sha(raw))

"""Integrate reviewed real MARKET producer and the remaining truthful type fixes."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
ext = lambda p: Path("\\\\?\\" + str(p))
sha = lambda b: hashlib.sha256(b).hexdigest()
E = ext(C / "first-unit-real-guard-account-producer-r17-v1")
P = E / "source9-quote-metadata-typing-r3-v1/no-helper-class-refinement-r5-v1/remaining-six-refinement-r6-v1"
N = ext(C / "genuine-quote-statistics-producer-r14-v1/default-native-consumer-v1/source-r14-v1/actual-safe-pg6-red7-native-return-remedy-r2-v1")
for path, expected in [
    (P / "SOURCE_FREEZE_R6.json", "d2521ca8e7c72f1080afa532d219faa56450feaf9909f60325c00dd71fc02fcb"),
    (N / "SOURCE_FREEZE_NATIVE_RETURN_RETENTION_R2.json", "6b37553daf2433bcc4c7d2c3266c440a42ba59a2bdc4d63f236973aa5295b42f"),
    (E / "root-independent-source4-review-r17-v1/ROOT_SOURCE4_REVIEW.json", "8f5dee33a3f923edebddadb6cdfd8963ddf9bcb338970d3e32aca84620ffe5a3"),
    (ext(C / "current-native-quote6-fix4-delta-pregate-r17-3/RESULT.json"), "7aa2e32fe1adb480fb4977737e58015dc3877f151f383126a9cbcd7b85f7e318"),
]:
    assert sha(path.read_bytes()) == expected
specs = [
    ("src/trader/risk/native_paper.py", N / "delivery-r2/src/trader/risk/native_paper.py", "4b1a45426825c84e5daa1d355edd7602d221e7d54552957f217aca53fc6f160c", "3932aef6be930cbd9145cbe513a50054a66a768830bcbc70d37b9ce32592cecb"),
    ("src/trader/sys/service/paper_financial_source.py", P / "delivery-r17-r6/src/trader/sys/service/paper_financial_source.py", "bca726645edd0e0dae234333b53f4fd99d3969880944c581f75442e8723eb492", "4446fffc322bb6faa64787c1984109468edc616cb8fba9c6d743ca1579a3f1a2"),
    ("src/trader/sys/service/paper_recovery.py", P / "delivery-r17-r6/src/trader/sys/service/paper_recovery.py", "dacc8af91d306050424c99dd283086cf88f4fbc72b2f702f52138f2c2e4895d6", "3f4c3e9ff03a4e0d053180f200a29bbaaae400c153a8c7b04e5570ced936ce38"),
    ("tests/unit/service/test_native_paper_market_refresh.py", P / "delivery-r17-r6/tests/unit/service/test_native_paper_market_refresh.py", "5170218c01a3b553fb93a1a25a7b7cee08a12fe1b440eda873abaf35d27c26bb", "5dc99b6486ad14fcb806208cfbb8a11f1292e0db227d55a1850b817e0a0d6885"),
    ("tests/unit/service/test_native_paper_primary_observed.py", P / "delivery-r17-r6/tests/unit/service/test_native_paper_primary_observed.py", "74b23b69a02599ac53320d25b135c828ab2369a40cfd911d57c205f828eca80c", "d2eeea08e04bf08842c5739e84d45d8ed1d29dd48afc6d031be64ef51f6e5ee0"),
]
new_bytes = {}
for name, source, before, after in specs:
    assert sha((W / name).read_bytes()) == before, name
    raw = source.read_bytes()
    assert sha(raw) == after, name
    ast.parse(raw.decode("utf-8"))
    new_bytes[name] = raw
old_pfs_path = E / "source9-quote-metadata-typing-r3-v1/no-helper-class-refinement-r5-v1/delivery-r17-r5/src/trader/sys/service/paper_financial_source.py"
old_pfs = old_pfs_path.read_bytes()
assert sha(old_pfs) == "a0aed01180ca19215d9e7486223882417c84689ae6a990287df5ef7aae06cea4"
old_tree = ast.parse(old_pfs.decode("utf-8"))
new_tree = ast.parse(new_bytes[specs[1][0]].decode("utf-8"))
for name in ["observe_flat_market", "_check_flat_market_source", "_new_market_operation", "_read_startup_mode", "refresh_market"]:
    old_node = next(n for n in ast.walk(old_tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    new_node = next(n for n in ast.walk(new_tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    assert ast.dump(old_node, include_attributes=False) == ast.dump(new_node, include_attributes=False), name
held = {
    "src/trader/sys/service/paper_service.py": "2b76491095c51a53d5abb197325e6767a3fad2e55eba83d0a8679147b34b7511",
    "tests/unit/service/test_runtime_inputs.py": "cba8821069886c2e2f2c0d32d256f864523c3d9d6b9d0519fefe3a5655b0f366",
    "tests/unit/service/test_native_paper_service.py": "16559b25d90359c48031b1f095b283a23ccfc95ea9bc75d1390d05719c2d1ecb",
    "tests/architecture/test_venue_static.py": "6b0669c3e9ddf5e03c2675aad8342a77fa5b9921c3a924d1e976c69aa4f7f584",
    "src/trader/risk/engine.py": "afa52b13059dd8652072616dbcf4117d758a7ab3a3202b0f22f1ad437eb06da3",
}
for name, expected in held.items():
    assert sha((W / name).read_bytes()) == expected
evidence = {
    "at": datetime.now(timezone.utc).isoformat(),
    "status": "REVIEWED_SOURCE5_INTEGRATED_WIP_CURRENT_TYPES_RUNTIME_PENDING",
    "reviewer": "Root01a1d35d independent of both source authors",
    "producer4_review_reused": "8f5dee33a3f923edebddadb6cdfd8963ddf9bcb338970d3e32aca84620ffe5a3",
    "remaining_type2_delta_review": "CLOSED0; fullNative dfb554 and bothPFS b280264a/53d053a0 read. Native two same-object FunctionType locals after existing native-kind guards. PFS immutable carrier native-tuple refinement after original Source Surface/current authentication, literal native tuple constructor same generator, exact original Fn7/error payload; three newly created lexical function returns get readonly native __class__ refinement. No helper/callback/Root/table/grant widened, no Any/cast/ignore.",
    "producer_functions_AST_exact_against_reviewed_typedR5": True,
    "files": [{"path": name, "before": before, "after": after} for name, source, before, after in specs],
    "held_other_source": held,
    "effective_plan": "P5 d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2; AMENDMENT5, actual E17/E19 prerequisites; existing leases93d172, Native owner unchanged",
    "failures_preserved": "OriginalPG35/93de, Native14/9372, currentPG7/7aa2 all RED; R17wrongpositiveIS and rejectedhelper/ServiceCRLF failures retained.",
    "next": "One current canonical SafePG9 against actualGREEN866c/760, strict9 botharchitecture+hardening obligations, no skip overrides; then actual union19 newly authored14+new4+originalfailedstoreV2[commit]. No preliminary repeatedPG6/PG4/type2 or old54 replay.",
    "phase5": "OPEN: defaultfactory/CoreOMS/admin/nativeproducers, full acceptance/gates/ARM/review/merges/release-deploy remain.",
}
EOUT = E / "root-combined-source5-integration-r17-v1"
assert not EOUT.exists()
evidence_raw = json.dumps(evidence, indent=2).encode("utf-8") + b"\n"
review_sha = sha(evidence_raw)
now = (
    "ANSWER " + evidence["at"] + " TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. "
    "CURRENT combined Source9 WIP: Native3932/PFS4446/Service2b76/runtimeTestcba8/serviceTest1655/arch6b06/recovery3f4c/marketTest5dc9/observedd2ee; Engineafa52/lower3 held. "
    "Root independent combined5SOURCEreview CLOSED0/" + review_sha + "; realfirst-flat MARKET beforeadmission/original pairedFULL and strictOPERATINGcoldrestart+4newcontrols integrated; originalflatrefusal/rollback/no-restamp/limits/ABIs retained. "
    "RemainingactualNative1/PFS6 type-site source repairs integrated SAMEstep, TYPES/RUNTIMEUNRUN. NextONEcurrentcanonicalSafePG9 base866c/760/83e6, no intermediatePG6+PG4/type2; BOTHarchitecture+hardeningrequired. Then actualunion19=NEW14+NEW4+originalstoreV2[commit] failedE2 only, exactASTselector190852/d025594. "
    "HISTORICAL currentat-e1cfSafePG6RED7errors2files7aa2/all2591metadata2590RAWheld; originalPG35RED93de/Native14diagnostic9372 retained, no GREENupgrade. "
    "ActualEngine-only54PASS/CLEAN123.3s8868af on866c and narrow9reuse4380 retained, no newNativewhole63/64GREEN. OriginalR16H9P55Ff27a and firstUNITsamefinancialcut account11939941266>10e9/guardABSENT withfreshmarket/sevenroots held remain actual failed baseline. "
    "Factory R4 cache-only author native_quote_integrated_review correctsR3globals-is/INV20CLOSE defects; independentpostcontrolsreview pending. CoreOMS/adminrouting/Core-origin/candle originalobservation/oldformatclock/peer7926/defaultfactory remainOPEN. "
    "All17exits/firstapprovedPAPER/fills/protection/recovery/default/laptopoff/performance/architecture/hardening/H1-H5/V/fullLinuxARM/batchreview/verifiedmerges/requiredrelease-deploy OPEN. "
    "Queue173->188->181 DRAFT/unready/noautomerge; external4reference-only8ae7 retained. P6cache-onlyleasesadjacent; app/router/deploy/LIVEheld. SYNC56094LOCK_HELD1, ignored-cache/sharedmemorymirrorUNCONFIRMED, ordinarytrackedpushesseparate. ProtectedbootstrapNAME/OID007metadataonly."
)
rows = {
    "| Phase 5 full closure |": "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. CombinedNative3932+R17producer4446/3f4c/5dc9/d2ee integratedSOURCEreviewCLOSED0; currentPG9 thenunion19next. OriginalPG35/PG7/E2RED retained; Engine-only54PASS8868 reusednarrowly. Default/full17exits/gates/ARM/review/merges/release-deploy OPEN. |",
    "| P5 Native-owned PAPER quote consumer |": "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source Native +postcommit_controls PFS FROZEN / win-naji; PR181 | SourceNative3932/PFS4446 nowintegrated with realR17producer. Rootfullfinite source reviewCLOSED0. PriorPG6RED7/7aa2 preserved; actualcurrentPG9/base866c GREEN760 and runtimeunion19 stillREQUIRED. Architecture+hardening not waived; oldorigin/default debts OPEN. |",
    "| P5 first-flat native financial observation |": "| P5 first-flat native financial observation | RootCodex01a1d35d / postcommit_controls FROZEN / win-naji; PR181 | Reviewed producer4 nowintegrated PFS4446/recovery3f4c/markettest5dc9/observedd2ee; Source8f5d whole4 and remainingtype2RootdeltaCLOSED0. Genuine pre-admission MARKET/pairedFULL, originalflatrefusal, strictOPERATINGcoldrestart+4newcontrols. FreshcurrentPG9+actualunion19/default/fullacceptance OPEN. |",
}
checkpoint = (
    "Current checkpoint (2026-11-14): Phase5 and draft PR181 remain OPEN. "
    "دُمج تعديل النشر المالي MARKET قبل أول قبول، والحفظ الفعلي المزدوج والاستعادة الصارمة بعد إعادة التشغيل، مع4 اختبارات جديدة؛ مراجعة المصدر المستقلة8f5dee33 مغلقة بلا ملاحظات مفتوحة. "
    "دُمج معه إصلاح موضعي الأخطاء السبعة في Native/PFS في نسخة واحدة (Native3932/PFS4446/recovery3f4c/market5dc9/observedd2ee)، مع ثبات بقية ملفات الوصلة والضوابط المالية. "
    "فحص الأنواع الحالي لهذه النسخة وتشغيلها ما زالا مطلوبين: التالي فحص canonical strict9 واحد، ثم مجموعة19=14 جديدة+4 جديدة+اختبار E2 الفاشل الأصلي storeV2[commit]، دون إعادة54 اختبارا ناجحا أو تجاوز العمارة والتحصين. "
    "الفحص السابق علىe1cf انتهى RED7 أخطاء في ملفين (7aa2e32f،2591بياناتGit/2590ملفاتعامة متطابقة)؛ فشل35 وتشخيصNative14 محفوظان. "
    "نجاح المخاطر54 علىEngine866c وحده (8868af، تنظيف سليم) نتيجة جزئية. أول قبول PAPER كامل لم يتحقق بعد، والنتيجة الأصليةR16H9P55F/f27a محفوظة. "
    "وصلة البيانات الافتراضية R4 تحت المراجعة بعد إصلاح خطأ رفض المسار الصحيح وحجب CLOSE؛ ربطCore/OMS/admin ومصدرا هويةCore وزمن مشاهدة الشموع لم يكتملوا. "
    "جميع17شروط الإغلاق والبوابات الشاملة وARM والمراجعة والدمج والإصدار والنشر تبقى OPEN. HANDOFF records current owners and evidence."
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
        assert len(indexes) == 1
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
for name, source, before, after in specs:
    assert sha((W / name).read_bytes()) == before
EOUT.mkdir()
(EOUT / "ROOT_REVIEWED_SOURCE5_INTEGRATION.json").write_bytes(evidence_raw)
for name, raw in new_bytes.items():
    (W / name).write_bytes(raw)
for path, before, after in updates:
    path.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    paths = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"] + (list(new_bytes) if root == W else [])
    subprocess.run(["git", "-c", "core.fsmonitor=false", "add", "--", *paths], cwd=root, env=environment, check=True)
    message = "fix: publish genuine initial paper market state before admission" if root == W else "docs: track reviewed initial paper market producer and current qualification"
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "-m", message], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(), subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip())
print("SOURCE5_REVIEW", review_sha)

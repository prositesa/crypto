"""Read-only evidence reconciliation. Does not import or execute project code."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = Path(__file__).resolve().parent
REF = "ea89c241acf19056b744892bbe4cb9c993a30cda"
PROTECTED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
facts = {}
held = {}


def git(*args):
    return subprocess.run(["git", "-C", str(R), *args], capture_output=True, check=True).stdout


def doc(path):
    # Only the explicitly named tracked document is read after its metadata guard.
    raw_meta = git("ls-tree", REF, "--", path)
    meta, name = raw_meta.rstrip(b"\n").split(b"\t")
    mode, kind, oid = meta.decode("ascii").split()
    if name.decode("ascii") != path or mode != "100644" or kind != "blob" or oid == PROTECTED:
        raise ValueError("document metadata guard")
    raw = git("show", REF + ":" + path)
    if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != oid:
        raise ValueError("document identity mismatch")
    held[("doc", path)] = raw
    facts[path] = {"ref": REF, "oid": oid, "sha256": hashlib.sha256(raw).hexdigest()}
    return raw.decode("utf-8")


def artifact(name, path, expected=None):
    path = Path(path)
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("artifact pin mismatch: " + name)
    held[("file", str(path))] = raw
    facts[name] = {"path": str(path), "sha256": digest}
    return json.loads(raw) if path.suffix == ".json" else raw.decode("utf-8")


tree = git("rev-parse", REF + "^{tree}").decode("ascii").strip()
if tree != "d8a31f45c4051a645268ef0cb148ead9699c905d":
    raise ValueError("frozen current coordination tree changed")
hf = doc("docs/HANDOFF.md")
answers = doc("docs/spec/readme-answers.md")
rules = doc("docs/spec/RULES-PRECEDENCE.md")
master = doc("docs/spec/master-prompt.md")
plan = artifact("linux_plan", R / ".cache/linux-design/PLAN.md",
                "614a85c08daca46c87c1a1e25bb1bfbbfcaeaf28a2187d3a3e1f9a9c83fbf0d7")
boundary = artifact("boundary_review", E / "BOUNDARY_REVIEW.json")

items = {
    "core20_cp": ("native-core-schema-export-proposal-v1/proposal/freeze-v1/CHECKPOINT.json", "26514d580bdd1d493754e93a2dd03916a4a9ce17d6baeb0f0e87e3b7567e1834"),
    "core20_source_review": ("native-core-schema-export-proposal-v1/independent-review-v1/SOURCE_REVIEW.json", "0151d1a73fe3189d96b8ac47578a785670a1b876a96200fe21c9a40cafc18f37"),
    "core_join3_cp": ("native-core-schema-export-proposal-v1/retained-startup-join-v1/author-v1/freeze-v3/CHECKPOINT.json", "badd7599a9902318635b1e5450aed5458b9e64f497a596ff57627318962c6e68"),
    "core_join3_source_review": ("native-core-schema-export-proposal-v1/retained-startup-join-v1/author-v1/freeze-v3/independent-current-join3-review-v1/RESULT.json", "a88094a80e05f992140414f2671b65b8bd5bc934602ad20039033be3ae015b9c"),
    "core19_adoption_request": ("native-core-schema-export-proposal-v1/physical-adoption-request-v1/contextual-agents-v1/UPDATED_ADOPTION_REQUEST.json", "218f318f8acb1f25e96903a625b6642909c8e5080d37078c95aae8469a8f4ef7"),
    "paired13_cp": ("paired-http-market-stream-cache-author-v1/repair-v3/checkpoint-004-recorder-source/CHECKPOINT.json", "7d918943a4b555e78843543c88f0bd639d9027982ee9063f5e0bc308603bc3d0"),
    "paired13_source_review": ("paired-http-market-stream-cache-author-v1/repair-v3/independent-final-review-v1/RESULT.json", None),
    "paired13_physical_preparation": ("paired-http-market-stream-cache-author-v1/physical-preparation-v1/RESULT.json", "184036aadf887df8cdbd49b35da9de2642fe01df3022705b891ca5e6b66b781b"),
    "native9_final_audit": ("router-target-selector-three-small-probe-plan-v1/actual-v1/terminal-source-author-audit-v1/FINAL_RESULT_v2.json", "1dbf24c1f207cd144273f597935421f232553518972f9e6ed42b00778cc7f769"),
    "formal206_preparation": ("router-target-selector-formal7-preparation-v1/RESULT.json", "c38aaec018f2e10822d2b5aeb7f49e95fe29f7f423ed446b522e7c4cf40d8c66"),
    "d01_parser_addedlines": ("safe-public-bootstrap-template-v1/current-d01-parser-addedlines-preflight-v1/RESULT.json", "973fe75d597067fe080e0c67f937b0178227c40e84c6ba973a74825a6d35ba78"),
}
loaded = {name: artifact(name, B / path, pin) for name, (path, pin) in items.items()}
omb = R / ".cache/external-components-20261107/current-phase56/p6-openmausbot"
reference = artifact("external_reference14", omb / "P6_REFERENCE_QUALIFICATION.json",
                     "8a7abf0f8023cf1b7bfb6b0915fa1b57f041e307a42dfd4ce08e1078cc9edee9")
captures = artifact("external_captures28", omb / "OWN_RETAINED_CAPTURE_DIGEST_QUALIFICATION.json",
                    "8df59f4efa07daf26b85341b461bde42168945761d8e0ed7eef621fe475a633e")

prs = json.loads(subprocess.run([
    "C:/Program Files/GitHub CLI/gh.exe", "pr", "list", "--repo", "prositesa/crypto",
    "--state", "open", "--limit", "100", "--json",
    "number,title,headRefName,headRefOid,isDraft,url",
], capture_output=True, check=True).stdout)
selected = [p for p in prs if p["number"] in {166, 170, 171, 172, 173, 176, 177, 178, 181, 182, 183,
                                            184, 185, 186, 187, 189, 190, 191, 192, 193, 194,
                                            195, 196, 197, 198, 199, 200, 201, 202, 203, 206}]
heads = {p["number"]: p["headRefOid"] for p in selected}
if heads[203] != REF or heads[206] != "c481c593c4f065ee9457fc6a00ed01fbb0fa6c44":
    raise ValueError("coordinator heads changed; reconcile before claiming current")

hf_labels = ["ROOT priority merge queue CURRENT", "| Current Phase5/6 external-component", "| P6 portal operator",
             "| P6 current-device", "| P6 native durable canary", "| P6 early portal device",
             "| P6 automatic post-signin", "| P6 current-account STATUS", "| P6 genuine current-account",
             "| P6 private portal", "| P6 productive VERSION", "| P6 early local Arabic",
             "| P6 paired HTTP", "| P6 safe public", "| P6 original Core public",
             "| P6 paired provider", "| P6 actual browser", "| P6 automatic backoff",
             "| P6 Core private account", "| P6 HUMAN canary", "| P6 canary completion",
             "| P6 sync/deploy", "| P6 native image", "| P6 SI9 image", "| P6 SI9 init",
             "| P56 standalone", "| P6 retained startup", "| Phase 6 full closure",
             "| User priority: full5/6"]
hf_rows = [{"line": i, "text": line} for i, line in enumerate(hf.splitlines(), 1)
           if any(label in line for label in hf_labels)]
decision_ranges = [(1891, 1897), (2023, 2029), (2084, 2099)]
decision_rows = [{"first_line": lo, "last_line": hi, "text": "\n".join(answers.splitlines()[lo - 1:hi])}
                 for lo, hi in decision_ranges]
pgs = {}
for kind in ("pg3-prep", "pg4-fast-prep"):
    directory = B / "safe-public-bootstrap-template-v1" / kind / "actual-pg"
    pgs[kind] = {"result_present": (directory / "RESULT.json").exists(),
                 "launch_context": artifact(kind + "_launch", directory / "LAUNCH_CONTEXT.json"),
                 "start": artifact(kind + "_start", directory / "START.json")}

facts_doc = {
    "observed_utc": datetime.now(UTC).isoformat(),
    "scope": "Selected coordination documents, immutable evidence and GitHub PR metadata only; no PR product-source inspection.",
    "coordination_ref": REF, "coordination_tree": tree, "pins": facts,
    "current_pr_metadata": selected, "current_handoff_rows": hf_rows,
    "later_user_decisions": decision_rows, "current_original_and_fast_pg": pgs,
    "coordinator_ownership_update": "Root-P5 owns App/testApp after06:01 claim059a; Core19 and paired13 remain physically unadopted. Cached old P5 before-pins require current qualification. No physical inspection or edit by this audit.",
    "source_review_is_not_runtime_acceptance": True,
}

rows = [
    {"id": "P6-01", "requirement": "الاعتماد على مسار Phase5 الكامل والتشغيل الافتراضي",
     "status": "OPEN", "owner": "Root-P5: PR181/financial+Store+factory owners; Root-P6 يدعم المنتج المطلوب",
     "current": "لم يثبت المسار المتكامل: إقلاع أصلي، أمر PAPER محمي واحد، حفظ، إعادة تشغيل، استعادة صحيحة. نجاحات المكونات لا تعوضه.",
     "missing": "إثبات المسار الحالي من التشغيل الافتراضي مع cleanup/recovery والاعتمادات الحالية؛ أول دور native محفوظ له.",
     "next": "Root-P5 يكمل مساره الفعلي قبل أعمال6 غير اللازمة له؛ لا تعديل ملفات مالكه من هذا التدقيق.",
     "evidence": ["decision lines2084-2099", "HF Phase6 full closure", "GitHub PR181 metadata"]},
    {"id": "P6-02", "requirement": "المتطلب العام203 وتمكين حاويات الاختبار206",
     "status": "OPEN_PENDING_CURRENT_QUALIFICATION_AND_MERGE", "owner": "Root-P6 qualification; Root-P5 final queue/merge",
     "current": "203: full host56708 لكل leg محفوظ على0a؛ PRhead ea89. original951 وfast e642 ما زالا بلا RESULT عند اللقطة. d01 test-only added7 PASS. 206head c481: مراجعة المصدر محدودة؛ actual9 على858 PASS/CLEAN، تداخل العمل الثلاثي/قدرة heavy غير مثبتين.",
     "missing": "terminal currentPG/source+tool identity ثم verified203 merge؛ cut206 الحالي ثم formal affected7/x86A-B/nativeA-B على المصدر الجديد ومراجعة batch وverified merge.",
     "next": "انتظار النتيجة الأصلية دون إعادة أو قطع؛206 وفق الخطة المجمدة بعد203 وreleasequeue. لا ترقيات لنتائج858 إلى المصدر التالي.",
     "evidence": ["d01_parser_addedlines", "native9_final_audit", "formal206_preparation", "current_original_and_fast_pg"]},
    {"id": "P6-03", "requirement": "Core/Market SchemaFact الأصلي وربط retained startup",
     "status": "SOURCE_C0_CACHE_ONLY_RUNTIME_UNRUN", "owner": "Root-P6 cache author; Root-P5 physical Core/App/testApp owner; Meta202 owner",
     "current": "Core20 sourceC0 +join3 sourceC0؛ proposal22 targets تعني19 effective writes بعد byte-held3. Contextual AGENTS جاهز. لم يُتبنَّ Core19 فعليًا. Meta202 يبقى dependency qualified only within frozen source scope.",
     "missing": "إعادة تأهيل current P5 inputs بعد تغييرات مالكها، تبنٍّ بحزم hunks محددة، typed/affected runtime controls، genuine Core1001→Root0 facts وMarket startup قبل SchemaReads.",
     "next": "Root-P5 يراجع adoption218f مقابل مدخلاته الحالية؛ يمنع whole-file stale overwrite. App/testApp ملكه، لا lease لهذا التدقيق.",
     "evidence": ["core20_cp", "core20_source_review", "core_join3_cp", "core_join3_source_review", "core19_adoption_request", "PR202 current metadata"]},
    {"id": "P6-04", "requirement": "بوابة مبكرة حقيقية: HTTP/HTTPS، pairing، CSRF/revoke، health/private reads",
     "status": "BOUNDED_COMPONENT_PASSES_INTEGRATION_OPEN", "owner": "Root-P6 portal/current owners؛ تكامل App مع Root-P5",
     "current": "199: changed41 +inherited216 PASS/CLEAN محفوظان.195 repaired8 PASS؛190 formal3253 PASS؛194 A/B12536 لكل leg؛198 failed4 PASS. device/disable وبقية الإيصالات تبقى في نطاقها.",
     "missing": "default actual server/TLS/Host/client enforcement، native UID custody، real browser display، producer/consumer cohort وcurrent integrated checks/review.",
     "next": "ربط المصدر الحالي ضمن lease متفق عليه بعد prerequisites؛ تأهيل أثر الدمج بدل إعادة نجاحات مستقلة.",
     "evidence": ["linux_plan L12", "HF rows187/190/194/195/197/198/199", "GitHub selected PR metadata"]},
    {"id": "P6-05", "requirement": "market SSE +واجهة Trade READ-ONLY وبيانات24h",
     "status": "OPEN", "owner": "Root-P6 Market200 +pairedHTTP author؛ existing early portal owner",
     "current": "200: actual134 PASS/CLEAN محفوظة. paired13 CP7d918/sourceIR1c7c/physical prep1840 فقط؛ لا فرع أو اعتماد فعلي ولا تشغيل30unit. الشرط المحتمل legacy fixture ليس فشلًا مثبتًا.",
     "missing": "pairing/retained stream/fullpayload الحقيقي، كل أزواج futures والإحصاءات24h/chart/book/trades/form disabled وواجهة عربية بحسبAm2/Am4، مع refresh/revoke/error cleanup.",
     "next": "تبنٍّ محدود للمقترح بعد المدخلات الحالية ثم genuine integration/affected controls والعرض؛ لا تأجيل Trade إلىP17 ولا React rewrite الآن.",
     "evidence": ["linux_plan L12+Amendment2+Amendment4", "paired13_cp", "paired13_source_review", "paired13_physical_preparation", "HF Market200"]},
    {"id": "P6-06", "requirement": "آليات المزوّد: HUMAN TEST، automatic canary/debt، current STATUS/private projection",
     "status": "P6_IMPLEMENTATION_AND_ACCOUNT_FREE_INTEGRATION_OPEN_REAL_SIGNIN_DEFERRED", "owner": "Root-P6 existing providers/Core/portal owners؛ future account act user atP7/P8 acceptance",
     "current": "182-193 تحمل نجاحات Linux محدودة موثقة؛193 failed23 corrected23 PASS مع old RED محفوظ. لا current default/native whole cohort acceptance.",
     "missing": "تكامل آليات6 وعقود budgets/revocation/lifetime/metadata والتشغيل الأصلي؛ سجل دين منفصل للحسابات الحقيقية.",
     "next": "إكمال المنتج والفحوص المستقلة عن الحساب ضمن6. تسجيل الدخول/renewal/real signed-in captures/firstcanary/L0-L1 ينتظر قبول7/8، ولا يُطلب من المستخدم الآن.",
     "evidence": ["readme lines2023-2029", "readme lines2084-2099", "boundary_review", "HF provider rows182-193"]},
    {"id": "P6-07", "requirement": "VERSION/cohort/schema compatibility +native release observation",
     "status": "OPEN", "owner": "Root-P6 Native201/Version196؛ Core/Meta producer owners",
     "current": "196: Linux14 (failed11+MF3) PASS في نطاقه، old265 RED محفوظ. Native201 currenthead مثبت بالـGitHub؛58case runtime ما زالت UNRUN حسب تسليم Root.",
     "missing": "actual native platform facts وreaders/cohort/rollback/installed helper binding؛ SchemaFact unknown يبقىHOLD لا default schema0 أو مختلق.",
     "next": "التأهيل الفعلي على source/inputs الحالي بعد Core/Meta joins مع نفس original runner؛ لا تكرار 196 الناجح بلا أثر جديد.",
     "evidence": ["HF VERSION196", "core19_adoption_request", "GitHub PR201+202 metadata", "Root current bounded assignment"]},
    {"id": "P6-08", "requirement": "Root/Core/SafeBox native roles، الصورة والتركيب والإصدار",
     "status": "OPEN", "owner": "Root-P6 SI9/image/Root owners؛ Root-P5 dependency integration",
     "current": "176 native66 diagnostic وRoot mechanical controls أدلة محدودة؛ image178 old full7785+2FAIL محفوظ، لا actual derivative/installed roles acceptance. Q-SI3/A3 يبقي Linux vault/KeyManager إلىSI9.",
     "missing": "image/kit source identity، native UID/cap/RO/healthcheck/cleanup، original factory/cohort/Root helpers وrelease/rollback الحالي. لا قبول من ملفات صورة أوSourceC0 وحدها.",
     "next": "إتمام actual producer/image/role qualification ضمن leases الحالية بعد prerequisites؛ لا قراءةbootstrap المحمي ولا إجراءاتRouterOS من هذا التدقيق.",
     "evidence": ["HF rows176/178/SI9/RouteB", "linux_plan", "rules precedence Q-SI3/A3"]},
    {"id": "P6-09", "requirement": "إضافات GitHub المختارة والاستفادة المطلوبة منها",
     "status": "REFERENCE_QUALIFICATION_COMPLETE_PRODUCT_OBLIGATIONS_OPEN", "owner": "Root-P6 component/current producer owners",
     "current": "OpenMausBot14cases و28 retained capture digests مؤهلان مرجعيًا؛ لا نسخenterprise ولاruntime dependency أوnewcaptures. ليست الإضافات مجمدة أو متروكة.",
     "missing": "المتطلبات التشغيلية ذات الصلة في rows03-08: own pins/native/UID/ARM/default/release؛ لا إعادة البحث أوالتسجيلات الناجحة.",
     "next": "reuse actual CP/reference evidence وربط measured gaps بمنتجات6 الحالية؛ أي التقاط يحتاج حسابًا يتبع تأجيل7/8.",
     "evidence": ["external_reference14", "external_captures28", "HF external component row"]},
    {"id": "P6-10", "requirement": "الناقل النهائي والقبول المستقل المتكامل",
     "status": "OPEN", "owner": "Root-P5 priority merge coordinator +Root-P6 integrated owners/reviewers",
     "current": "لا whole6 GREEN ولا كلPRs merged. المصدرC0/فحص مكوّن/mergeability لا تعني قبولًا. النتائج التاريخية وفحوص الإصلاح تحتفظ بهويتها.",
     "missing": "current joined inputs/source gates، ONE final carrier/x86 full/nativeA-B/integrated review ثم expected-head verified ordinary merges؛ delta exception فقط بشروط1897 الستة.",
     "next": "203→206 فور استحقاقهما كدعم مطلوب، ثم تكامل full5/6 بالترتيب الحالي؛ لا whole gates وسيطة غير المبررة ولا تشغيل7–20.",
     "evidence": ["readme lines1891-1897", "master M84/M85", "HF priority queue", "GitHub selected PR metadata"]},
    {"id": "P6-11", "requirement": "نشر/تشغيل النسخة المعتمدة وتوثيقها ومزامنتها",
     "status": "OPEN", "owner": "Root release/deploy/sync coordinator؛ user onlyRouterOS/LIVE acts عند استحقاقها",
     "current": "إيصالات sync/deploy mutex محدودة موجودة؛ current final release/deploy/shared sync غير مثبت. لا laptop-off شرط تشغيلي جديد ولا حاجة لرأس مال/حساب الآن.",
     "missing": "official deploy/self-check/rollback وإثبات الخدمة الأصلية علىrouter +phase report/currentHANDOFF/shared memory/sync verified بعد merges. لا تشغيل المنتج علىWindows.",
     "next": "بعد نجاح القبول والنقل النهائي ينفّذ المالك النشر والمزامنة بالأدوات الأصلية ويثبت النتيجة؛ لا إعلانCLOSED قبل اكتمال ذلك.",
     "evidence": ["rules precedence Linux amendment", "linux_plan L12", "HF sync/deploy andPhase6 rows", "master M84/M85"]},
]
result = {
    "schema": "phase6-effective-exit-audit-v1", "observed_utc": facts_doc["observed_utc"],
    "status": "PHASE6_OPEN", "rows": rows,
    "effective_scope": {
        "linux_plan_sha256": facts["linux_plan"]["sha256"],
        "L12": "lines586-623", "Amendment2": "lines749-760", "Amendment4": "lines770-776",
        "provider_defer": "SIGNIN-AT-P7-P8-ACCEPTANCE-20261113 is a later explicit timing amendment for real account work; not permission to drop P6 mechanisms.",
        "current_pause": "PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117 pauses all later-phase development/tests/helpers. Preserve now and resume same saved phases after actual5/6 closure.",
        "not_a_conflict_requiring_user": "These decisions coexist: account-free P6 implementation/acceptance now; real-account prerequisites named as deferred7/8 obligations, never markedPASS. Trade24h remains6 byAm4.",
        "mapping_conflict_if_encountered": "Any older exit map still requiring real signed-in L0/L1/canary for6 conflicts with the explicit later2029 timing decision and must be reconciled in the existing acceptance record; this audit does not silently mark itcomplete.",
    },
    "priority": "FullPhase5 startup→one protectedPAPER→save→restart→recover first, first native slot. Root queue203→206→actual5support. No new independent feature work.",
    "no_user_action_requested_now": True,
    "facts_file": "FACTS.json", "boundary_review_file": "BOUNDARY_REVIEW.json",
    "limits": "Read-only current coordination/evidence audit, not new whole-source review or runtime acceptance; no code/UI/test/deploy/merge/network-provider act. GitHub access metadata only. No protectedbody read.",
}

for (kind, path), raw in held.items():
    current = git("show", REF + ":" + path) if kind == "doc" else Path(path).read_bytes()
    if current != raw:
        raise ValueError("audit input changed: " + path)
for name, content in (("FACTS.json", facts_doc), ("RESULT.json", result)):
    path = E / name
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
checkpoint = {"status": "READONLY_AUDIT_COMPLETE_PHASE6_OPEN", "rows": len(rows),
              "files": {name: hashlib.sha256((E / name).read_bytes()).hexdigest()
                        for name in ("AUDIT.py", "FACTS.json", "RESULT.json", "BOUNDARY_REVIEW.json")},
              "all_consumed_inputs_unchanged": True, "product_code_imported": False,
              "tests_or_runtime_started": False, "source_or_shared_HF_modified": False}
(E / "CHECKPOINT.json").write_text(json.dumps(checkpoint, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": checkpoint["status"], "rows": len(rows), "files": checkpoint["files"],
                  "checkpoint_sha256": hashlib.sha256((E / "CHECKPOINT.json").read_bytes()).hexdigest()}))

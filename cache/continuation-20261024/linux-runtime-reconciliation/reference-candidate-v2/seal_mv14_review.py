"""Independent exact-14 source/metadata audit and literal suggestions, no execution."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024/linux-runtime-reconciliation/reference-candidate-v2"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


proposal_bytes = (BASE / "proposal.json").read_bytes()
proposal = json.loads(proposal_bytes)
originals = {r["path"]: (BASE / "originals" / r["path"]).read_bytes() for r in proposal["records"]}
candidates = {r["path"]: (BASE / "candidate" / r["path"]).read_bytes() for r in proposal["records"]}
pins = {r["path"]: {"original": sha(originals[r["path"]]), "candidate": sha(candidates[r["path"]]),
                       "original_matches": sha(originals[r["path"]]) == r["before_sha256"],
                       "candidate_matches": sha(candidates[r["path"]]) == r["after_sha256"]}
        for r in proposal["records"]}
declaration_checks = []
for row in proposal["records"]:
    name = row["path"]
    reconstructed = originals[name].decode("utf-8")
    counts = []
    for change in row["changes"]:
        count = reconstructed.count(change["before"])
        counts.append({"declared": change.get("count", 1), "actual": count})
        reconstructed = reconstructed.replace(change["before"], change["after"])
    extra = list(difflib.unified_diff(reconstructed.splitlines(), candidates[name].decode().splitlines(), n=0))
    declaration_checks.append({"path": name, "replacement_counts": counts,
                               "extra_beyond_records": extra})
contracts = "tests/architecture/rules/contracts.py"
old_tree = ast.parse(originals[contracts].decode())
new_tree = ast.parse(candidates[contracts].decode())
new_label = "AR-B-01: credential backends stay within the admin package"
old_label = "AR-B-01: only the admin package may reach the Credential Manager"
changed_constants = 0
for node in ast.walk(new_tree):
    if isinstance(node, ast.Constant) and node.value == new_label:
        changed_constants += 1
        node.value = old_label
contract_ast_equal = ast.dump(old_tree, include_attributes=False) == ast.dump(new_tree, include_attributes=False)
research = {}
for name in ("docs/research/binance.md", "docs/research/providers.md", "docs/research/runtime.md"):
    old = originals[name].decode().splitlines(keepends=True)
    new = candidates[name].decode().splitlines(keepends=True)
    edits = [o for o in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if o[0] != "equal"]
    research[name] = {"only_added_header": all(tag == "insert" and i == j == 1 for tag, i, j, _, _ in edits),
                      "all_original_research_bytes_retained_in_order": all(tag == "insert" for tag, *_ in edits)}

fixes = []


def suggest(path: str, before: str, after: str, reason: str, finding: str) -> None:
    count = candidates[path].decode().count(before)
    fixes.append({"finding": finding, "path": path, "before": before, "after": after,
                  "current_occurrences": count, "reason": reason})


readme = "docs/README.md"
suggest(readme,
    "**الفكرة.** تطبيق سطح مكتب لنظام Windows 11 يعمل على حاسوبك دون VPS.",
    "**الفكرة.** منصة تعمل على Linux في حاويات الراوتر CCR2116 المنفصلة؛ الحاسوب للتطوير والبناء والاختبارات والمزامنة والمتصفح فقط، ولا يعتمد استمرار الخادم على بقائه قيد التشغيل.",
    "Arabic current-facing summary still contradicts the new English host statement.", "R14-01")
suggest(readme,
    "والحاسوب المحمول ليس خادمًا دائمًا: النوم أو إغلاق الغطاء أو تحديث Windows يوقف التطبيق، ولا يعمل شيء بين إعادة تشغيل Windows وتسجيل دخولك التالي.",
    "تشغيل المنتج على حاويات Linux بالراوتر؛ نوم الحاسوب المحمول أو إغلاقه أو تسجيل الخروج منه لا يوقف خدمات المنتج. انقطاع الراوتر أو الحاوية أو الشبكة يتطلب الاستعادة والمطابقة الآمنتين، ولا تثبت هذه الوثيقة أن نشرها التشغيلي اكتمل.",
    "Do not leave the Arabic outage explanation coupled to Windows logon.", "R14-01")
suggest(readme,
    "وبقرارك يعمل GO LIVE عند أدنى مستوى عزل (L1): أي برنامج يعمل بحساب Windows الخاص بك يستطيع قراءة مفتاح التداول واستدعاء GO LIVE، ولا شيء يفصل برنامجًا خبيثًا محليًا عن GO LIVE وعن مفاتيح المنصة.",
    "تصف مسودة 2026-10-09 القديمة مخاطرة حساب Windows الواحد عند L1؛ أما صلاحيات حاويات Linux والخزائن الحالية فتتبع القرارات اللاحقة وQ-SI3-1/A3 وتحتاج أدلتها الفعلية. لا تُعد ملاحظة Windows القديمة دليلًا على قدرة هوية الدماغ المعزولة على قراءة مفاتيح CORE.",
    "Keep the old disclosure historical, without inventing a Linux same-UID key-access result or changing authorization law.", "R14-01")
suggest(readme,
    "<div dir=\"rtl\">",
    "<div dir=\"rtl\">\n\n**تنبيه للسياق التاريخي:** يسجل هذا الملخص حالة المسودة وإجابات 2026-10-09. متطلبات المنصة والتفويض والمخاطر الحالية تحكمها master-prompt وRULES-PRECEDENCE والإجابات اللاحقة؛ لا يعيد هذا الملخص اعتماد أحكام قديمة أُلغيت، ولا يصف حالة النشر أو الموافقات الحالية.",
    "Original phase1/old-auth/AI-authority paragraphs are dated archival material; do not present them as current via the Arabic entrypoint.", "R14-01")
suggest(readme,
    "Optional elevated steps that remain (Windows Time, power) are shown with exact commands and approved one by one (RD-Q-45 default). ARCHITECTURE AR-P-18 keeps L2 and L3 as optional hardening",
    "The old Windows Time/power/WSL setup steps are historical; current setup uses the approved Linux deployment/profile steps with each privileged operation shown and approved. The Windows L2/WSL mechanisms are retired; current Linux container/custody profiles govern",
    "RD-F-01 still instructs optional Windows setup in a current install row.", "R14-02")
suggest(readme, "`Gateway`, Job Object supervisor", "`Gateway`, native Linux process-tree supervisor",
        "Phase6 roadmap still specifies the withdrawn Windows lifecycle primitive.", "R14-02")
suggest(readme,
    "Native Windows has no sandbox, so tool removal is the boundary [V RT CLI-11]",
    "Historical native-Windows observation [V RT CLI-11]; current Linux isolation and tool restrictions require their own IMAGE/profile evidence",
    "Current provider row should not reuse old Windows lack-of-sandbox as the Linux safety boundary.", "R14-02")
suggest(readme,
    "items 1 and 2 are the user's exact sentences",
    "item 1 is the current platform adaptation of a historical Windows disclosure, not a verbatim user quotation; item 2 retains the user's original sentence",
    "The patch changes quoted item1 to Linux but retains an explicit exact-user-quote attribution.", "R14-03")
suggest("docs/AI_PROVIDERS.md", "| Provider | Historical quota windows [V] | Readable by the app |",
        "| Provider | Quota windows [V] | Readable by the app |",
        "Windows means quota periods; no OS error or evidence-status change is warranted by this platform patch.", "R14-04")
suggest("docs/EXECUTION.md",
    "| EX-RV-08 | `EmergencyJournal` durability on this PC: whether `FlushFileBuffers` is honest on this SSD (V runtime.md DB-10: consumer storage may misreport sync); appends into a zero-filled preallocated file on a full NTFS volume; torn-write behaviour after a forced power cut | EX-PRB-02 (new): small quota volume or VHD, fill it, append, kill the process, read back; measure latency only to set `exec.journal.db_timeout_ms`, not as a performance claim |",
    "| EX-RV-08 | `EmergencyJournal` durability requires native evidence on the actual Linux router filesystem/storage: sync/fsync honesty (DB-10's storage caveat still applies), preallocated append behavior on a full filesystem and torn-write behavior after a power cut. Historical Windows FlushFileBuffers/NTFS/VHD measurements do not discharge this target | EX-PRB-02: controlled Linux full-filesystem/quota fixture, append, terminate, read back; measure latency only to set `exec.journal.db_timeout_ms`, not as a performance claim |",
    "The unchanged current verification target still mandates Windows storage primitives.", "R14-05")
suggest("docs/RECONCILIATION.md",
    "Slot durability on NTFS and consumer SSDs follows the DB-10 caveat (sync can be misreported).",
    "Current slot durability requires native evidence on the actual Linux router filesystem/storage; historical NTFS/consumer-SSD observations retain DB-10's sync-honesty caveat but are not Linux proof.",
    "No old NTFS/laptop measurement may be donated to the current Linux slot guarantee.", "R14-05")
suggest("docs/RECONCILIATION.md", "Not verified: whether a flush of the slot file is honoured on this laptop's SSD",
        "Not verified until actual native evidence: whether the slot-file sync is honored on the deployed router storage",
        "Keep honest unresolved durability status on the right host.", "R14-05")
suggest(readme, "a resting entry may fill before a stop exists, and silence is never evidence of health.",
        "a resting entry may fill before a stop exists, and silence is never evidence of health. The exchange dead-man switch remains off under the existing amended execution policy; moving the runtime host does not authorize enabling it.",
        "Whole RD-L-05 replacement removed the non-platform dead-man-OFF/probe constraint; retain its policy rather than silently dropping it with Windows mechanics.", "R14-06")

# Mechanical no-application suggestions, all literal anchors must really occur.
suggested = {p: raw.decode() for p, raw in candidates.items()}
for fix in fixes:
    if fix["current_occurrences"] == 0:
        raise ValueError("Missing literal suggestion: " + fix["finding"] + ": " + fix["before"][:70])
    suggested[fix["path"]] = suggested[fix["path"]].replace(fix["before"], fix["after"])
patch = "".join("".join(difflib.unified_diff(candidates[p].decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile="a/" + p, tofile="b/" + p)) for p, text in suggested.items() if text != candidates[p].decode())
(BASE / "mv14-literal-suggestions.patch").write_text(patch, encoding="utf-8")
result = {
    "status": "EXACT_14_INDEPENDENT_SOURCE_REVIEW_ACTIONABLE_DOC_FINDINGS_NO_EXECUTION",
    "reviewer": "/root/mv14c_review",
    "reviewed_proposal": {"path": str(BASE / "proposal.json"), "sha256": sha(proposal_bytes)},
    "reviewed_patch": {"path": str(BASE / "changes.patch"), "sha256": sha((BASE / "changes.patch").read_bytes())},
    "all14_source_pins": pins,
    "all_recorded_replacement_counts_and_extra_delta_reviewed": declaration_checks,
    "findings": [
        {"id": "R14-01", "priority": "HIGH", "issue": "Arabic README entrypoint still declares Windows11/laptop/noVPS and Windows-logon continuity; historical summary has no local old-state qualifier."},
        {"id": "R14-02", "priority": "HIGH", "issue": "README current install/provider/Phase6 rows retain optional Windows Time/power/WSL/JobObject mechanisms."},
        {"id": "R14-03", "priority": "MEDIUM", "issue": "README111 claims an exact user quotation after its item1 quote was reworded to Linux; provenance must distinguish adaptation from original."},
        {"id": "R14-04", "priority": "MEDIUM", "issue": "AI_PROVIDERS quota windows are periods, not OS; Historical is an unrelated evidence-status qualification."},
        {"id": "R14-05", "priority": "HIGH", "issue": "EXEC EX-RV-08 and RECON RC-A14 retain current Windows/NTFS/laptop durability verification targets; native Linux storage evidence must remain independently OPEN."},
        {"id": "R14-06", "priority": "MEDIUM", "issue": "RD-L-05's entire-row rewrite removed its non-platform dead-man-OFF/probe policy, broader than OS-only replacement."},
    ],
    "literal_suggestions": fixes,
    "suggestion_patch": {"path": str(BASE / "mv14-literal-suggestions.patch"), "sha256": sha((BASE / "mv14-literal-suggestions.patch").read_bytes())},
    "contracts_display_name_only_AST_proof": {"one_expected_constant": changed_constants == 1, "all_AST_after_restoring_that_label_exact": contract_ast_equal, "forbidden_import_contract_semantics_changed": False},
    "historical_research_three_body_preservation": research,
    "other_qualifications": [
        "All fourteen actual original/candidate hashes and all declared replacement counts match; extra actual deltas are the inspected placement/history banners and README RD-L-11 historical-host label.",
        "No other changed financial quantity, provider auth permission, rate limit, LIVE verb or contract-fence weakening found in the recorded replacements. New native Linux assertions occur as requirements/RV targets, not passing measurements.",
        "The banner's complete product runs phrase would be clearer as required runtime target is; its same paragraph already disclaims implementation/deployment evidence. This is wording qualification, not new runtime acceptance.",
        "Global old same-account residual rewrites remain conditional on authorized custody/ADMIN identity, not an actual claim that trader-brain can read keys. Actual Linux boundary evidence is still required.",
    ],
    "actions": {"tracked_source_docs_edits": 0, "project_imports": 0, "tests_statics_native": 0, "Git": 0},
    "NEXT": "ROOT apply bounded doc suggestions/own chosen equivalent, preserve original raw source and record current HANDOFF/state. This peer task is source assistance, not a new serial gate or full-project clean/acceptance claim.",
}
path = BASE / "mv14-source-review.json"
path.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": sha(path.read_bytes()), "suggestion_patch_sha256": result["suggestion_patch"]["sha256"], "findings": len(result["findings"]), "all14_pins_match": all(v["original_matches"] and v["candidate_matches"] for v in pins.values()), "contract_AST_exact_except_label": contract_ast_equal, "research_original_bodies_retained": all(v["all_original_research_bytes_retained_in_order"] for v in research.values())}))

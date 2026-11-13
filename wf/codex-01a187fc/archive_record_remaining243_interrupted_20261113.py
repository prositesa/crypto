"""Preserve actual interrupted artifacts and prepare truthful terminal HANDOFF."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-remaining243-v1"
LABEL = "DIAG-P6-STARTUP-REMAINING243-A"
N = E / LABEL
A = E / "interrupted-artifacts-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def io(path: Path) -> Path:
    assert path.is_absolute() and path.is_relative_to(R) and ".." not in path.parts
    assert not path.is_symlink()
    return Path("\\\\?\\" + str(path))


outer = json.loads((N / "OUTER_RESULT.json").read_bytes())
receipt_path = R / ".cache/integration/receipts" / (LABEL + ".json")
receipt_raw = receipt_path.read_bytes()
receipt = json.loads(receipt_raw)
assert outer["exit"] == receipt["exit"] == 3 and outer["included_RAW_and_all_metadata_before_after_exact"] is True
assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
assert receipt["before"]["head"] == receipt["after"]["head"] == "6022deb708bd66cd6e354048e1de45047edcab47"
assert (N / "BEFORE.json").read_bytes() == (N / "AFTER.json").read_bytes()
F = Path(receipt["worktree"])
run = F / ".cache/linux-gate" / LABEL / "run-0001"
assert not io(run / "summary.json").exists() and not (N / "ROOT_ACTUAL_RESULT.json").exists()
interruption_raw = (E / "interruption-v1/RESULT.json").read_bytes()
assert sha(interruption_raw) == "3854b835bd9aa1d1e145164808f631eff42e9d7160a3d7c00651c774ec4c066e"
interruption = json.loads(interruption_raw)
assert interruption["exit"] == 0 and interruption["exact_id_absent"] is True and interruption["original_label_absent"] is True
assert not A.exists()
A.mkdir()
items = {"pytest-A.log": run / "pytest-A.log", "receipt.json": receipt_path,
         "normal_archive_refusal.stderr.log": E / "archive-remaining243.stderr.log",
         "workflow_RESULT.json": E / "RESULT.json", "interruption_RESULT.json": E / "interruption-v1/RESULT.json",
         "interruption_INTENT.json": E / "interruption-v1/INTENT.json"}
for name in ("START.json", "BEFORE.json", "AFTER.json", "OUTER_RESULT.json", "OUTER.stdout.log", "OUTER.stderr.log", "PROCESS.json"):
    items["ROOT_" + name] = N / name
artifacts = {}
for name, path in items.items():
    raw = io(path).read_bytes()
    target = io(A / name)
    assert not target.exists()
    target.write_bytes(raw)
    assert target.read_bytes() == raw
    artifacts[name] = {"bytes": len(raw), "sha256": sha(raw)}
evidence = {"source_head": receipt["before"]["head"], "source_tree": receipt["before"]["tree"], "label": LABEL,
            "classification": "INTERRUPTED_UNQUALIFIED_INCOMPLETE243", "host_exit": 3, "container_attach_exit": 137,
            "identity": receipt["identity"], "source_all2513_before_after_exact": True,
            "observed_live_F_markers": 4, "complete_pytest_outcomes": "UNAVAILABLE_NO_SESSION_REPORT",
            "strict_summary": "ABSENT", "normal_archive_exit": 1, "ROOT_ACTUAL_RESULT_created": False,
            "interruption_sha256": sha(interruption_raw), "exact_container_and_original_label_absent": True,
            "artifacts": artifacts, "formal54": "NOT_LAUNCHED"}
(E / "INTERRUPTED_EVIDENCE.json").write_bytes((json.dumps(evidence, indent=2) + "\n").encode("utf-8"))
pre = json.loads((E / "PREFLIGHT.json").read_bytes())
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP remaining243 TERMINAL INTERRUPTED/UNQUALIFIED/INCOMPLETE, "
    "NOTcomplete243RED orGREEN. Exactfrozen H6022/Tb2098/count2513 original845 actualhostexit3 INFRA/no innerresult/containerattachexit137, "
    "sourceRAW+metadata beforeafter exact/canonicalreceipt PROVEN_CLEAN_AND_UNCHANGED. Four liveFmarkers/59% progress and120s stack observed, "
    "not complete failedIDs/passcounts. Originalnormalarchiveexit1 FileNotFound summary.json absent honestly preserved; NO strictsummary or "
    "ROOT_ACTUAL_RESULT invented. Evidence root-remaining243-v1/INTERRUPTED_EVIDENCE.json SHA" + sha((E / "INTERRUPTED_EVIDENCE.json").read_bytes())
    + "; verbatim raw/receipt/beforeafter/archive-refusal in interrupted-artifacts-v1, receipt" + sha(receipt_raw) + ". "
    "Root expressly released bounded originalcleanup: SAME unmodified pinnedlinux_gate5b8d _kill against verified exactfullID7833ea38fa12953416dedbf82375e1cbadcd19a7451b1190b3cccbf7e657fa5c "
    "after fresh full logs/label/slot0/running/source proof; cleanup3854b835 confirms exactID+originalDIAGlabel ABSENT/--rm, originalhost845 left todrain. "
    "No Windows-wrapper kill, source mutation, budget change, router or production action; original21600deadline/broker21630 unchanged. "
    "Read-only SafeBox diagnosis493833ca proves conditionalfixturefinally gather(native) before rig.close can block read_input thread on earlyexit, "
    "matching live1014/631 stack; actual hidden originalexception still UNKNOWN. FourFprovisionalCoremapping not authoritative terminalcauses. "
    "Formal54 NOTLAUNCHED/conditionalGREEN nevermet. Root releases NEXT original845 diagnostic Core4functions6cases on SAMEunchanged6022/PG2bda "
    "to retrieve tracebacks: no_effective_human_activation1,changed_actual_owner3,genuine_current_receipt_held_by_old_timer1,unpublished_hold_reconnects1. "
    "AST literalvalidate first, oldhealthy6 neverselected; newmeasurement cannot cure interrupted243. Source33 allHOLD untilRoot source1lease, "
    "SafeBoxfixturecleanup owner read-only until currentcleanrecord. Existing5+repaired1 passes/oldHEALTHY6RED/sourceC07fd4+71fa+9ef remain scoped. "
    "Preparedformaladapter3838 staysunexecuted, V1preparationinverse refusal preserved/correctedV2 ASTonly, no gatewaiver. Same delegated "
    "p6_gate_orchestrator WGit/HF lease returns Root after verified docs push; laterCore4 canrun isolatedfrozenbaseline. Source33/MFe43/CD702 "
    "unchanged. NEXT Core4boundedmeasurement +Root-owned fixturecleanup, then affected/unrun source qualification; no automaticformal/native. "
    "Native/default/cohort/portal/VERSION/release/finaltrain/verifiedmerge/deploy/full6 OPEN, DraftPR193DRAFT/noautoMerge; "
    "sync/status99892LOCK_HELD/cachemirrorUNCONFIRMED/no break."
)
event = {"expected_head": "d1c43e406c2911ef50dd99977bb6e6488b58754a", "evidence_leaf": "remaining243-interrupted-commit-v1",
         "stage_files": [], "source_pins": pre["source33_pins"], "now": now,
         "summary_prefix": "- حُجز تشغيل٢٤٣ حالة جديدة متبقية",
         "summary": "- أُوقف فحص٢٤٣ حالة عبر مسار التنظيف الأصلي بعد توثيق تعطل تجهيز اختبار وأربع علامات إخفاق. حُفظ السجل والإيصال وثبات المصدر؛ الفحص غير مكتمل ولا توجد نتيجة إجمالية. التالي استخراج أخطاءCore المحددة وإصلاح التجهيز عند صاحبه؛ النطاق الكامل والقبول النهائي للمرحلة٦ باقيان.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / p6_gate_orchestrator WGit/HF +Core/SBox owners / win-naji; codex/p6-current-status-startup | INTERRUPTED/UNQUALIFIED/INCOMPLETE243 exact6022/Tb2098/2513; host3INFRA/attach137/identityCLEAN+RAWmetadataheld; fourFpartial notcompletecounts. OriginalsummaryABSENT/archive1refusal preserved/NO fakeROOTresult. Rootreleased samepinned5b8d cleanup3854/exactID+labelabsent/no wrapperkill/21600unchanged. EvidenceINTERRUPTED_EVIDENCE+rawreceipt archive; conditionalfixturedeadlock493833/hiddenexceptionUNKNOWN. Formal54NOTLAUNCHED. NEXT Rootreleased samefrozen Core4fn6case diagnostic ASTvalidated/no old6, sourceHOLD untilownerfixturelease; newmeasurementdoesnotcure243. Source33/MFe43/reviewsheld, native/default/portal/VERSION/release/finaltrain/merge/deploy/full6OPEN, Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge; sync99892LOCK_HELD. |",
         "commit_message": "docs: preserve interrupted startup controls and original cleanup evidence",
         "scope": "DOCS_ONLY_INTERRUPTED_UNQUALIFIED_INCOMPLETE243_NO_FORMAL_OR_PHASE_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_remaining243_interrupted_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"event": str(path), "event_sha256": sha(path.read_bytes()),
                  "interrupted_evidence_sha256": sha((E / "INTERRUPTED_EVIDENCE.json").read_bytes()), "receipt_sha256": sha(receipt_raw)}))

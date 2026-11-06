import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/p6-full-closure"
peer = CACHE / "p5-native-order-machine-20261106"
fixture = peer / "peer-helper-static-v2/test_gate_face_send_window.py"
assert hashlib.sha256(fixture.read_bytes()).hexdigest() == "839c59ca28603068b64f8f92a052fe6aebf2b688074a50e14e12236dbd939885"
report = {
    "status": "OPEN_SOURCE_REVIEW_NOT_NATIVE_APPROVAL",
    "reviewer": "Root01a187fc / win-naji",
    "source_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
    "reviewed": "The fixed UID1010 child literal and parent lifetime/cleanup were read. The child clears groups and capabilities, sets NNP, authenticates real peer credentials and exchanges public DATA only. It is not the real SafeBox Guard or Core1001 authority.",
    "findings": [
        {"id": "PEER-CLEAN-01", "status": "OPEN", "detail": "Directory creation and chown precede the owned outer cleanup. A setup failure can strand the new fixed prefix."},
        {"id": "PEER-CLEAN-02", "status": "OPEN", "detail": "Child termination sits outside compose_records exit. A failure after frame capture can leave the peer waiting for release while runtime exit awaits its worker, preventing outer cleanup. Reap the owned peer and join the worker inside the borrower lifetime first."},
        {"id": "PEER-CLEAN-03", "status": "OPEN", "detail": "Independent retirements must all be attempted after pipe/kill/wait failure. ProcessLookup races still require reaping; uncertainty cannot become cleanup success."},
        {"id": "PEER-CLEAN-04", "status": "OPEN", "detail": "Capture the real socket inode at ready before client use. UID/type alone cannot authorize unlink after a foreign replacement."},
        {"id": "PEER-CELL-05", "status": "OPEN", "detail": "The unknown control must stage the held sign cell, refuse another valid PRIMARY without a second handoff/TX2, and preserve reachable same-claim recovery."},
    ],
    "next": "Author already has these findings. Review the frozen corrected peer in the same batch before any closed Root driver or native run. No native run of this old source is approved.",
}
(peer / "ROOT_PEER_SOURCE_REVIEW_OPEN.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
review = {
    "owner": "Root01a187fc / UID nonauthor reviewer / win-naji",
    "source": "5e3d4b3c5ad08095afaaaa9e2bae90a28aac713f",
    "status": "INDEPENDENT_INTEGRATED_SOURCE_REVIEW_CLAIMED_BEFORE_DISPATCH",
    "scope": ["scripts/container_checks.py", "tests/unit/deploy/test_container_checks.py"],
    "baseline": "86942b6a438f59957621b4fbab28b88ec83d1c5f",
    "evidence": "V2_SOURCE_CHECKPOINT.json and V2_SOURCE_COMMIT.json",
    "review": "Review all current Finding31 changes as one batch, including actual Git/source capture, B10 producer/context binding, all seven COPY artifacts, fixed native census and versioned receipts. Old unrelated evidence is reusable; no tests/edits or GitHub posts.",
    "priority": "E2 final V2 review remains higher priority when that author freezes it. This is disjoint waiting-time review.",
}
(CACHE / "image-input-identity-20261106/ROOT_INTEGRATED_REVIEW_CLAIM.json").write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
goal = (
    "WIP source 5e3d4b3c5 on codex/p6-image-input-identity. "
    "Current runs require V2 and compare the captured Git source with the actual B10 context byte for byte. "
    "All twenty router COPY targets and aliases plus seven SafeBox artifacts join the native census. "
    "Legacy V1 reports remain readable. Both owned files pass Ruff, format and strict mypy. "
    "All old named test nodes remain exact. New/affected tests and actual retained ARM-wheel context verification are next; no new IMAGE run has executed. "
    "UID owns one nonauthor integrated review while E2 V2 is being prepared. "
    "PR135 later adds a twenty-first router input and requires its own dependency qualification. "
    "Review, native ARM IMAGE, current gates, merge and deployment remain open. "
    "Evidence: .cache/p6-full-closure/image-input-identity-20261106/V2_SOURCE_CHECKPOINT.json."
)
coord = (
    "Claude owns DB_WRITE_FAILED diagnosis and repair under the user's 117100d68/e96f14630 decisions; Root is not running another diagnosis. "
    "His full train-3 R4 gate and whole-process timing diagnostic were still running in his latest three assistant messages. "
    "PR133 H5 currently has 407 rows: RUN220, IN_SUITE78, UNKNOWN108 and EQUIVALENT1. "
    "M5-34 is UNKNOWN and the new E12 fault has its own NEW-E12-CF-01 row. The post-run change affects metadata only. "
    "Its receipt records ARM752 passes and removal, but exact source/ZIP qualification remains limited: the summary says head unknown and the run retains no manifest/ZIP. "
    "Do not replay the campaign or upgrade that receipt. Root's bounded verification is H5_CURRENT_COORDINATION_UID.json under .cache/hardening/h5/root-independent-12b3d1caf-20261106. "
    "Root's disjoint work is PR134 order persistence, PR135 import review, official installed-role ARM control and Finding31 image identity. "
    "The old peer source 839c59ca has open cleanup/liveness findings; its author is correcting them before any native Root run. "
    "Full Phases5/6 remain open. No product deployment, RouterOS command or laptop power action occurred. "
    "Manual sync completed without conflicts on an older main checkpoint; it refused 18444 deletions and skipped filtered state. Do not claim all newer cache/memory is mirrored."
)
queue = (
    "Current order: finish PR134's held-sign-cell repair and its single integrated review; finish PR135's independent import review and meaningful checks; "
    "complete the official installed-role ARM control source/review; finish Finding31 and qualify PR135's context input. "
    "Then complete the actual Root initialization, pins/genesis/state_id/slot and normal-start wiring. "
    "Claude owns the whole-gate database failure and H5/train-3 work. "
    "Reuse valid evidence and retain all RED/unknown results. A draft PR is not merge-ready. "
    "Current architecture checks, authoritative gates/mutations, integrated reviews, verified merges, release/deployment and final phase acceptance are still required."
)
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
result = helper["update"](
    ROOT, head, "docs: reconcile current owners and readable source review checkpoints",
    [
        ("- **P6 full image input identity CURRENT", "- **P6 full image input identity CURRENT (Root01a187fc / win-naji; Finding31):** " + goal),
        ("| P6 full image input identity |", "| P6 full image input identity | Root01a187fc / UID integrated reviewer / win-naji | WIP 5e3d4b3c5. Static checks pass. First new/affected tests and actual context verification are next. Independent review is claimed; ARM IMAGE, gates and deployment are open. See current Now. |"),
        ("- **ROOT to Claude85437152 coordination CURRENT", "- **ROOT to Claude85437152 coordination CURRENT (Root01a187fc / win-naji):** " + coord),
        ("- **ROOT priority merge queue CURRENT", "- **ROOT priority merge queue CURRENT (Root01a187fc / win-naji):** " + queue),
    ],
    "- ROOT كلاودي ماسك سبب فشل الفحص الكامل، وفحص H5 سجل ٧٥٢ نجاحًا وبقي توثيق نسخة مصدره. عند كوديكس إصلاح حفظ الأوامر ومراجعة الاستيراد وتجهيز فحص الخزنة على الراوتر والتحقق من صورة النشر. ٥ و٦ ما زالتا مفتوحتين، ولا نشر للمنتج.",
    cleanup_root_summaries=True,
)
(CACHE / "image-input-identity-20261106/MAIN_REVIEW_CLAIM_RECORD.json").write_text(json.dumps({"main": result}, indent=2) + "\n", encoding="utf-8")

from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106"
T = ROOT / ".claude/worktrees/p5-native-order-machine"
peer = T / "tests/unit/adapters/test_gate_face_send_window.py"
assert hashlib.sha256(peer.read_bytes()).hexdigest() == "579fb38f09533db17274f8f9ae87e6c7610a0407daf7daf75f05103014ff6bf2"
report = {
    "status": "CLOSED_BOUNDED_PEER_SOURCE_ZERO_BLOCKING_FINDINGS_NATIVE_UNRUN",
    "reviewer": "Root01a187fc / win-naji", "source": "20fae264acf74ff00e8753855fb254310f04258f",
    "whole_peer_sha256": hashlib.sha256(peer.read_bytes()).hexdigest(),
    "previous_OPEN": "ROOT_PEER_SOURCE_REVIEW_OPEN.json retained unchanged",
    "dispositions": {
        "PEER-CLEAN-01": "Setup now sits inside the outer owned cleanup. Identity is captured immediately after mkdir and before chown; unknown creation identity fails closed.",
        "PEER-CLEAN-02": "Owned child kill/wait and writing-task completion are attempted inside compose_records before runtime/Store exits; the prior dependency cycle is removed.",
        "PEER-CLEAN-03": "All independent kill/wait/task/stdin/stdout/stderr retirements are attempted and aggregated. Uncertainty never becomes cleanup success.",
        "PEER-CLEAN-04": "Actual socket inode captured at ready before client use. Cleanup checks exact captured directory/socket identities, native UID/type/nlink/mode; foreign replacement is not deleted.",
        "PEER-CELL-05": "Unknown case stages A's held sign cell, proves clean rollback and distinct B refusal with no TX2/handoff, keeps same A reconciliation reachable, then lets B claim only after durable A audit. Original horizon remains exact.",
    },
    "native_purpose": "Fixed five public-DATA cases only. Real Root0 parent and UID1010 child with positivePID/SO_PEERCRED, empty groups, caps0, NNP. Actual native Writer/Risk/SignedClient/dispatch/readback on public fixtures. No generic Root pytest/command/path/FD API is approved.",
    "not_proven": "Core1001 identity, actual SafeBox Guard/signing permission, production Clock epoch/factory, ARM/IMAGE, full gate or phase acceptance remain false/unmeasured.",
    "next": "Prepare and independently review a closed pinned x86 driver after current-main input qualification. No native run approved by source review alone.",
}
(Q / "source-ready-v2/ROOT_PEER_SOURCE_REVIEW.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
claim = {
    "owner": "Root01a187fc / UID read-only readiness audit / win-naji",
    "task": "User-requested scope-complete PR list and dependency order for Claude's integration trains",
    "status": "CLAIMED_BEFORE_DISPATCH_NO_MERGE_ACK_YET",
    "rules": "Claude owns integration trains and actual merges after DB_WRITE_FAILED repair. Root retains active source fixes. Read actual current GH heads/bodies, HANDOFF and existing source/review/native evidence. Separate scope-complete from unfinished and from unresolved whole-gate failures. Do not rerun checks, edit source, push branches, merge, or infer readiness from an empty CI list. Root alone adopts per-PR exact-head ACKs after audit. Never modify Bybit B2/B3 files now owned by Claude.",
}
(Q / "ROOT_CLAUDE_TRAIN_RELEASE_AUDIT_CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
e2 = (
    "Author froze and stopped PR134 at20fae264a. One integrated production-source review (e5ccc84b) and Root's peer-purpose/cleanup source review are closed with no blocking findings. "
    "The held-sign-cell defect is source-remedied, not yet native-tested. Known clean busy refusals retain reachable same-order recovery without poisoning the native owner. "
    "All old test modules and assertions remain; V1 bounded passes are preserved, not transferred to V2. "
    "Next: current-main input qualification and first changed/affected V2 controls; the fixed five-case Root peer additionally needs a reviewed closed driver. "
    "The peer uses real Root0/UID1010 with public DATA, not actual Guard/Core1001/factory authority. "
    "No new native V2 run or whole gate occurred. Current source, native evidence, factory wiring, train acceptance and full Phase5 remain separate. "
    "Root owns active-source continuation; Claude owns integration trains/whole-gate batching after the database repair, with a later explicit per-PR head ACK. "
    "Evidence: .cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/."
)
queue = (
    "User's newer 5f4fbc4ed/7e713941e instructions govern. Claude owns integration trains and verified merges of scope-complete Codex PRs after the DB_WRITE_FAILED repair, with Root's per-PR exact-head ACK; he never pushes to Codex branches. "
    "Root continues E17/SI9/order-machine/P6 source work and gives him the scope-complete list plus dependency order. "
    "UID now audits actual PR heads, scope/review/native evidence and unresolved failures under ROOT_CLAUDE_TRAIN_RELEASE_AUDIT_CLAIM.json; no merge ACK has been inferred from that audit claim. "
    "Do not repeat whole gates whose only failure is the known database class. "
    "Claude also owns B2 then B3 on claude/p5-bybit-b2; Root does not edit recon_reads.py, user_stream.py or key_reads.py. MV23 stays with Root. "
    "Current active PR134/135/136 and installed-role ARM work remain unfinished for whole acceptance. "
    "Reuse source reviews and focused passes, preserve all RED/unknown results, and require exact-source train gates, verified merges, release/deployment and final phase acceptance."
)
main = helper["update"](
    ROOT, head, "docs: close bounded E2 source reviews and claim train readiness audit",
    [
        ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc / E11 author stopped / UID reviewer / win-naji; PR134 DRAFT):** " + e2),
        ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc / E11 author stopped / UID reviewer / win-naji; PR134 DRAFT | V2 source20fae264a frozen. Integrated source and privileged peer reviews closed. First V2 native controls, current inputs, factory and full acceptance pending; no train/merge ACK yet. |"),
        ("- **ROOT priority merge queue CURRENT", "- **ROOT priority merge queue CURRENT (Root01a187fc / source releases; Claude85437152 / trains):** " + queue),
    ],
    "- ROOT مراجعة إصلاح حفظ الأوامر أُغلقت على مستوى الكود؛ الاختبارات الفعلية للنسخة الجديدة هي التالية. كلاودي سيتولى دفعات الدمج بعد إصلاح فشل قاعدة البيانات، وكوديكس يجهز له قائمة ما اكتمل وباقي الاعتماديات. الخامسة والسادسة ما زالتا مفتوحتين.",
    cleanup_root_summaries=True,
)
(Q / "source-ready-v2/ROOT_REVIEW_RECORD.json").write_text(json.dumps({"main": main,
    "peer_review_sha256": hashlib.sha256((Q / "source-ready-v2/ROOT_PEER_SOURCE_REVIEW.json").read_bytes()).hexdigest()}, indent=2) + "\n", encoding="utf-8")

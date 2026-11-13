"""Record the bounded independent source disposition; no runtime execution."""
from pathlib import Path
import hashlib
import json

base = Path("//?/C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1")
review = base / "independent-final-r1"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
observed_path = review / "INDEPENDENT_OBSERVATIONS.json"
observed = json.loads(observed_path.read_text(encoding="utf-8"))
freeze = json.loads((base / "SOURCE_FREEZE.json").read_text(encoding="utf-8"))
for row in freeze["files"]:
    assert sha(base / row["delivery_relative"]) == row["sha256"]
    assert sha(review / row["candidate"]) == row["sha256"]
mypy10 = json.loads((base / "MYPY10_RESULT.json").read_text(encoding="utf-8"))
assert mypy10["exit"] == 0 and mypy10["identity_qualified"]
assert sha(base / "candidate_primary_test_mypyfix.py") == "c94eb89b078a239b8aec23fe441df7edcdabbff93eedb344e46bcb6056f332c5"
typing_proof = base / "TYPING_DELTA_PROOF.json"
assert sha(typing_proof) == "bc2a6b76b0ff84b2f106490ae8d323b4832f4f1d7658038ede384d3be16042ba"
report = {
    "status": "OPEN1_CONCRETE_SESSION_SUPPLIER_CUSTODY_RUNTIME_UNRUN",
    "reviewer": "/root/recovery_source independent from actual Clock4 and controls authors",
    "input_observations": {"path": str(observed_path), "sha256": sha(observed_path)},
    "frozen4_before_after_exact": observed["source_before_and_after"],
    "freeze_sha256": observed["freeze_sha256"],
    "patch_sha256": observed["patch_sha256"],
    "reused_proofs": observed["reused"],
    "closed": observed["closed_source_observations"],
    "findings": [
        {
            "id": "CLK-IR01-FINAL-SESSION", "status": "OPEN", "severity": "SOURCE_CUSTODY_BEFORE_NEW_PUBLICATION_AUTHORITY",
            "contract": "Actual configured supplier construction and callback provenance must be original before new publication trust, with consumed lifetime checked across actual await. First-seen nominal result alone is DATA, not original construction custody.",
            "source_trace": observed["session_leaf_under_author_disposition"],
            "concrete_donor": "Change same actual paper_clock._SessionLoan.__init__.__code__ while preserving original class/function/global aliases. Retained _open_session instantiates it before any candidate session snapshot. Donor constructor can retain genuine bundle and substitute its _original with a sender that returns valid HTTP time DATA; later first-seen send snapshot does not authenticate that earlier constructor.",
            "consequence": "NEW actual controller publication registry can accept a timestamp produced through a donated session construction leaf. Existing source loan lifetime is required but no exact constructor fence was identified in actual current Source.",
            "after_await": "candidate read_time session_snapshot is required before send1009, omitted after await1014/1024. No grant may survive a failed consumed-session provenance check.",
            "closed_refinement": "_BASE_OPEN_SESSION is already original _BinanceClockService._open_session in inspected roles. No new finding for base callback and no arbitrary third-party graph expansion.",
            "author_disposition": "Author confirmed no existing exact session constructor fence identified; narrow child remedy being prepared. Reviewer did not edit or run product.",
            "required_review_delta": "Only defining original session-construction fence and postawait/session-error/retained-cleanup causal controls. Preserve Source DI, old original errors/physical cleanup and all existing math/horizons; Root owns exact error representation. No new registration/nominal allowlist/frame authority.",
            "runtime": "SOURCE_TRACE_ONLY; no probe or donor executed by reviewer"
        }
    ],
    "typing_delta": {
        "status": "BOUNDED_SOURCE_REVIEW_CLOSED_RUNTIME_UNRUN", "old_test": "74430cb52f23f50c6799e71780ea499cdfd68ff41b9eabd80b1ad4b79d9dade0", "new_test": "c94eb89b078a239b8aec23fe441df7edcdabbff93eedb344e46bcb6056f332c5",
        "proof_sha256": sha(typing_proof), "patch_sha256": sha(base / "TYPING_CONTROL_DELTA.patch"),
        "disposition": "Actual defining clock_source/domain module lookup replaces nonexported aliases; actual provider path plus same-owner assert, exact tuple narrowing and local foreign Any. No payload or existing assertion weakened; exact old744 module AST restored by inverse per preserved proof.",
        "Mypy9": "Original exact4 RED17 test typing, identity-qualified, preserved", "Mypy10": "Separate typed test+unchanged product3 PASS4 identity-qualified", "Mypy10_receipt_sha256": sha(base / "MYPY10_RESULT.json"), "STATIC24_sha256": sha(base / "STATIC24.json")
    },
    "runtime": "UNRUN; no test/product imports/native/SSH/Docker/Git/role operations; only stdlib AST/compile and evidence reads/writes",
    "acceptance": "Not ready for physical integration/whole-phase acceptance until concrete session source finding repaired/qualified; actual controlled runtime/gates remain Root-owned. No E2 expansion authorized by this review.",
    "next": "Root/author resolve only frozen session finding plus final typed control pin; reviewer reuses completed full batch and reviews that bounded delta, not another broad graph pass."
}
path = review / "INDEPENDENT_FINAL_REVIEW.json"
path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"review": str(path), "sha256": sha(path), "status": report["status"], "typing_delta": report["typing_delta"]["status"]}))

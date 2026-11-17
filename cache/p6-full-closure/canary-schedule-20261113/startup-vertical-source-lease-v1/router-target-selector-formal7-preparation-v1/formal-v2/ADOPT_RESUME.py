from pathlib import Path
import hashlib
import json

P = Path(__file__).parent
D = P / "source-cut-v1"
proposal = P / "delegated-inputs-resume-v1/amendment-v2/PROPOSED_DELEGATED_INPUTS.py"
new = proposal.read_bytes()
assert hashlib.sha256(new).hexdigest() == "5347bd1b854a9a53531984b6f14e5bf2ee0fc134667ae48d36d37bf112b6f3ff"
review = P / "delegated-inputs-resume-v1/root-independent-review-v1/RESULT.json"
assert hashlib.sha256(review.read_bytes()).hexdigest() == "921eef7f1d03e1765ff902badd6d9e4e11681b8285c303078ff8f9c851f9d95a"
lease = P / "STATIC_INPUT_LEASE.json"
assert hashlib.sha256(lease.read_bytes()).hexdigest() == "726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5"
old = (P / "DELEGATED_INPUTS.py").read_bytes()
assert hashlib.sha256(old).hexdigest() == "db9c85b3ef8fb0729a5ba19119afabe0e89552caec200a12709b3eb7cae766f6"
(P / "delegated-inputs-resume-v1/DELEGATED_INPUTS.db9.before.py").write_bytes(old)
(P / "DELEGATED_INPUTS.py").write_bytes(new)
R = Path("C:/Users/NSDAA/CRYPTO")
work = R / ".claude/worktrees/p6-target206-default-ba89f2ecc"
contract = {
    "schema": "DELEGATED_INPUTS_RESUME_V1", "status": "REVIEWED_IMMUTABLE_INPUT_REUSE",
    "source_head": "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3",
    "source_tree": "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823", "source_count": 2487,
    "prior_helper_sha256": "db9c85b3ef8fb0729a5ba19119afabe0e89552caec200a12709b3eb7cae766f6",
    "journal_sha256": "5ed155fd89c0c23bbb037d9fc2808bfd9fe9fa7333b9fb9f0bda85adb415a149",
    "journal_frames": 4075, "static_packages": 61, "executed_bytecode": 1160, "outside_bytecode": 2852,
    "rsrc_and_venv_nonbytecode_unchanged_since_prior_capture": True,
    "no_intervening_package_install_or_record_mutation": True,
    "actual_mypy_argv": [str(R / ".venv/Scripts/python.exe"), "-m", "mypy", "--strict",
                         "scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate.py", "tests/unit/scaffold/test_linux_gate_router.py"],
    "actual_mypy_cwd": str(work), "scripts_not_on_python_import_path": True,
    "lease_evidence_sha256": hashlib.sha256(lease.read_bytes()).hexdigest(),
    "helper_sha256": hashlib.sha256(new).hexdigest(),
    "independent_source_review_sha256": hashlib.sha256(review.read_bytes()).hexdigest(),
}
path = D / "RESUME_CONTRACT.json"
assert not path.exists()
path.write_bytes((json.dumps(contract, indent=2) + "\n").encode("utf-8"))
print(hashlib.sha256(path.read_bytes()).hexdigest())

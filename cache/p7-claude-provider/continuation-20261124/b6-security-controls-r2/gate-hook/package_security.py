"""Package only this owned CACHE delta; apply proof stays retained, never deleted."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
NAMES = ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_brain_composed.py")


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def oid(value: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(value)).encode() + b"\0" + value, usedforsecurity=False).hexdigest()


patch = bytearray()
files = []
for name in NAMES:
    old, new = ((ROOT / folder / name).read_bytes() for folder in ("before", "source"))
    result = subprocess.run(["git", "diff", "--no-index", "--full-index", "--", "before/" + name, "source/" + name],
                            cwd=ROOT, capture_output=True)
    assert result.returncode == 1
    patch.extend(result.stdout.replace(b"a/before/", b"a/").replace(b"b/source/", b"b/"))
    files.append({"path": name, "before_sha256": sha(old), "after_sha256": sha(new),
                  "before_blob": oid(old), "after_blob": oid(new), "bytes": len(new)})
target = ROOT / "B6_SECURITY_GATE_R2.full-index.patch"
target.write_bytes(patch)
apply = ROOT / "apply-proof-v2"
for name in NAMES:
    destination = apply / name
    assert not destination.exists(), "owned apply proof already used; preserve it"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes((ROOT / "before" / name).read_bytes())
directory = apply.relative_to(REPO).as_posix()
outcomes = []
for check in (True, False):
    command = ["git", "apply", *(('--check',) if check else ()), "--directory=" + directory, str(target)]
    result = subprocess.run(command, cwd=REPO, capture_output=True)
    assert result.returncode == 0, result.stderr.decode()
    outcomes.append({"check_only": check, "exit": result.returncode, "stderr": result.stderr.decode()})
assert all((apply / name).read_bytes() == (ROOT / "source" / name).read_bytes() for name in NAMES)
static = (ROOT / "STATIC_PROOF.json").read_bytes()
manifest = {
    "format": "p7.b6.security-r2.gate-cache-manifest.v1",
    "status": "CACHE_ONLY_DEVELOPMENT_STATIC_GREEN",
    "delta_base": {
        "packet": "b6-composed-acceptance",
        "manifest_sha256": "d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6",
        "git_base": "4c2399027f0b965601146b8a547e6bbeddbb40fd",
    },
    "source": files,
    "patch": {"file": target.name, "sha256": sha(patch), "bytes": len(patch)},
    "static": {"file": "STATIC_PROOF.json", "sha256": sha(static), "source_files": 2,
               "AST_Ruff_format_strictMypy": "GREEN", "frozen_AST_inverse": "ALL_HELD"},
    "cache_patch_proof": {"runs": outcomes, "after_bytes_match": True, "retained": True},
    "closed_case": "brain-b6-composed", "scenarios": ["S01", "S09"],
    "existing_entry_fence_scope_courier_deadline": "UNCHANGED_FROM_FROZEN_D833",
    "receipt_delta": {
        "per_case": "security={poisoned_parent,proc_probe}",
        "poison_names": {"count": 34, "file": "poison-names.json"},
        "surfaces": ["argv", "env", "stdin", "cwd", "logs", "results"],
        "surface_reads": "1..16 native reader/source PID+UID and real monotonic brackets, bytes>0, SHA256, hit count",
        "aggregate": "surface SHA256=canonical({reads:rows}) digest; bytes/hits sum; scan bracket=min(start)/max(end)",
        "stdin": "one actual raw read hash equals the original fake observation stdin_sha256",
        "proc_probe": "same UID1131/caps0 attacker, original alive runner PID/birth, guard<=actual two-open brackets",
        "target_checks": "two Root PID/UID/parent/birth/pidfd metadata reads bracket attacker opens after original guard",
        "accepted_denial": "both open() calls fail with errno.EACCES only; opened=False; bytes_read=0",
        "rejected_as_proof": ["EPERM", "ENOENT", "ESRCH", "EIO", "dead target", "wrong UID", "self-probe", "unreaped attacker"],
    },
    "prepared_tests": {"old_held": 18, "new": 66, "total": 84, "executed": False},
    "causal_controls": "Read-identity and actual-hit controls recompute unrelated aggregates so the selected clause must bite",
    "semantic_mutants_plan_unexecuted": [
        "Pass a declared public canary into actual provider stdin/env; real leak search must fail with consistent read metrics",
        "Omit original guard_process only in isolated fixture mutant; same-UID environ open must prevent T-S7 receipt",
        "Remove read UID/PID comparison; corresponding consistent-aggregate hostile receipt must bite",
        "Accept missing-process errno as denial; live-target/ENOENT/ESRCH negative controls must bite",
    ],
    "source_owner": "P6 actual Gate owner; parent owns Root/test fixture counterpart; contextual integrated review/gates pending",
    "new_source_closure_dependency": "tests/unit/deploy/brain_security_controls.py",
    "tracked_source_writes": False, "frozen_packet_modified": False,
    "product_imports_or_tests_executed": False, "native_or_ssh_executed": False,
    "provider_or_credentials_accessed": False,
    "qualification": None, "independent_source_review_granted": False, "phase_accepted": False,
    "pending": ["parent Root/driver producer union", "same integrated source/tool review",
                "official Linux causal controls and semantic mutants", "full selected B/required A",
                "qualified native on Phase7 test2 only", "remaining full B6/phase obligations"],
}
(ROOT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"patch_sha256": sha(patch), "manifest_sha256": sha((ROOT / 'MANIFEST.json').read_bytes()),
                  "source_files": len(files), "prepared_tests": 84, "runtime": "UNRUN"}))

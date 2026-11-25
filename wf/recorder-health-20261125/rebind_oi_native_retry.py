"""Bind the one identical successful native retry; preserve the original RED."""
import hashlib
import json
import os
from pathlib import Path
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
HEAD = "e379c2d07905d1d5e20f5fb135d6d48e434e78cc"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish(path, value):
    temporary = path.with_name(path.name + ".retry-rebind-owned-tmp")
    with temporary.open("xb") as stream:
        stream.write((json.dumps(value, indent=2) + "\n").encode())
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


pending_path = AREA / "qualified-release.pending.json"
proof_path = AREA / "metadata-candidate-proof.json"
pending_body, proof_body = pending_path.read_bytes(), proof_path.read_bytes()
assert hashlib.sha256(pending_body).hexdigest() == "084aa412dcd5b7979bd490c87d2af0bf96c402b3bd4bf0a610089bd7b7c22b3d"
pending, proof = json.loads(pending_body), json.loads(proof_body)
assert pending["qualified_head"] == proof["head"] == HEAD
old_relative = ".cache/integration/qualifications/QUAL-OI-E379C2-NATIVE-B/result.json"
new_relative = ".cache/integration/qualifications/QUAL-OI-E379C2-NATIVE-B-R2/result.json"
old, new = json.loads((CANON / old_relative).read_bytes()), json.loads((CANON / new_relative).read_bytes())
assert old["status"] == "RED" and new["status"] == "GREEN"
for result in (old, new):
    assert result["head"] == HEAD and result["target"] == "test3" and result["leg"] == "B"
    assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and result["worktree_removed"] is True
assert new["pregate_exit"] == new["gate_exit"] == new["exit"] == 0
assert new["required"] == old["required"] == ["tests/architecture", "tests/unit/deploy/test_tape_recorder_restart.py", "tests/unit/scaffold/test_tape_statistics_recovery.py"]
archive = Path(new["archive"])
assert archive.resolve().is_relative_to((CANON / ".cache/integration/run-logs").resolve())
assert sha(archive) == new["archive_sha256"] == "2182a38fa6f1f2c8114e9d0c4ff9b1ba558d009d26b3c9e5f3e695edd9db1ba0"
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    names = [name for name in saved.namelist() if name.endswith("/run-0001/summary.json")]
    assert len(names) == 1
    summary = json.loads(saved.read(names[0]))
assert summary["head"] == HEAD and summary["verdict"] == "GREEN"
step = summary["steps"]["pytest-B"]
assert step["exit"] == 0 and step["report"]["outcomes"]["passed"] == 1430
assert len(pending["qualifications"]) == 4 and pending["qualifications"].count(old_relative) == 1
backup = AREA / "prepared-e379c2-before-native-retry"
backup.mkdir()
for name in ("qualified-release.pending.json", "metadata-candidate-proof.json", "metadata-activation-review-e379c2.json"):
    body = (AREA / name).read_bytes()
    with (backup / name).open("xb") as stream:
        stream.write(body)
    assert (backup / name).read_bytes() == body
pending["qualifications"] = [new_relative if value == old_relative else value for value in pending["qualifications"]]
assert pending_path.read_bytes() == pending_body and proof_path.read_bytes() == proof_body
publish(pending_path, pending)
proof["pending_release_sha256"] = sha(pending_path)
publish(proof_path, proof)
record = {"head": HEAD, "only_release_delta": "one failed nativeB result path replaced by its identical-source/scope successful retry",
          "original_RED_preserved": old_relative, "retry_GREEN": new_relative,
          "retry_archive_sha256": new["archive_sha256"], "retry_seconds": step["seconds"],
          "retry_outcomes": step["report"]["outcomes"],
          "previous_pending_sha256": hashlib.sha256(pending_body).hexdigest(),
          "pending_sha256": sha(pending_path), "proof_sha256": sha(proof_path),
          "candidate_guard_sha256": proof["candidate_guard_sha256"],
          "candidate_manifest_sha256": proof["candidate_manifest_sha256"],
          "production_changed": False}
publish(AREA / "native-retry-metadata-rebind.json", record)
print(json.dumps(record))

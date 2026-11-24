"""Bind actual equal private-index trees and retained static debt to final archive."""

import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

OUT = Path(__file__).parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, check=True).stdout.decode().strip()
common_path = Path(common)
if not common_path.is_absolute():
    common_path = (ROOT / common_path).resolve()
def tree(index):
    env = dict(os.environ, GIT_INDEX_FILE=str(OUT / index), GIT_OBJECT_DIRECTORY=str(OUT / "private-objects"), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common_path / "objects"))
    return subprocess.run(["git", "write-tree"], cwd=ROOT, env=env, capture_output=True, check=True).stdout.decode().strip()
candidate, joined = tree("candidate.index"), tree("join-check.index")
assert candidate == joined
base = json.loads((OUT / "JOIN_BASE.json").read_bytes())
record = {"status": "PASS_STATIC_PRIVATE_INDEX_ONLY", "frozen_input_tree": base["private_tree_of_exact_frozen35_plus_exact_TLS4"], "candidate_tree": candidate, "joined_tree": joined, "exact_tree_equality": True, "join_patch_sha256": hashlib.sha256((OUT / "ACTIVATION_TLS_PIPELINE_JOIN.full-index.patch").read_bytes()).hexdigest(), "source_package_sha256": hashlib.sha256((OUT / "source-package.json").read_bytes()).hexdigest(), "runtime": "ALL_UNRUN", "normal_index_modified": False}
proof = OUT / "JOIN_APPLY_PROOF.json"
proof.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
debt_rows = []
for name in ("typing-projection", "mypy-cache", "private-objects"):
    folder = OUT / name
    assert folder.resolve().is_relative_to(OUT.resolve())
    files = [path for path in folder.rglob("*") if path.is_file()]
    debt_rows.append({"absolute_path": str(folder), "files": len(files), "bytes": sum(path.stat().st_size for path in files), "action": "RETAINED_NO_DELETE_ATTEMPT"})
debt = OUT / "cleanup-debt.json"
debt.write_text(json.dumps({"paths": debt_rows, "bytes": sum(row["bytes"] for row in debt_rows), "earlier_refusal_path": str(OUT.parent / "activation-producer-source/cleanup-refusal.json"), "earlier_refusal_sha256": "e7ec14b812f2c8efd137d2e842210b4744d065f6172782b6fb2402a9d1504dac", "no_retry_or_bypass": True}, indent=2) + "\n", encoding="utf-8")
archive = OUT / "ACTIVATION_PIPELINE_STATIC.zip"
with zipfile.ZipFile(archive) as opened:
    members = {name: opened.read(name) for name in opened.namelist()}
assert "JOIN_APPLY_PROOF.json" not in members
for path in (proof, debt):
    members[path.name] = path.read_bytes()
with zipfile.ZipFile(archive, "a", compression=zipfile.ZIP_DEFLATED) as opened:
    for path in (proof, debt):
        opened.writestr(path.name, path.read_bytes())
with zipfile.ZipFile(archive) as opened:
    assert opened.testzip() is None
    assert len(opened.namelist()) == len(members)
    for name, raw in members.items():
        assert opened.read(name) == raw
packet = OUT / "FINAL_PACKAGE.json"
value = json.loads(packet.read_bytes())
value.update({"join_patch_sha256": record["join_patch_sha256"], "join_apply_proof_sha256": hashlib.sha256(proof.read_bytes()).hexdigest(), "final_exact_tree": candidate, "cleanup_debt_sha256": hashlib.sha256(debt.read_bytes()).hexdigest(), "cleanup_debt_bytes": sum(row["bytes"] for row in debt_rows), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "archive_bytes": archive.stat().st_size, "archive_members": len(members)})
packet.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"FINAL_PACKAGE_sha256": hashlib.sha256(packet.read_bytes()).hexdigest(), "packet": value}, indent=2))

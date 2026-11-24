"""Record the corrected actual test-only successor and exact preserved production."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

O = Path(__file__).resolve().parent
R = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-service-observers-01a20b61")
B = "b32b1b1b0d0ae5f1913a39957b56b9dd80690d98"
P = "tests/unit/service/test_operating_reader.py"
D = O / "namespace-correction"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


head = git("rev-parse", "HEAD").decode().strip()
assert head == "d48a620244ff9755e6dbd91a0a8dac4fbc0df7b1"
assert git("status", "--porcelain=v1") == b""
assert git("rev-parse", "origin/codex/p6-service-observers-01a20b61").decode().strip() == head
assert set(git("diff", "--name-only", B, head).decode().splitlines()) == {P, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
assert git("diff", B, head, "--", "src") == b""
expected_held = {
    "src/trader/sys/service/selfcheck.py": "2e9a6874d66cb74ac46f587d12b3a7a2e8bb416ded5423468cdfa68e4ef29ee8",
    "tests/unit/service/test_admin_composition.py": "b909e2f2aadbbc3726a22118e0fb0a809bf7dcb346ad0e386c21efc874703607",
    "tests/unit/service/test_app.py": "803d781ba3c541b3fe9c638fa0c66582ff0bf72aa7015c19069d312abfc6c153",
    "tests/unit/service/test_production_execution_inputs.py": "bc2ed7b53d6701b96351f1dae0a3ab04c47c83afaa0cd89f85d3381f59ef3bc7",
}
for path, digest in expected_held.items():
    assert sha((R / path).read_bytes()) == digest
    assert git("show", B + ":" + path) == git("show", head + ":" + path)
proof = json.loads((D / "SOURCE-PROOF.json").read_bytes())
static = json.loads((D / "STATIC.json").read_bytes())
assert static["status"] == "GREEN"
assert sha((R / P).read_bytes()) == proof["after_sha256"]
previous = O / "final-source-delivery/SOURCE-DELIVERY.json"
row = {
    "status": "ACTUAL_CLEAN_PUSHED_REAL_NAMESPACE_SUCCESSOR_RUNTIME_UNRUN",
    "head": head, "base": B, "original_base": "4c2399027f0b965601146b8a547e6bbeddbb40fd",
    "branch": "codex/p6-service-observers-01a20b61", "path": P,
    "source_sha256": proof["after_sha256"],
    "supersedes_for_boundary_only": {"head": B, "delivery_sha256": sha(previous.read_bytes()), "status": "BOUNDARY_OPEN_WRONG_NAMES_PRESERVED"},
    "all_production_and_other_test_paths_byteheld_vs_b32": True,
    "explicit_held_sha256": expected_held,
    "source_inverse_AST_namespaces": proof, "actual_path_static3": static,
    "selfcheck_review": "SAME b32 production source bytes apply exactly; no new production source review for this test-only delta",
    "custody": "RETURN_TO_ROOT_ALL_FINITE_PATHS; no helper source writer remains",
    "runtime": "UNRUN; no helper Docker/DIAG/Linux module/full/native/SSH/product tests/imports",
    "phase_release_deploy": "OPEN_NOT_ACCEPTED",
}
(D / "SOURCE-DELIVERY.json").write_bytes((json.dumps(row, indent=2, sort_keys=True) + "\n").encode())
(D / "SOURCE.patch").write_bytes(git("diff", B, head, "--", P))
(D / "COMMITTED.patch").write_bytes(git("diff", B, head))
files = [D / name for name in ("SOURCE-DELIVERY.json", "SOURCE-PROOF.json", "STATIC.json", "SOURCE.patch", "COMMITTED.patch")]
archive = D / "ACTUAL_SOURCE.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
    for path in files:
        z.write(path, path.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist())) == len(files)
    for path in files:
        assert z.read(path.name) == path.read_bytes()
receipt = {"head": head, "delivery_sha256": sha((D / "SOURCE-DELIVERY.json").read_bytes()), "zip_sha256": sha(archive.read_bytes()), "members": len(files), "CRC_all_bytes_verified": True}
(D / "PACKAGE-PROOF.json").write_bytes((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
print(json.dumps(receipt))

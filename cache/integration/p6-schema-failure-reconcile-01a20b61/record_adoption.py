"""Record actual finite adoption and reuse byte-identical static evidence."""
from pathlib import Path
import hashlib
import json
import subprocess

O = Path(__file__).resolve().parent
R = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-service-observers-01a20b61")
B = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
P = "tests/unit/service/test_admin_composition.py"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


head = git("rev-parse", "HEAD").decode().strip()
assert head.startswith("07db7829f0")
assert git("status", "--porcelain=v1") == b""
candidate = (O / "v2/source" / P).read_bytes()
actual = (R / P).read_bytes()
assert git("show", head + ":" + P) == candidate == actual
changed = git("diff", "--name-only", B, head).decode().splitlines()
assert set(changed) == {P, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
assert git("diff", B, head, "--", "tests/unit/service/test_app.py") == b""
proof = json.loads((O / "v2/SOURCE-PROOF.json").read_bytes())
static = json.loads((O / "v2/STATIC.json").read_bytes())
assert static["status"] == "STATIC_GREEN" and static["candidate_sha256"] == sha(actual)
assert git("show", B + ":pyproject.toml") == git("show", head + ":pyproject.toml")
row = {
    "status": "ACTUAL_CLEAN_PUSHED_TEST_ONLY_DELIVERY_RUNTIME_UNRUN",
    "head": head, "base": B, "branch": "codex/p6-service-observers-01a20b61",
    "claim": "f8935b4e31c7f287ea80596f20fb4297e336de7c",
    "Root_grant": "b2dbbe69457d71820af63df3e6fe9075d4ec4f39",
    "claim_normal_sync": {"session": 8161, "exit": 1, "result": "LOCK_HELD", "preserved": True},
    "path": P, "source_sha256": sha(actual), "changed_paths": changed,
    "schema_raw_inverse_all10originalasserts_otherdefinitions": proof,
    "static_reuse": {"status": "GREEN_REUSED_EXACT_BYTES_CONFIG_AND_LOGICAL_PATH", "proof": static,
                     "pyproject_same": True, "all_other_source_test_paths_same": True,
                     "note": "The candidate was checked using the same logical actual test path, exact4c configuration and Mypy shadow-file. Byte-identical tracked adoption changes only docs besides this test, so no static replay."},
    "app_source": "UNCHANGED; two-wait proposal conditional on original full terminal trace",
    "production": "ALL_UNCHANGED; no Safety/financial/admin/schema/clock/deadline/source17 change",
    "runtime": "UNRUN; no helper product imports/tests, Docker, DIAG, native or SSH",
    "review": "test-only; no new independent source reviewer required",
    "frozen_current_Root_carrier": "UNTOUCHED",
}
out = O / "actual-adoption"
out.mkdir(exist_ok=False)
(out / "SOURCE-DELIVERY.json").write_bytes((json.dumps(row, indent=2, sort_keys=True) + "\n").encode())
(out / "COMMITTED.patch").write_bytes(git("diff", B, head))
(out / "SOURCE.patch").write_bytes(git("diff", B, head, "--", P))
print(json.dumps({"head": head, "source_sha256": sha(actual), "delivery_sha256": sha((out / "SOURCE-DELIVERY.json").read_bytes()), "source_patch_sha256": sha((out / "SOURCE.patch").read_bytes())}))

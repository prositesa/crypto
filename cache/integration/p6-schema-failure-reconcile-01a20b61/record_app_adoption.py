"""Record the actual pushed two-wait successor without running product code."""
import hashlib
import json
from pathlib import Path
import subprocess

O = Path(__file__).resolve().parent
R = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-service-observers-01a20b61")
B = "07db7829f042653370250f3600003390c6daaf1a"
P = "tests/unit/service/test_app.py"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


head = git("rev-parse", "HEAD").decode().strip()
assert head.startswith("4414f5bd95") and git("status", "--porcelain=v1") == b""
assert git("rev-parse", "origin/codex/p6-service-observers-01a20b61").decode().strip() == head
raw = (R / P).read_bytes()
assert raw == git("show", head + ":" + P) == (O / "app-public-observers-v1/source" / P).read_bytes()
changed = git("diff", "--name-only", B, head).decode().splitlines()
assert set(changed) == {P, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
static = json.loads((O / "actual-app-static/STATIC.json").read_bytes())
assert static["status"] == "GREEN" and static["candidate_sha256"] == sha(raw)
row = {"status": "ACTUAL_CLEAN_PUSHED_APP_TEST_ONLY_RUNTIME_UNRUN", "head": head, "base": B,
       "source_sha256": sha(raw), "path": P, "claim": "f8935b4e31c7f287ea80596f20fb4297e336de7c",
       "Root_grant": "b2dbbe69457d71820af63df3e6fe9075d4ec4f39",
       "pre_adoption_sync": {"session": 72972, "exit": 1, "result": "LOCK_HELD", "preserved": True},
       "terminal_confirmation_sha256": sha((O / "actual-adoption/APP-TERMINAL-TRACE-CONFIRMATION.json").read_bytes()),
       "old_72asserts_otherdefinitions_rawinverse": json.loads((O / "app-public-observers-v1/SOURCE-PROOF.json").read_bytes()),
       "actual_path_static": static,
       "changed_paths": changed, "schema_predecessor": "07db7829f042653370250f3600003390c6daaf1a",
       "new_residual_paths": "UNCHANGED until separate postclaim sync57206 terminal",
       "production": "ALL_BYTE_HELD", "runtime": "UNRUN; no Docker/native/DIAG/SSH/product import"}
destination = O / "actual-app-adoption"
destination.mkdir(exist_ok=False)
(destination / "SOURCE-DELIVERY.json").write_bytes((json.dumps(row, sort_keys=True, indent=2) + "\n").encode())
(destination / "SOURCE.patch").write_bytes(git("diff", B, head, "--", P))
print(json.dumps({"head": head, "source_sha256": sha(raw), "delivery_sha256": sha((destination / "SOURCE-DELIVERY.json").read_bytes())}))

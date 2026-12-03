"""Static-only receipt for the released keys19 tuple/map and unchanged direct test."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-exit-registration/CRYPTO")
CACHE = Path(__file__).resolve().parent
BASE = "35b63eaf3776d05e91eba8e8a0510e0758a555fc"
OFFER_HEAD = "ef2eab29673f618cc7579cc1c7ee21dca12d408b"
KEYS = "src/trader/config/keys.py"
TEST = "tests/unit/config/test_phase19_exit_registration.py"
RECEIPT = CACHE / "static.json"
OFFER = CACHE.parent / "exit-registration-offer" / "static.json"


def run(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, cwd=ROOT, capture_output=True, check=False)


def git(*args: str) -> bytes:
    result = run(["git", *args])
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return result.stdout


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    prior = json.loads(OFFER.read_text(encoding="utf-8"))
    pins: list[dict[str, str]] = []
    for path in (KEYS, TEST):
        data = (ROOT / path).read_bytes()
        tree = ast.parse(data, filename=path)
        compile(tree, path, "exec")
        pins.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(), "ast": "PASS", "compile": "PASS"})
    assert pins[0]["sha256"] == prior["keys_offer"]["candidate_sha256"]
    assert pins[1]["sha256"] == prior["test_sha256"]
    assert (ROOT / TEST).read_bytes() == git("show", f"{OFFER_HEAD}:{TEST}")
    if sys.argv[1:] == ["--finalize"]:
        record = json.loads(RECEIPT.read_text(encoding="utf-8"))
        assert record["pins"] == pins
        assert (ROOT / "docs/HANDOFF.md").read_bytes() == git("show", f"{BASE}:docs/HANDOFF.md")
        record["committed_head"] = git("rev-parse", "HEAD").decode().strip()
        record["net_paths_from_base"] = git("diff", "--name-only", BASE, "HEAD").decode().splitlines()
        assert record["net_paths_from_base"] == [KEYS, TEST]
        record["worktree_status"] = git("status", "--short").decode()
        assert not record["worktree_status"]
        patch = CACHE.parent.parent / "owner-offers" / "phase19-exit-registration-source-and-test.patch"
        patch.write_bytes(git("diff", "--binary", BASE, "HEAD", "--", KEYS, TEST))
        record["combined_patch"] = {"path": str(patch), "sha256": hashlib.sha256(patch.read_bytes()).hexdigest()}
        RECEIPT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(record["committed_head"])
        return

    ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
    mypy = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe"
    commands = [
        ("ruff", [ruff, "check", "--no-cache", KEYS, TEST]),
        ("ruff-format", [ruff, "format", "--check", "--no-cache", KEYS, TEST]),
        ("mypy", [mypy, "--strict", "--follow-imports=silent", "--no-incremental", "--cache-dir", str(CACHE / "mypy-cache"), KEYS, TEST]),
        ("diff-check", ["git", "diff", "--check"]),
    ]
    checks: list[dict[str, object]] = []
    for label, command in commands:
        result = run(command)
        checks.append({"label": label, "command": command, "exit_code": result.returncode, "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")})
    record = {
        "utc": datetime.now(UTC).isoformat(),
        "base": BASE,
        "test_offer_head": OFFER_HEAD,
        "released_claim_head": git("rev-parse", "HEAD").decode().strip(),
        "root": str(ROOT),
        "pins": pins,
        "exact_offered_patch": prior["keys_offer"]["sha256"],
        "scope": "exact PHASE_19_EXIT_NAMES tuple + map19; no other keys/default/algorithm/LIVE edit",
        "test_unchanged": True,
        "checks": checks,
        "qualification": "APPLIED isolated candidate source, ready for same integrated reviewer; no C0 or acceptance inferred from static checks",
        "runtime": "UNRUN: no pytest/import probe/product/Linux/SSH/target probe/sync",
    }
    RECEIPT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    for result in checks:
        print(result["label"], result["exit_code"], result["stdout"], result["stderr"])
    if any(result["exit_code"] for result in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

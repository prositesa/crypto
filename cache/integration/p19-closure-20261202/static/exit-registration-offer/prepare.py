"""Prepare the unapplied keys19 offer and static-only direct-test receipt."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-exit-registration/CRYPTO")
CACHE = Path(__file__).resolve().parent
OFFERS = CACHE.parent.parent / "owner-offers"
BASE = "35b63eaf3776d05e91eba8e8a0510e0758a555fc"
TEST = "tests/unit/config/test_phase19_exit_registration.py"
KEYS = "src/trader/config/keys.py"
RECEIPT = CACHE / "static.json"

INSERTION = '''# Approved Phase 19 closing scope; Boolean evidence results, never config defaults.
# drill_pass_fraction passes only after all retained drills satisfy the 1.0 target.
# A numeric measurement or registration alone never records acceptance.
PHASE_19_EXIT_NAMES: Final = (
    "data_volume_create_pass",
    "durability_failure_pass",
    "power_records_pass",
    "resume_protocol_pass",
    "supervisor_restart_pass",
    "snapshot_restore_pass",
    "guard_notice_pass",
    "kill_restart_coverage_pass",
    "portal_recovery_pass",
    "drill_pass_fraction",
    "selected_projects_reconciled",
    "final_train_integrated_acceptance_pass",
    "merge_release_sync_cleanup_pass",
)
'''


def command(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, cwd=ROOT, capture_output=True, check=False)


def git(*args: str) -> bytes:
    result = command(["git", *args])
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return result.stdout


def check(label: str, args: list[str]) -> dict[str, object]:
    result = command(args)
    return {
        "label": label,
        "command": args,
        "exit_code": result.returncode,
        "stdout": result.stdout.decode(errors="replace"),
        "stderr": result.stderr.decode(errors="replace"),
    }


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    OFFERS.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["--finalize"]:
        record = json.loads(RECEIPT.read_text(encoding="utf-8"))
        assert hashlib.sha256((ROOT / TEST).read_bytes()).hexdigest() == record["test_sha256"]
        assert (ROOT / KEYS).read_bytes() == git("show", f"{BASE}:{KEYS}")
        record["test_head"] = git("rev-parse", "HEAD").decode().strip()
        record["status"] = git("status", "--short").decode()
        record["changed_paths"] = git("diff", "--name-only", BASE, "HEAD").decode().splitlines()
        assert record["changed_paths"] == ["docs/HANDOFF.md", TEST]
        assert not record["status"]
        test_patch = OFFERS / "phase19-exit-registration-test.patch"
        test_patch.write_bytes(git("diff", "--binary", BASE, "HEAD", "--", TEST))
        record["test_patch"] = {
            "path": str(test_patch),
            "sha256": hashlib.sha256(test_patch.read_bytes()).hexdigest(),
            "scope": [TEST],
        }
        RECEIPT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(record["test_head"])
        return

    claim = git("rev-parse", "HEAD").decode().strip()
    original = git("show", f"{BASE}:{KEYS}")
    assert (ROOT / KEYS).read_bytes() == original
    source = original.decode("utf-8")
    anchor = "PHASE_EXIT_NAMES: Final = MappingProxyType(\n"
    assert source.count(anchor) == 1
    candidate = source.replace(anchor, INSERTION + anchor, 1)
    map_entry = "        6: (*PHASE_6_EXIT_NAMES, *COMMON_EXIT_NAMES),\n"
    assert candidate.count(map_entry) == 1
    candidate = candidate.replace(
        map_entry,
        map_entry + "        19: (*PHASE_19_EXIT_NAMES, *COMMON_EXIT_NAMES),\n",
        1,
    )
    candidate_tree = ast.parse(candidate, filename=KEYS)
    compile(candidate_tree, KEYS, "exec")
    patch = OFFERS / "phase19-exit-registration-keys.patch"
    patch.write_text(
        "".join(
            difflib.unified_diff(
                source.splitlines(keepends=True),
                candidate.splitlines(keepends=True),
                fromfile="a/" + KEYS,
                tofile="b/" + KEYS,
            )
        ),
        encoding="utf-8",
        newline="\n",
    )
    data = (ROOT / TEST).read_bytes()
    test_tree = ast.parse(data, filename=TEST)
    compile(test_tree, TEST, "exec")
    ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
    mypy = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe"
    checks = [
        check("ruff", [ruff, "check", "--no-cache", TEST]),
        check("ruff-format", [ruff, "format", "--check", "--no-cache", TEST]),
        check(
            "mypy",
            [
                mypy,
                "--strict",
                "--follow-imports=silent",
                "--no-incremental",
                "--cache-dir",
                str(CACHE / "mypy-cache"),
                TEST,
            ],
        ),
        check("keys-patch-apply-check-only", ["git", "apply", "--check", str(patch)]),
        check("diff-check", ["git", "diff", "--check"]),
    ]
    expected = next(
        node.value
        for node in test_tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "EXPECTED_PHASE_19_NAMES" for target in node.targets)
    )
    names = ast.literal_eval(expected)
    assert isinstance(names, tuple) and len(names) == 16 and len(set(names)) == 16
    record = {
        "utc": datetime.now(UTC).isoformat(),
        "base": BASE,
        "claim_head": claim,
        "claim_pushed": True,
        "root": str(ROOT),
        "test_scope": [TEST],
        "test_sha256": hashlib.sha256(data).hexdigest(),
        "expected_names": names,
        "expected_source": "literal test-owned tuple; no subject constant, report parser or monkeypatch registration",
        "ast": "PASS",
        "compile": "PASS: test and unapplied keys candidate only; no imports or product execution",
        "test_functions_source": sum(isinstance(node, ast.FunctionDef) and node.name.startswith("test_") for node in test_tree.body),
        "keys_offer": {
            "path": str(patch),
            "sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
            "base_blob": git("rev-parse", f"{BASE}:{KEYS}").decode().strip(),
            "base_sha256": hashlib.sha256(original).hexdigest(),
            "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
            "state": "UNAPPLIED: exact keys19 tuple plus map19 only, pending P6 release",
        },
        "checks": checks,
        "runtime": "UNRUN: no pytest/Linux/probes/SSH/sync; keys19 absent on actual frozen source",
        "limitation": "Registration-dependent controls intentionally require adoption of the separate keys19 hunk; static PASS is not behavioral or phase acceptance. Synthetic all-True inputs write no phase_gate rows or LIVE authority.",
    }
    RECEIPT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    for result in checks:
        print(result["label"], result["exit_code"], result["stdout"], result["stderr"])
    if any(result["exit_code"] for result in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

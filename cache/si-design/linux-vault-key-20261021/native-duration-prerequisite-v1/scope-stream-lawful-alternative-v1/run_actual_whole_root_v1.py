"""Record one ordinary gate and immutable source guards; never retry it."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd().resolve()
HERE = Path(__file__).resolve().parent
LABEL = "R11-SCOPE-NATIVE-EMPTY-CANONICAL"
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout.decode().strip()


def guards(freeze):
    source = {name: digest(ROOT / name) for name in freeze["pins"]}
    memory = {name: digest(MEMORY / name) for name in freeze["shared_memory_pins"]}
    extras = {name: digest(ROOT / name) for name in freeze["ignored_extras_hash_only_no_content"]}
    return {
        "source_exact": source == freeze["pins"],
        "source_inventory_exact": set(git("ls-files", "-z").split("\0")) - {""} == set(source),
        "shared_memory_exact": memory == freeze["shared_memory_pins"],
        "ignored_extras_hash_only_exact": extras == freeze["ignored_extras_hash_only_no_content"],
        "head_exact": git("rev-parse", "HEAD") == freeze["head"],
        "working_tree_clean": git("status", "--porcelain") == "",
    }


def main():
    assert HERE.is_relative_to(ROOT / ".cache")
    frozen_path = HERE / "actual-whole-before-root-v1.json"
    frozen_digest = digest(frozen_path)
    freeze = json.loads(frozen_path.read_bytes())
    before = guards(freeze)
    assert all(before.values()), before
    assert not (ROOT / ".cache/linux-gate" / LABEL).exists()
    result_path = HERE / "actual-whole-host-result-root-v1.json"
    assert not result_path.exists()
    result = {
        "status": "HOST_COMPLETED_RESULT_REQUIRES_ROOT_AND_PEER_AUDIT",
        "freeze_sha256": frozen_digest, "head": freeze["head"], "label": LABEL,
        "before": before, "normal_cli_exit": None, "after": None,
        "command": [sys.executable, "-I", "scripts/linux_gate.py", "gate", "--label", LABEL],
        "original_gate_no_retry_no_budget_change": True,
    }
    stdout_path = HERE / "actual-whole-host-stdout-root-v1.txt"
    stderr_path = HERE / "actual-whole-host-stderr-root-v1.txt"
    try:
        with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
            child = subprocess.run(result["command"], cwd=ROOT, stdout=out, stderr=err)
        result["normal_cli_exit"] = child.returncode
    except Exception as exc:
        result["exception_type"] = type(exc).__name__
    finally:
        try:
            result["after"] = guards(freeze)
        except Exception as exc:
            result["after_guard_exception_type"] = type(exc).__name__
        result["stdout_sha256"] = digest(stdout_path) if stdout_path.exists() else None
        result["stderr_sha256"] = digest(stderr_path) if stderr_path.exists() else None
        with result_path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    print(json.dumps({"result": str(result_path), "sha256": digest(result_path),
                      "normal_cli_exit": result["normal_cli_exit"], "after": result["after"]}))
    return 0 if result["normal_cli_exit"] == 0 and result["after"] and all(result["after"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())

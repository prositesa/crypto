"""Correct runner file modes only; leave the failed first run and source untouched."""

import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"
TARGET = "src/trader_domain/brain_calibration_cohort.py"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = json.loads((HERE / "source-pins.json").read_bytes())


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def current() -> dict[str, str]:
    return {p.relative_to(SOURCE).as_posix(): sha(p.read_bytes())
            for p in sorted(SOURCE.rglob("*")) if p.is_file()}


assert PINS == current()
OUT = HERE / "statics-run0002"
OUT.mkdir()
(OUT / "pins.json").write_bytes((HERE / "source-pins.json").read_bytes())
(OUT / "run_inner.py").write_bytes((HERE / "run_static_inner_v2.py").read_bytes())
jobs = [
    ("ruff-check", ["/opt/venv/bin/ruff", "check", "--no-cache", "--config", "/tmp/source/pyproject.toml", TARGET]),
    ("ruff-format-check", ["/opt/venv/bin/ruff", "format", "--check", "--no-cache", "--config", "/tmp/source/pyproject.toml", TARGET]),
    ("mypy-strict", ["/opt/venv/bin/mypy", "--strict", "--config-file", "/tmp/source/pyproject.toml", "--no-incremental", "--cache-dir=/tmp/mypy", TARGET]),
]
results = []
for label, tool in jobs:
    assert PINS == current()
    argv = [
        "docker", "run", "--rm", "--pull=never", "--name", "cohort-doc-statics-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=cohort-doc-only-statics-01a16039", "--platform", "linux/amd64",
        "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
        "--mount", "type=bind,source=" + str(SOURCE) + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(OUT) + ",target=/control,readonly",
        "--workdir", "/prototype", "--env", "LC_ALL=C.UTF-8",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "-X", "utf8=1",
        "/control/run_inner.py", *tool,
    ]
    started = time.monotonic()
    done = subprocess.run(argv, capture_output=True, check=False, timeout=120)
    (OUT / (label + ".stdout.txt")).write_bytes(done.stdout)
    (OUT / (label + ".stderr.txt")).write_bytes(done.stderr)
    results.append({"label": label, "command": argv, "tool_command": tool,
                    "exit": done.returncode, "seconds": round(time.monotonic() - started, 6),
                    "stdout_sha256": sha(done.stdout), "stdout_bytes": len(done.stdout),
                    "stderr_sha256": sha(done.stderr), "stderr_bytes": len(done.stderr)})
    print(label, done.returncode, flush=True)
    if done.returncode != 0:
        break
assert PINS == current()
receipt = {
    "status": "CHANGED_SOURCE_STATIC_GREEN" if len(results) == 3 and all(r["exit"] == 0 for r in results) else "STATIC_RED_PRESERVED_NO_REWRITE",
    "source_before": PINS, "source_after": current(), "image": IMAGE,
    "results": results, "target": TARGET, "source_files_in_closure": len(PINS),
    "original_locked_config_sha256": PINS["pyproject.toml"],
    "tool_runner_sha256": sha((OUT / "run_inner.py").read_bytes()),
    "image_reused_from_original_static_epoch": "original-record-cohort-v1/runs/run0010/receipt.json",
    "runner_correction": "Windows bind marked files executable. Original runner copied to tmp and chmod644 before Ruff; this repeats exactly that file-mode preparation, with no product import and unchanged target bytes.",
    "prior_static_RED_preserved": "statics-run0001/receipt.json",
    "network": "none", "source_readonly": True, "default_HOME_unchanged": True,
    "account_mounts": False, "actual_repository_mount": False,
    "project_import_execution": False, "scanner_or_pytest_collection_or_functional_runtime": False,
    "strict_tool_may_parse_transitive_declared_source_without_executing_it": True,
    "raw_hash_semantics": "subprocess bytes preserved verbatim using write_bytes",
    "not_actual_gate_or_runtime_credit": True,
}
(OUT / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode("ascii"))
raise SystemExit(0 if receipt["status"] == "CHANGED_SOURCE_STATIC_GREEN" else 1)

"""PROPOSAL ONLY: run inside Root's frozen native Linux container after review.

No Docker dispatch is performed here. Existing /p8-input is read-only and /p8-out must
be a new writable run directory. Pin this driver's bytes in the outer source receipt.
"""

import hashlib
import json
import os
import signal
import subprocess
from pathlib import Path

PYTHON = "/opt/venv/bin/python"
INPUT = Path("/p8-input")
OUTPUT = Path("/p8-out")
TIMEOUT_SECONDS = 3600


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command(arguments, label):
    stdout_path = OUTPUT / (label + ".stdout.log")
    stderr_path = OUTPUT / (label + ".stderr.log")
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        process = subprocess.Popen(
            [PYTHON, "-I", *arguments], cwd="/work", stdout=stdout, stderr=stderr,
            start_new_session=True,
        )
        try:
            returncode = process.wait(timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=30)
            raise
    if returncode:
        raise RuntimeError(f"{label} refused, exit {returncode}; original logs retained")
    result = json.loads(stdout_path.read_text(encoding="utf-8"))
    assert result["executed"] is False and result["installed"] is False
    (OUTPUT / (label + ".json")).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    server = command([
        "scripts/deploy/qualify_ollama_server_artifact.py", "--artifact",
        str(INPUT / "ollama-0.40.3/ollama-linux-arm64.tar.zst"),
    ], "ollama-server-qualify")
    assert server["status"] == "STATIC_OLLAMA_SERVER_QUALIFIED_RUNTIME_OPEN"
    assert server["archive_bytes"] == 1558419074
    assert server["archive_sha256"] == "5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8"
    assert server["tar_bytes"] == 2248079360 and len(server["members"]) == 51
    paths = [OUTPUT / (f"qwen-{i}.tar.gz") for i in (1, 2)]
    builds = []
    for i, path in enumerate(paths, 1):
        builds.append(command([
            "scripts/deploy/build_ollama_model_bundle.py", "--model", "qwen3.5:2b-q4_K_M",
            "--manifest", str(INPUT / "qwen3.5-2b-q4_K_M/manifest.json"),
            "--blobs-dir", str(INPUT / "qwen3.5-2b-q4_K_M/blobs"), "--output", str(path),
        ], f"qwen-build{i}"))
    assert builds[0] == builds[1]
    hashes = [sha256(path) for path in paths]
    sizes = [path.stat().st_size for path in paths]
    assert hashes[0] == hashes[1] and sizes[0] == sizes[1]
    verified = []
    for i, path in enumerate(paths, 1):
        row = command(["scripts/deploy/verify_ollama_model_bundle.py", "--bundle", str(path)], f"qwen-verify{i}")
        assert row["model"] == "qwen3.5:2b-q4_K_M"
        assert row["blob_count"] == 6 and row["blob_bytes"] == 1945781358
        assert row["artifact_sha256"] == "1e2d21a4f03ab9e4a9c1976a4b7e88f21de61d65f2c5485d8fde8942be73f1e7"
        assert row["bundle_sha256"] == hashes[i-1] and row["bundle_bytes"] == sizes[i-1]
        assert row["tar_sha256"] == builds[i-1]["tar_sha256"]
        assert row["loaded"] is row["installed_layout_measured"] is False
        verified.append(row)
    result = {"status": "QUALIFIED_OFFLINE_ARTIFACTS_ONLY", "server": server, "qwen_builds": builds,
              "qwen_verifications": verified, "provider_executed": False, "installed": False}
    with (OUTPUT / "OLLAMA_QWEN_RESULT.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()

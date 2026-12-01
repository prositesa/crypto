"""Host orchestration only: no product imports or execution on Windows."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SOURCE = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p8-gemma-source-48d5")
INPUT = Path("C:/Users/NSDAA/CRYPTO/.cache/p8-cli-artifacts/gemma4-e4b")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p8-resume-20261201/model-proof/gemma4-e4b-two-build-48d506")
CONTROL = Path(__file__).parent
HEAD = "48d506940b53e9553724ef846361e08985bc9b8a"
TREE = "551b16522433466c090982d83a8473608b1bc163"
IMAGE = "sha256:8115a2d27ad5d3fed6c9a045a9c211ca300af0f0626e59289692a39449a03cce"
NAME = "p8-gemma-two-build-48d506-20261201"
FILES = ["scripts/deploy/build_ollama_model_bundle.py", "scripts/deploy/verify_ollama_model_bundle.py"]


def utc():
    return datetime.now(timezone.utc).isoformat()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=SOURCE).decode().strip()


def source_snapshot():
    head, tree, status = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}"), git("status", "--porcelain=v1")
    if head != HEAD or tree != TREE or status:
        raise RuntimeError("SOURCE_NOT_EXACT_CLEAN")
    files = {}
    for name in FILES:
        data = (SOURCE / name).read_bytes()
        expected = subprocess.check_output(["git", "show", HEAD + ":" + name], cwd=SOURCE)
        if data != expected:
            raise RuntimeError("SOURCE_FILE_DIFFERS_FROM_GIT")
        files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "git_blob": git("rev-parse", HEAD + ":" + name)}
    return {"head": head, "tree": tree, "status_porcelain": status, "files": files}


def image_snapshot():
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", IMAGE]))[0]
    if image["Id"] != IMAGE or image["Architecture"] != "amd64" or image["Os"] != "linux":
        raise RuntimeError("IMAGE_IDENTITY")
    return {key: image.get(key) for key in ["Id", "Architecture", "Os", "Created"]}


def input_snapshot(provenance):
    result = {}
    for name, row in provenance["files"].items():
        path = INPUT / name
        info = path.lstat()
        observed = [info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns]
        if not stat.S_ISREG(info.st_mode) or observed != row["identity"] or row["state"] != "VERIFIED_INPUT_BYTES":
            raise RuntimeError("INPUT_CUSTODY_CHANGED")
        result[name] = {"identity": observed, "bytes": row["actual_bytes"], "sha256": row["actual_sha256"]}
    if len(result) != 8:
        raise RuntimeError("INPUT_COUNT")
    return result


def main():
    before = source_snapshot()
    image_before = image_snapshot()
    provenance_raw = (INPUT / "PROVENANCE.json").read_bytes()
    if hashlib.sha256(provenance_raw).hexdigest() != "863b8b9680bd111d8444c4c03e9da19228ef728c372007420222569b33cd7ee8":
        raise RuntimeError("ACQUISITION_RECEIPT_PIN")
    provenance = json.loads(provenance_raw)
    if provenance["state"] != "ALL_PINNED_INPUT_BYTES_VERIFIED_NOT_BUILT":
        raise RuntimeError("INPUT_NOT_VERIFIED")
    inputs_before = input_snapshot(provenance)
    free = shutil.disk_usage(OUT.parent).free
    if free < 2 * (6_583_656_505 + 16 * 1024 * 1024):
        raise RuntimeError("DISK_HEADROOM")
    if subprocess.check_output(["docker", "ps", "-a", "--filter", "name=^/" + NAME + "$", "--format", "{{.ID}}"]).strip():
        raise RuntimeError("OWNED_CONTAINER_NAME_EXISTS")
    OUT.mkdir(exist_ok=False)
    command = [
        "docker", "run", "--rm", "--pull", "never", "--name", NAME,
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--user", "1000:1000",
        "--pids-limit", "64", "--memory", "512m", "--cpus", "2",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
        "--mount", "type=bind,src=" + str(SOURCE) + ",dst=/src,readonly",
        "--mount", "type=bind,src=" + str(INPUT) + ",dst=/input,readonly",
        "--mount", "type=bind,src=" + str(CONTROL) + ",dst=/control,readonly",
        "--mount", "type=bind,src=" + str(OUT) + ",dst=/out",
        "--workdir", "/src", IMAGE, "python3", "-I", "-B", "-u", "/control/two_build_linux.py",
    ]
    context = {
        "format": "p8.gemma4-e4b.two-build-context.v1", "started_utc": utc(),
        "source_before": before, "source_path": str(SOURCE), "image_before": image_before,
        "inputs_before": inputs_before, "input_path": str(INPUT),
        "input_provenance_sha256": hashlib.sha256(provenance_raw).hexdigest(),
        "input_provenance_path": str(INPUT / "PROVENANCE.json"),
        "vendor_sha256": "dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c",
        "docker_command": command, "disk_free_before_bytes": free,
        "installed": False, "loaded": False, "executed": False,
    }
    (OUT / "context.json").write_text(json.dumps(context, indent=2, sort_keys=True) + "\n", encoding="ascii")
    stdout_path, stderr_path = OUT / "docker.stdout.txt", OUT / "docker.stderr.txt"
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
        try:
            for line in process.stdout:
                stdout.write(line)
                stdout.flush()
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
            code = process.wait()
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait()
            process.stdout.close()
    after = source_snapshot()
    image_after = image_snapshot()
    inputs_after = input_snapshot(provenance)
    remaining = subprocess.check_output(["docker", "ps", "-a", "--filter", "name=^/" + NAME + "$", "--format", "{{.ID}}"]).decode().strip()
    report_raw = (OUT / "receipt.linux.json").read_bytes()
    report = json.loads(report_raw)
    final = {
        "format": "p8.gemma4-e4b.two-build-receipt.v1", "model": "gemma4:e4b",
        "state": report["state"], "source_before": before, "source_after": after,
        "source_unchanged": before == after, "image_before": image_before, "image_after": image_after,
        "inputs_before": inputs_before, "inputs_after": inputs_after,
        "inputs_custody_unchanged": inputs_before == inputs_after,
        "docker_command": command, "docker_exit": code,
        "owned_container_removed": not remaining, "owned_container_name": NAME,
        "linux_receipt": {"path": str(OUT / "receipt.linux.json"), "bytes": len(report_raw), "sha256": hashlib.sha256(report_raw).hexdigest()},
        "artifact": report.get("cli_runs", [{}])[0].get("report"),
        "full_byte_comparison": report.get("full_byte_comparison"),
        "started_utc": context["started_utc"], "finished_utc": utc(),
        "disk_free_before_bytes": free, "disk_free_after_bytes": shutil.disk_usage(OUT).free,
        "installed": False, "loaded": False, "executed": False, "runtime_admission": False,
        "input_provenance_sha256": context["input_provenance_sha256"],
    }
    (OUT / "receipt.json").write_text(json.dumps(final, indent=2, sort_keys=True) + "\n", encoding="ascii")
    if code != 0 or remaining or before != after or inputs_before != inputs_after or image_before != image_after or report["state"] != "TWO_BUILD_IDENTICAL_BOTH_STREAM_VERIFIED_RUNTIME_OPEN":
        raise RuntimeError("TWO_BUILD_NOT_ACCEPTED")
    print(json.dumps({"event": "HOST_TWO_BUILD_ACCEPTED_RUNTIME_OPEN", "receipt": str(OUT / "receipt.json"), "sha256": hashlib.sha256((OUT / "receipt.json").read_bytes()).hexdigest()}), flush=True)


if __name__ == "__main__":
    main()

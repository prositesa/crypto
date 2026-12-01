"""Offline invocation of the unchanged, pinned model builder/verifier CLIs."""

import hashlib
import json
import os
import resource
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("/out")
CHUNK = 1024 * 1024
CONTEXT = json.loads((OUT / "context.json").read_bytes())
REPORT = {
    "format": "p8.gemma4-e4b.two-build-linux.v1",
    "state": "RUNNING_NOT_ACCEPTED",
    "context_sha256": hashlib.sha256((OUT / "context.json").read_bytes()).hexdigest(),
    "python": sys.version,
    "python_executable": sys.executable,
    "platform": sys.platform,
    "uid": os.getuid(),
    "gid": os.getgid(),
    "started_utc": datetime.now(timezone.utc).isoformat(),
    "cli_runs": [],
    "installed": False,
    "loaded": False,
    "executed": False,
    "runtime_admission": False,
}


def utc():
    return datetime.now(timezone.utc).isoformat()


def save():
    REPORT["updated_utc"] = utc()
    temporary = OUT / ".receipt.linux.tmp"
    with temporary.open("x", encoding="ascii") as target:
        json.dump(REPORT, target, indent=2, sort_keys=True)
        target.write("\n")
        target.flush()
        os.fsync(target.fileno())
    temporary.replace(OUT / "receipt.linux.json")


def identity(info):
    return [info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns]


def observed(path):
    value = path.lstat()
    if not stat.S_ISREG(value.st_mode):
        raise RuntimeError("NOT_REGULAR:" + path.name)
    return identity(value)


def snapshot(path, expected_bytes, expected_sha256, hash_bytes):
    before = observed(path)
    if before[3] != expected_bytes:
        raise RuntimeError("SNAPSHOT_SIZE:" + path.name)
    if hash_bytes:
        digest = hashlib.sha256()
        count = 0
        with path.open("rb") as source:
            if identity(os.fstat(source.fileno())) != before:
                raise RuntimeError("SNAPSHOT_OPEN_CHANGED")
            while count < expected_bytes:
                data = source.read(min(CHUNK, expected_bytes - count))
                if not data:
                    raise RuntimeError("SNAPSHOT_SHORT")
                digest.update(data)
                count += len(data)
            if source.read(1) or identity(os.fstat(source.fileno())) != before:
                raise RuntimeError("SNAPSHOT_READ_CHANGED")
        if digest.hexdigest() != expected_sha256:
            raise RuntimeError("SNAPSHOT_SHA256:" + path.name)
    if observed(path) != before:
        raise RuntimeError("SNAPSHOT_PATH_CHANGED")
    return {"identity": before, "bytes": expected_bytes, "sha256": expected_sha256, "actual_full_sha256_measured": hash_bytes}


def cli(label, command):
    REPORT["stage"] = label
    save()
    print(json.dumps({"event": "CLI_START", "label": label, "utc": utc(), "command": command}), flush=True)
    stdout_path = OUT / (label + ".stdout.json")
    stderr_path = OUT / (label + ".stderr.txt")
    started = time.monotonic()
    started_utc = utc()
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        completed = subprocess.run(command, cwd="/src", stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
    stdout = stdout_path.read_bytes() if stdout_path.stat().st_size <= 65_536 else b""
    stderr = stderr_path.read_bytes() if stderr_path.stat().st_size <= 65_536 else b""
    row = {
        "label": label, "command": command, "started_utc": started_utc,
        "finished_utc": utc(), "elapsed_seconds": round(time.monotonic() - started, 3),
        "exit": completed.returncode,
        "stdout": {"path": stdout_path.name, "bytes": stdout_path.stat().st_size, "sha256": hashlib.sha256(stdout).hexdigest()},
        "stderr": {"path": stderr_path.name, "bytes": stderr_path.stat().st_size, "sha256": hashlib.sha256(stderr).hexdigest()},
    }
    REPORT["cli_runs"].append(row)
    if completed.returncode != 0:
        row["failure_stdout"] = stdout.decode("utf-8", errors="replace")
        row["failure_stderr"] = stderr.decode("utf-8", errors="replace")
        save()
        raise RuntimeError("CLI_FAILED:" + label)
    if not stdout or stderr:
        save()
        raise RuntimeError("CLI_OUTPUT_BOUND_OR_STDERR:" + label)
    row["report"] = json.loads(stdout)
    save()
    print(json.dumps({"event": "CLI_COMPLETE", "label": label, "exit": completed.returncode, "elapsed_seconds": row["elapsed_seconds"], "report": row["report"]}), flush=True)
    return row["report"]


def compare_files(left, right):
    print(json.dumps({"event": "FULL_BYTE_COMPARISON_START", "utc": utc()}), flush=True)
    before = [observed(left), observed(right)]
    digests = [hashlib.sha256(), hashlib.sha256()]
    total = 0
    with left.open("rb") as first, right.open("rb") as second:
        if [identity(os.fstat(first.fileno())), identity(os.fstat(second.fileno()))] != before:
            raise RuntimeError("COMPARISON_OPEN_CHANGED")
        while True:
            a, b = first.read(CHUNK), second.read(CHUNK)
            if a != b:
                raise RuntimeError("FULL_BYTE_COMPARISON_DIFFERENT")
            if not a:
                break
            total += len(a)
            digests[0].update(a)
            digests[1].update(b)
        if [identity(os.fstat(first.fileno())), identity(os.fstat(second.fileno()))] != before:
            raise RuntimeError("COMPARISON_READ_CHANGED")
    if [observed(left), observed(right)] != before:
        raise RuntimeError("COMPARISON_PATH_CHANGED")
    REPORT["full_byte_comparison"] = {"equal": True, "bytes_compared": total, "sha256_both_independently_measured": [d.hexdigest() for d in digests], "identities_before_after_unchanged": before, "finished_utc": utc()}
    save()
    print(json.dumps({"event": "FULL_BYTE_COMPARISON_EQUAL", "bytes": total, "sha256": digests[0].hexdigest()}), flush=True)


def main():
    REPORT["source_before"] = {name: snapshot(Path("/src") / name, row["bytes"], row["sha256"], True) for name, row in CONTEXT["source_before"]["files"].items()}
    REPORT["input_before"] = {name: snapshot(Path("/input") / name, row["bytes"], row["sha256"], True) for name, row in CONTEXT["inputs_before"].items()}
    REPORT["mounts"] = {point: next(line.strip() for line in Path("/proc/self/mountinfo").read_text().splitlines() if line.split()[4] == point) for point in ["/src", "/input", "/out", "/control"]}
    if not all("ro" in REPORT["mounts"][point].split()[5].split(",") for point in ["/src", "/input", "/control"]):
        raise RuntimeError("REQUIRED_MOUNT_NOT_READONLY")
    REPORT["resource_limits_before"] = {name: Path("/sys/fs/cgroup", name).read_text().strip() for name in ["memory.max", "memory.events", "pids.max", "cpu.max"]}
    save()
    builder = [sys.executable, "-I", "-B", "/src/scripts/deploy/build_ollama_model_bundle.py", "--model", "gemma4:e4b", "--manifest", "/input/manifest.json", "--blobs-dir", "/input/blobs"]
    builds = [cli("build-" + str(number), [*builder, "--output", "/out/build-" + str(number) + ".tar.gz"]) for number in [1, 2]]
    if builds[0] != builds[1]:
        raise RuntimeError("BUILD_REPORTS_DIFFER")
    compare_files(OUT / "build-1.tar.gz", OUT / "build-2.tar.gz")
    verifier = [sys.executable, "-I", "-B", "/src/scripts/deploy/verify_ollama_model_bundle.py"]
    verified = [cli("verify-" + str(number), [*verifier, "--bundle", "/out/build-" + str(number) + ".tar.gz"]) for number in [1, 2]]
    if verified[0] != verified[1]:
        raise RuntimeError("VERIFY_REPORTS_DIFFER")
    for report in [*builds, *verified]:
        if report["format"] != "trader.ollama-model-bundle.v1" or report["model"] != "gemma4:e4b" or report["blob_count"] != 7 or report["blob_bytes"] != 6_583_656_505 or report["artifact_sha256"] != CONTEXT["vendor_sha256"]:
            raise RuntimeError("REPORT_BINDING")
        if any(report[key] is not False for key in ["installed", "loaded", "executed", "signature_verified", "installed_layout_measured"]):
            raise RuntimeError("REPORT_FALSE_RUNTIME_FLAGS")
        for key in ["bundle_bytes", "bundle_sha256", "tar_bytes", "tar_sha256"]:
            if report[key] != builds[0][key]:
                raise RuntimeError("BUILD_VERIFY_IDENTITY_DIFFER")
    if REPORT["full_byte_comparison"]["bytes_compared"] != builds[0]["bundle_bytes"] or any(value != builds[0]["bundle_sha256"] for value in REPORT["full_byte_comparison"]["sha256_both_independently_measured"]):
        raise RuntimeError("INDEPENDENT_BUNDLE_IDENTITY_DIFFER")
    REPORT["source_after"] = {name: snapshot(Path("/src") / name, row["bytes"], row["sha256"], True) for name, row in CONTEXT["source_before"]["files"].items()}
    REPORT["input_after"] = {name: snapshot(Path("/input") / name, row["bytes"], row["sha256"], False) for name, row in CONTEXT["inputs_before"].items()}
    if REPORT["source_before"] != REPORT["source_after"] or any(REPORT["input_before"][name]["identity"] != REPORT["input_after"][name]["identity"] for name in REPORT["input_before"]):
        raise RuntimeError("SOURCE_OR_INPUT_CHANGED")
    REPORT["max_child_rss_kib"] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    REPORT["resource_events_after"] = Path("/sys/fs/cgroup/memory.events").read_text().strip()
    REPORT["state"] = "TWO_BUILD_IDENTICAL_BOTH_STREAM_VERIFIED_RUNTIME_OPEN"
    REPORT["completed_utc"] = utc()
    save()
    print(json.dumps({"event": "TWO_BUILD_COMPLETE", "bundle_bytes": builds[0]["bundle_bytes"], "bundle_sha256": builds[0]["bundle_sha256"], "tar_bytes": builds[0]["tar_bytes"], "tar_sha256": builds[0]["tar_sha256"], "installed": False, "loaded": False, "executed": False}), flush=True)


if __name__ == "__main__":
    try:
        main()
    except BaseException as error:
        REPORT["state"] = "FAILED_NOT_ACCEPTED"
        REPORT["error_type"] = type(error).__name__
        REPORT["error"] = str(error)
        REPORT["failed_utc"] = utc()
        save()
        print(json.dumps({"event": "BUILD_OR_VERIFICATION_FAILED", "error": str(error)}), flush=True)
        raise

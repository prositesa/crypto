"""One offline original-producer materialization; never execute the vendor ELF.

This CACHE driver is invoked only by the existing linux_gate ContainerSpec run.
Its fixed mounts contain public inputs, original source and a new owned export.
"""

from __future__ import annotations

# ruff: noqa: INP001, S603, T201 -- Standalone offline workflow; two fixed original CLI argv lists and one public receipt.
import json
import os
import platform
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

from trader_domain.clock import SystemClock

INPUT = Path("/p7-approved-input")
OUTPUT = Path("/p7-approved-output")
REQUEST = Path("/p7-materialization-request.json")
PYTHON = "/opt/venv/bin/python"
LEAF = "claude-cli-2.1.292-approved.tar.gz"
BUNDLE_BYTES = 110318926
BUNDLE_SHA256 = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
TAR_BYTES = 250808320
TAR_SHA256 = "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
ARTIFACT_BYTES = 250798072
ARTIFACT_SHA256 = "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
MANIFEST_SHA256 = "64f5abe05a43151810acf8c25169872e41293c96d3ae73d6508733a8b336e2b1"
TREE_SHA256 = "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
CLOCK = SystemClock()


def write(name: str, value: object) -> None:
    with (OUTPUT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def run(argv: list[str], name: str, deadline: float) -> dict[str, Any]:
    remaining = deadline - CLOCK.monotonic_ns() / 1_000_000_000
    if remaining <= 0:
        raise TimeoutError("MATERIALIZATION_DEADLINE")
    process = None
    with (
        (OUTPUT / (name + ".stdout.json")).open("xb") as stdout,
        (OUTPUT / (name + ".stderr.log")).open("xb") as stderr,
    ):
        try:
            process = subprocess.Popen(
                argv,
                cwd="/work",
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
            code = process.wait(timeout=remaining)
        except BaseException as failure:
            if process is not None and process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass  # The bounded command may have exited between poll and kill.
                except OSError:
                    failure.add_note("OWNED_PROCESS_GROUP_KILL_UNCONFIRMED")
                try:
                    process.wait(timeout=30)
                except (OSError, subprocess.TimeoutExpired):
                    failure.add_note("OWNED_PROCESS_REAP_UNCONFIRMED")
            raise
    if code != 0:
        raise ValueError("ORIGINAL_" + name.upper() + "_REFUSED")
    result = json.loads((OUTPUT / (name + ".stdout.json")).read_text(encoding="utf-8"))
    if type(result) is not dict:
        raise ValueError("ORIGINAL_REPORT_UNAVAILABLE")
    return result


def check(report: dict[str, Any], *, verified: bool) -> None:
    expected = {
        "format": "trader.cli-bundle.v1",
        "provider": "claude_cli",
        "version": "2.1.292",
        "bundle_bytes": BUNDLE_BYTES,
        "bundle_sha256": BUNDLE_SHA256,
        "tar_bytes": TAR_BYTES,
        "tar_sha256": TAR_SHA256,
        "candidate_installed_tree_sha256": TREE_SHA256,
        "installed_tree_format": "brain.cli.tree.v1",
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    if verified:
        expected |= {
            "artifact_bytes": ARTIFACT_BYTES,
            "artifact_sha256": ARTIFACT_SHA256,
            "source_manifest_sha256": MANIFEST_SHA256,
        }
    if any(report.get(key) != value for key, value in expected.items()):
        # In particular, a different real gzip result is retained, never silently repinned.
        raise ValueError("MATERIALIZED_BYTES_DIFFER_FROM_APPROVED_RECEIPT")


def main() -> int:
    if sys.argv[1:] or sys.platform != "linux" or platform.machine() != "x86_64":
        raise ValueError("FIXED_LINUX_AMD64_MATERIALIZATION_ONLY")
    request = json.loads(REQUEST.read_text(encoding="utf-8"))
    deadline = CLOCK.monotonic_ns() / 1_000_000_000 + request["budget_seconds"]
    bundle = OUTPUT / LEAF
    record: dict[str, Any] = {
        "format": "p7.approved-vendor-materialization.v1",
        "status": "STARTED",
        "source": request["source"],
        "image_id": request["image_id"],
        "machine": platform.machine(),
        "python": platform.python_version(),
        "build_count": 0,
        "verification_count": 0,
        "reproducibility_replayed": False,
        "provider_executed": False,
        "installed": False,
        "installed_tree_measured": False,
        "production_release_accepted": False,
        "phase_accepted": False,
    }
    try:
        built = run(
            [
                PYTHON,
                "-I",
                "scripts/deploy/build_claude_bundle.py",
                "--manifest",
                str(INPUT / "manifest.json"),
                "--artifact",
                str(INPUT / "claude-linux-arm64"),
                "--output",
                str(bundle),
            ],
            "build",
            deadline,
        )
        record["build_count"] = 1
        record["producer"] = built
        check(built, verified=False)
        verified = run(
            [PYTHON, "-I", "scripts/deploy/verify_claude_bundle.py", "--bundle", str(bundle)],
            "verify",
            deadline,
        )
        record["verification_count"] = 1
        record["verifier"] = verified
        check(verified, verified=True)
        # The original verifier already hashed the actual bundle bytes; do not replay it here.
        info = bundle.stat(follow_symlinks=False)
        if not info.st_size == BUNDLE_BYTES:
            raise ValueError("EXPORTED_ARTIFACT_SIZE_CHANGED")  # noqa: TRY301 -- Retain the one fixed materialization failure receipt.
        record.update(
            status="MATERIALIZED_VENDOR_DATA_ONLY",
            producer=built,
            verifier=verified,
            artifact={"name": LEAF, "bytes": BUNDLE_BYTES, "sha256": BUNDLE_SHA256},
        )
    except BaseException as failure:
        record.update(
            status="MATERIALIZATION_REFUSED",
            error_type=type(failure).__name__,
            reason=str(failure) if isinstance(failure, ValueError) else "OWNED_COMMAND_FAILED",
        )
        try:
            write("RESULT.json", record)
        except BaseException as receipt_failure:
            failure.add_note("MATERIALIZATION_FAILURE_RECEIPT_UNCONFIRMED")
            raise failure from receipt_failure
        raise
    write("RESULT.json", record)
    print("P7_APPROVED_VENDOR_MATERIALIZATION " + json.dumps(record, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":

    def interrupted(_number: int, _frame: object) -> None:
        raise InterruptedError("MATERIALIZATION_INTERRUPTED")

    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, interrupted)
    raise SystemExit(main())

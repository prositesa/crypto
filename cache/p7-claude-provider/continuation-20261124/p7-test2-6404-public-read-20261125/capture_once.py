"""Fixed CACHE metadata observation, never a native test or disposition grant.

Default prints HOLD. Root explicitly invokes --execute only after reading the
actual program, SAME workflow review and the Linux mechanism controls. No
qualification or product guard is added by this workflow.
"""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE observation CLI; stdout is explicit metadata.
import argparse
import base64
import hashlib
import importlib.util
import json
import shlex
import sys
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".cache/integration/frozen/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125"
HEAD = "73768959738008a3ae79e310128c6d67f3198fbf"
LABEL = "READ-P7-TEST2-ROOT6404-28065DCD-20261125"
FAILED_EXIT = 3
INCIDENT_RUN = "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e"
INCIDENT_DEV, INCIDENT_INO = 27, 36966953
OUTPUT = A / "observation"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def native_source() -> bytes:
    body = (A / "native_readonly_probe.py").read_bytes()
    future = b"from __future__ import annotations\n"
    if body.count(future) != 1:
        raise RuntimeError("Native source preparation changed")
    return (
        future
        + (A / "original_namespace_source.txt").read_bytes()
        + b"\n"
        + body.replace(future, b"", 1)
    )


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One fixed read/evidence lifetime preserving every independent failure.
    q = load(C / "_wf/claude-85437152/qualify.py", "p7_ttl_custody_original_qualify")
    before = q.receipt.ident(SOURCE)
    if before["head"] != HEAD or before["status_porcelain"]:
        raise RuntimeError("Exact clean failed-input source required")
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    program = native_source()
    if hashlib.sha256(program).hexdigest() != manifest["native_program_sha256"]:
        raise RuntimeError("Reviewed read-only producer input changed")
    failure = C / ".cache/integration/receipts/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125.json"
    if hashlib.sha256(failure.read_bytes()).hexdigest() != manifest["failed_result_sha256"]:
        raise RuntimeError("Original incident evidence changed")
    incident = json.loads(failure.read_bytes())
    if (
        incident.get("state") != "TERMINAL"
        or incident.get("exit") != FAILED_EXIT
        or incident.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or incident.get("before", {}).get("head") != HEAD
        or incident.get("after", {}).get("head") != HEAD
        or incident.get("command")
        != [
            "scripts/linux_gate.py",
            "router-pytest",
            "--leg",
            "B",
            "--target",
            "test2",
            "--root-control",
            "brain-b6-signin-ttl",
            "--label",
            "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125",
        ]
    ):
        raise RuntimeError("Actual fixed P7 failed receipt identity differs")
    creation_path = (
        C / ".cache/linux-gate/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125" / "run-0001/creation.json"
    )
    if hashlib.sha256(creation_path.read_bytes()).hexdigest() != manifest["creation_record_sha256"]:
        raise RuntimeError("Original incident creation identity evidence changed")
    creation = json.loads(creation_path.read_bytes())
    if creation != {
        "format": "linux-gate.role-staging.v1",
        "run": INCIDENT_RUN,
        "dev": INCIDENT_DEV,
        "ino": INCIDENT_INO,
    }:
        raise RuntimeError("Original incident fixed namespace identity differs")
    if OUTPUT.exists() or (C / ".cache/integration/run-logs" / (LABEL + ".zip")).exists():
        raise RuntimeError("Fresh owned observation label required; no retry")
    gate = load(SOURCE / "scripts/linux_gate.py", "p7_ttl_custody_original_gate")
    link = gate.RouterLink.default("test2")
    if link.target.name != "test2" or link.target.host != "root@172.31.0.4":
        raise RuntimeError("Fixed P7 target required")
    clock = gate.source_clock(SOURCE)
    encoded = base64.b64encode(zlib.compress(program, 9)).decode("ascii")
    wrapper = "import base64,zlib;exec(zlib.decompress(base64.b64decode(" + repr(encoded) + ")))"
    command = shlex.join(("exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c", wrapper))
    OUTPUT.mkdir(exist_ok=False)
    q.receipt.write_json(OUTPUT / "source-before.json", before)
    q.receipt.write_json(
        OUTPUT / "command.json",
        {
            "purpose": "MANUAL_ROOT_READ_ONLY_PUBLIC_METADATA_NOT_TEST_OR_QUALIFICATION",
            "command": command,
            "target": "test2",
            "program_sha256": hashlib.sha256(program).hexdigest(),
            "source_head": HEAD,
            "existing_permission": "ROOT-IN-TEST-CONTAINERS-20261123",
        },
    )
    code = 3
    primary: BaseException | None = None
    started: str | None = None
    ended: str | None = None
    held: bool | None = None
    secondary: list[BaseException] = []
    try:
        started = clock.now_utc().isoformat()
        gate.check_target(link, OUTPUT)
        code, raw = link.remote(command, cwd=OUTPUT, timeout_s=15, log=OUTPUT / "native-public.log")
        (OUTPUT / "native-public.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        if code == 0:
            value = json.loads(raw)
            if (
                type(value) is not dict
                or value.get("purpose") != "READ_ONLY_PUBLIC_CUSTODY_FACTS_NOT_DISPOSITION"
            ):
                raise RuntimeError("Read-only public metadata reply malformed")  # noqa: TRY301 -- Capture actual malformed reply before archival.
            q.receipt.write_json(OUTPUT / "public-facts.json", value)
    except BaseException as error:  # noqa: BLE001 -- Preserve the initiating error and independently archive evidence.
        primary = error
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:  # noqa: BLE001 -- Preserve the initiating error and independently archive evidence.
            secondary.append(error)
        try:
            after = q.receipt.ident(SOURCE)
            held = q.receipt.unchanged(before, after)
            q.receipt.write_json(OUTPUT / "source-after.json", after)
        except BaseException as error:  # noqa: BLE001 -- Preserve the initiating error and independently archive evidence.
            secondary.append(error)
        # This is an explicit Root metadata observation record, not run_receipted.
        try:
            q.receipt.write_json(
                OUTPUT / "observation-record.json",
                {
                    "purpose": "READ_ONLY_PUBLIC_METADATA_OBSERVATION_NOT_RUN_RECEIPTED",
                    "read_started_utc": started,
                    "read_ended_utc": ended,
                    "exit": code,
                    "source_held": held,
                    "program_sha256": hashlib.sha256(program).hexdigest(),
                    "error_type": type(primary).__name__ if primary is not None else None,
                    "native_test_or_qualification_or_cleanup": False,
                },
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve the initiating error and independently archive evidence.
            secondary.append(error)
        try:
            archive, digest = q.archive_logs(OUTPUT, SOURCE, LABEL)
            q.receipt.write_json(A / "ARCHIVE.json", {"archive": str(archive), "sha256": digest})
        except BaseException as error:  # noqa: BLE001 -- Preserve the initiating error and independently archive evidence.
            secondary.append(error)
        if held is not True:
            secondary.append(RuntimeError("Source identity unproven; preserve raw observation"))
    finish_error(primary, secondary)
    return code


def finish_error(primary: BaseException | None, secondary: list[BaseException]) -> None:
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            errors = ([prior] if prior is not None else []) + secondary
            raise primary from BaseExceptionGroup("readonly observation secondary evidence", errors)
        raise primary
    if secondary:
        raise BaseExceptionGroup("readonly observation evidence", secondary)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(
            json.dumps(
                {
                    "state": "HOLD_PLAN_ONLY",
                    "head": HEAD,
                    "target": "test2",
                    "remote_observation_executed": False,
                    "retire_or_cleanup": False,
                }
            )
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())

"""Fixed CACHE metadata observation, never a native test or disposition grant.

Default prints HOLD. Root explicitly invokes --execute only after reading the
actual program, SAME workflow review and the Linux mechanism controls. No
qualification or product guard is added by this workflow.
"""

from __future__ import annotations

# ruff: noqa: T201 -- Standalone CACHE observation CLI; stdout is explicit metadata.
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
SOURCE = C / ".cache/integration/frozen/DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125"
HEAD = "e9193b3aa05e3ac92cb2c5996b29f3cded987c67"
TREE = "c08ab20cdc1a8afe336ac069735cddf2f414b6b2"
TOOL_SOURCE = C / ".cache/integration/frozen/READ-P7-SAMECHECK-53273BD-TEST2-20261125"
TOOL_HEAD = "53273bd3d0af12ccabe84f97cc61ba5d7d422948"
TOOL_TREE = "c56eb8f64f5e40954e3f14e78a85e764bda7795f"
NAMESPACE_SOURCE = (
    C
    / ".cache/p7-claude-provider/continuation-20261124"
    / "p7-test2-ttl-disposition-samecheck-5327-20261125"
    / "original_namespace_source.txt"
)
LABEL = "READ-P7-E919-773-CUSTODY-TEST2-20261125"
FAILED_EXIT = 3
INCIDENT_RUN = "DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125--role-77371db3c3972199d4e9775df026f5a7"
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
    return future + NAMESPACE_SOURCE.read_bytes() + b"\n" + body.replace(future, b"", 1)


def require_witness(value: object) -> None:
    if type(value) is not dict:
        raise RuntimeError("Actual original SAME-check witness required")


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One fixed read/evidence lifetime preserving every independent failure.
    q = load(C / "_wf/claude-85437152/qualify.py", "p7_ttl_custody_original_qualify")
    before = q.receipt.ident(SOURCE)
    tool_before = q.receipt.ident(TOOL_SOURCE)
    if (
        tool_before["head"] != TOOL_HEAD
        or tool_before["tree"] != TOOL_TREE
        or tool_before["status_porcelain"]
    ):
        raise RuntimeError("Exact independently clean reviewed Tool_SOURCE5327 required")
    if (
        before["head"] != HEAD
        or before["tree"] != TREE
        or not before["detached"]
        or before["status_porcelain"]
    ):
        raise RuntimeError("Exact clean failed-input source required")
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    for name in ("capture_once.py", "native_readonly_probe.py"):
        if hashlib.sha256((A / name).read_bytes()).hexdigest() != manifest["files"][name]:
            raise RuntimeError("Reviewed current read packet bytes changed")
    if (
        hashlib.sha256(NAMESPACE_SOURCE.read_bytes()).hexdigest()
        != manifest["namespace_source_sha256"]
    ):
        raise RuntimeError("Original namespace metadata definition changed")
    if (
        hashlib.sha256((TOOL_SOURCE / "scripts/linux_gate.py").read_bytes()).hexdigest()
        != manifest["tool_gate_sha256"]
    ):
        raise RuntimeError("Reviewed SAME-check tool bytes changed")
    program = native_source()
    if hashlib.sha256(program).hexdigest() != manifest["native_program_sha256"]:
        raise RuntimeError("Reviewed read-only producer input changed")
    failure = C / ".cache/integration/receipts/DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125.json"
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
            "DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125",
        ]
    ):
        raise RuntimeError("Actual fixed P7 failed receipt identity differs")
    creation_path = (
        C / ".cache/linux-gate/DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125" / "run-0001/creation.json"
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
    source_guard_path = (
        C
        / ".cache/linux-gate"
        / "DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125"
        / "run-0001/source-guard.json"
    )
    if (
        hashlib.sha256(source_guard_path.read_bytes()).hexdigest()
        != manifest["incident_source_guard_sha256"]
    ):
        raise RuntimeError("Current incident source binding evidence changed")
    source_guard = json.loads(source_guard_path.read_bytes())
    if not (
        source_guard.get("held") is True
        and source_guard.get("head") == HEAD
        and source_guard.get("inputs", {}).get("head") == HEAD
        and source_guard["inputs"]["current_producer"]["tree"] == TREE
    ):
        raise RuntimeError("Current incident source binding differs")
    gate = load(TOOL_SOURCE / "scripts/linux_gate.py", "p7_current_custody_reviewed_samecheck_tool")
    link = gate.RouterLink.default("test2")
    if link.target.name != "test2" or link.target.host != "root@172.31.0.4":
        raise RuntimeError("Fixed P7 target required")
    clock = gate.source_clock(SOURCE)
    encoded = base64.b64encode(zlib.compress(program, 9)).decode("ascii")
    wrapper = "import base64,zlib;exec(zlib.decompress(base64.b64decode(" + repr(encoded) + ")))"
    command = shlex.join(("exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c", wrapper))
    OUTPUT.mkdir(exist_ok=False)
    q.receipt.write_json(OUTPUT / "source-before.json", before)
    q.receipt.write_json(OUTPUT / "tool-source-before.json", tool_before)
    q.receipt.write_json(
        OUTPUT / "command.json",
        {
            "purpose": "MANUAL_ROOT_READ_ONLY_PUBLIC_METADATA_NOT_TEST_OR_QUALIFICATION",
            "command": command,
            "target": "test2",
            "program_sha256": hashlib.sha256(program).hexdigest(),
            "source_head": HEAD,
            "tool_head": TOOL_HEAD,
            "run": INCIDENT_RUN,
            "one_SAME_check_then_one_fixed_public_read": True,
            "check_timeout": "ORIGINAL_QUICK120_UNCHANGED",
            "native_read_timer_ns": 2_000_000_000,
            "remote_read_timeout_s": 15,
            "existing_permission": "ROOT-IN-TEST-CONTAINERS-20261123",
        },
    )
    code = 3
    primary: BaseException | None = None
    started: str | None = None
    ended: str | None = None
    held: bool | None = None
    tool_held: bool | None = None
    witness_received = False
    secondary: list[BaseException] = []
    try:
        started = clock.now_utc().isoformat()
        witness = gate.check_target(link, OUTPUT, process_witness=True)
        require_witness(witness)
        witness_received = True
        q.receipt.write_json(OUTPUT / "same-check-witness.json", witness)
        code, raw = link.remote(command, cwd=OUTPUT, timeout_s=15, log=OUTPUT / "native-public.log")
        (OUTPUT / "native-public.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        if code == 0:
            value = json.loads(raw)
            if (
                type(value) is not dict
                or value.get("purpose") != "READ_ONLY_PUBLIC_CUSTODY_FACTS_NOT_DISPOSITION"
                or value.get("source_head") != HEAD
                or value.get("run") != INCIDENT_RUN
                or value.get("dev") != INCIDENT_DEV
                or value.get("ino") != INCIDENT_INO
                or value.get("target") != "test2"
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
        try:
            tool_after = q.receipt.ident(TOOL_SOURCE)
            tool_held = q.receipt.unchanged(tool_before, tool_after)
            q.receipt.write_json(OUTPUT / "tool-source-after.json", tool_after)
        except BaseException as error:  # noqa: BLE001 -- Preserve independent tool custody failure.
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
                    "tool_source_held": tool_held,
                    "same_check_witness_received": witness_received,
                    "process_or_DATA_ownership_inference": False,
                    "current_case_only": INCIDENT_RUN,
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
        if held is not True or tool_held is not True:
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

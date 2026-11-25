"""Fixed held-P7 staging disposition, prepared locally for Root's effect review.

Default is HOLD. Root alone invokes --execute after SAME complete effect review.
No prefix deletion, DATA restoration, retry, native test or phase acceptance.
"""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Fixed CACHE effect CLI; only explicit public metadata is printed.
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
FAILED_EXIT = 3
LABEL = "DISPOSE-P7-TEST2-TTL-JSONSTAT-R1-20261125"
RUN = "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e"
OUTPUT = A / "effect-observation"
INPUTS = (
    "native_disposition.py",
    "namespace_mechanics.py",
    "native_readonly_probe.py",
    "original_namespace_source.txt",
    "actual-p7-public-facts.json",
)


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def native_source() -> bytes:
    """Separate fixed modules retain their globals; neither probe main is invoked."""
    parts = ["import json,sys,types\n"]
    for variable, name, files in (
        ("probe", "p7_fixed_probe", ("original_namespace_source.txt", "native_readonly_probe.py")),
        ("namespace", "p7_fixed_namespace", ("namespace_mechanics.py",)),
        ("effect", "p7_fixed_disposition", ("native_disposition.py",)),
    ):
        parts.append(f"{variable}=types.ModuleType({name!r})\n")
        for filename in files:
            raw = (A / filename).read_bytes()
            parts.append(f"exec(compile({raw!r},{filename!r},'exec'),{variable}.__dict__)\n")
    facts = (A / "actual-p7-public-facts.json").read_text(encoding="utf-8")
    parts.append(f"expected=json.loads({facts!r})\n")
    parts.append("raise SystemExit(effect.run(probe,namespace,expected))\n")
    return "".join(parts).encode("utf-8")


def finish_error(primary: BaseException | None, secondary: list[BaseException]) -> None:
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            errors = ([prior] if prior is not None else []) + secondary
            raise primary from BaseExceptionGroup("fixed disposition secondary evidence", errors)
        raise primary
    if secondary:
        raise BaseExceptionGroup("fixed disposition evidence", secondary)


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One fixed effect/evidence lifetime; every failure is preserved.
    q = load(C / "_wf/claude-85437152/qualify.py", "p7_disposition_original_qualify")
    before = q.receipt.ident(SOURCE)
    if before["head"] != HEAD or before["status_porcelain"] or not before["detached"]:
        raise RuntimeError("Exact clean detached failed-input source required")
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    for filename in (*INPUTS, "dispose_once.py"):
        if hashlib.sha256((A / filename).read_bytes()).hexdigest() != manifest["files"][filename]:
            raise RuntimeError("Reviewed fixed disposition input changed")
    program = native_source()
    if hashlib.sha256(program).hexdigest() != manifest["native_program_sha256"]:
        raise RuntimeError("Reviewed fixed program changed")
    incident_path = C / ".cache/integration/receipts/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125.json"
    if hashlib.sha256(incident_path.read_bytes()).hexdigest() != manifest["failed_result_sha256"]:
        raise RuntimeError("Original failed incident evidence changed")
    incident = json.loads(incident_path.read_bytes())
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
        C / ".cache/linux-gate/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125/run-0001/creation.json"
    )
    if hashlib.sha256(creation_path.read_bytes()).hexdigest() != manifest["creation_record_sha256"]:
        raise RuntimeError("Original staging creation evidence changed")
    if json.loads(creation_path.read_bytes()) != {
        "format": "linux-gate.role-staging.v1",
        "run": RUN,
        "dev": 27,
        "ino": 36966953,
    }:
        raise RuntimeError("Original fixed namespace identity differs")
    if OUTPUT.exists() or (C / ".cache/integration/run-logs" / (LABEL + ".zip")).exists():
        raise RuntimeError("Fresh owned effect label required; no automatic retry")
    gate = load(SOURCE / "scripts/linux_gate.py", "p7_disposition_original_gate")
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
            "purpose": "ROOT_FIXED_HELD_STAGING_DISPOSITION_NOT_TEST_OR_QUALIFICATION",
            "command": command,
            "target": "test2",
            "head": HEAD,
            "program_sha256": hashlib.sha256(program).hexdigest(),
            "permission": "EXISTING_HUMAN_ROOT_CLEANUP_AUTHORITY_REQUIRES_SAME_EFFECT_REVIEW",
            "transport_pid_association": "NONE_UNKNOWN_ROOT_ROWS_REFUSE",
        },
    )
    code = 3
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    started: str | None = None
    ended: str | None = None
    held: bool | None = None
    try:
        started = clock.now_utc().isoformat()
        gate.check_target(link, OUTPUT)
        code, raw = link.remote(command, cwd=OUTPUT, timeout_s=35, log=OUTPUT / "native-effect.log")
        (OUTPUT / "native-effect.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        # The raw reply is evidence, never translated into a case census or case GREEN.
    except BaseException as error:  # noqa: BLE001 -- Preserve initiating effect/transport failure before archival.
        primary = error
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:  # noqa: BLE001 -- Preserve independent clock failure.
            secondary.append(error)
        try:
            after = q.receipt.ident(SOURCE)
            held = q.receipt.unchanged(before, after)
            q.receipt.write_json(OUTPUT / "source-after.json", after)
        except BaseException as error:  # noqa: BLE001 -- Preserve independent source-evidence failure.
            secondary.append(error)
        try:
            q.receipt.write_json(
                OUTPUT / "effect-record.json",
                {
                    "purpose": "ROOT_DISPOSITION_OBSERVATION_NOT_RUN_RECEIPTED_OR_CASE_GREEN",
                    "started_utc": started,
                    "ended_utc": ended,
                    "exit": code,
                    "source_held": held,
                    "program_sha256": hashlib.sha256(program).hexdigest(),
                    "error_type": type(primary).__name__ if primary is not None else None,
                    "native_test_or_qualification": False,
                },
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve independent raw-record failure.
            secondary.append(error)
        try:
            archive, digest = q.archive_logs(OUTPUT, SOURCE, LABEL)
            q.receipt.write_json(
                A / "EFFECT_ARCHIVE.json", {"archive": str(archive), "sha256": digest}
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve independent byte-verified archive failure.
            secondary.append(error)
        if held is not True:
            secondary.append(RuntimeError("Source identity unproven; preserve raw effect evidence"))
    finish_error(primary, secondary)
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(
            json.dumps(
                {
                    "state": "HOLD_PREPARED_ONLY",
                    "head": HEAD,
                    "target": "test2",
                    "effect_executed": False,
                    "review": "SAME_COMPLETE_EFFECT_REVIEW_REQUIRED",
                }
            )
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())

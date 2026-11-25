"""Fixed ONE-read bridge preparation. Default HOLD; reviewed Tool_SOURCE5327 is bound.

Only Root may authorize --execute after the SAME bound-workflow review.
One original check_target call plus one public read. No retry/effect/ownership grant.
"""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Fixed CACHE public metadata CLI, never a product entry point.
import argparse
import base64
import hashlib
import importlib.util
import json
import shlex
import sys
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
INCIDENT_SOURCE = C / ".cache/integration/frozen/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125"
INCIDENT_HEAD = "73768959738008a3ae79e310128c6d67f3198fbf"
INCIDENT_TREE = "35c02e22bfcd2f07eb2c4fb8911bba5c65edc313"
TOOL_SOURCE: Path | None = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/READ-P7-SAMECHECK-53273BD-TEST2-20261125"
)
TOOL_HEAD: str | None = "53273bd3d0af12ccabe84f97cc61ba5d7d422948"
TOOL_TREE: str | None = "c56eb8f64f5e40954e3f14e78a85e764bda7795f"
LABEL = "READ-P7-SAMECHECK-SUCCESSOR-737-20261125"
RUN = "DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e"
OUTPUT = A / "observation"
FAILED_EXIT = 3


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def native_source(witness: dict[str, Any]) -> bytes:
    # No witness CLI/file input: only the actual official check_target API return.
    document = json.dumps(witness, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (
        (A / "NATIVE_PREFIX.py.txt").read_bytes()
        + f"\nwitness=json.loads({document!r})\n".encode("ascii")
        + b"raise SystemExit(binding.run(probe,witness))\n"
    )


def finish_error(primary: BaseException | None, secondary: list[BaseException]) -> None:
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            errors = ([prior] if prior is not None else []) + secondary
            raise primary from BaseExceptionGroup("readonly bridge secondary evidence", errors)
        raise primary
    if secondary:
        raise BaseExceptionGroup("readonly bridge evidence", secondary)


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One dual-source/one-check/one-read lifetime; independently preserve all evidence failures.
    tool_source, tool_head, tool_tree = TOOL_SOURCE, TOOL_HEAD, TOOL_TREE
    if tool_source is None or tool_head is None or tool_tree is None:
        raise RuntimeError("SAME-reviewed delivered Tool_SOURCE successor remains UNBOUND")
    q = load(C / "_wf/claude-85437152/qualify.py", "p7_same_check_original_qualify")
    before = {"tool": q.receipt.ident(tool_source), "incident": q.receipt.ident(INCIDENT_SOURCE)}
    for name, head, tree in (
        ("tool", tool_head, tool_tree),
        ("incident", INCIDENT_HEAD, INCIDENT_TREE),
    ):
        if (
            before[name]["head"] != head
            or before[name]["tree"] != tree
            or before[name]["status_porcelain"]
        ):
            raise RuntimeError("Exact independently clean source identities required")
    if not before["incident"]["detached"]:
        raise RuntimeError("Original held incident source must remain detached")
    manifest = json.loads((A / "MANIFEST.json").read_bytes())
    for name in (
        "read_once.py",
        "native_binding.py",
        "native_readonly_probe.py",
        "original_namespace_source.txt",
        "NATIVE_PREFIX.py.txt",
    ):
        if hashlib.sha256((A / name).read_bytes()).hexdigest() != manifest["files"][name]:
            raise RuntimeError("Reviewed bridge preparation bytes changed")
    incident_path = C / ".cache/integration/receipts/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125.json"
    if hashlib.sha256(incident_path.read_bytes()).hexdigest() != manifest["failed_result_sha256"]:
        raise RuntimeError("Original incident receipt changed")
    incident = json.loads(incident_path.read_bytes())
    if (
        incident.get("state") != "TERMINAL"
        or incident.get("exit") != FAILED_EXIT
        or incident.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or incident.get("before", {}).get("head") != INCIDENT_HEAD
        or incident.get("after", {}).get("head") != INCIDENT_HEAD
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
        raise RuntimeError("Fixed original incident receipt differs")
    creation_path = (
        C / ".cache/linux-gate/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125/run-0001/creation.json"
    )
    if hashlib.sha256(creation_path.read_bytes()).hexdigest() != manifest[
        "creation_record_sha256"
    ] or json.loads(creation_path.read_bytes()) != {
        "format": "linux-gate.role-staging.v1",
        "run": RUN,
        "dev": 27,
        "ino": 36966953,
    }:
        raise RuntimeError("Original staging identity changed")
    if OUTPUT.exists() or (C / ".cache/integration/run-logs" / (LABEL + ".zip")).exists():
        raise RuntimeError("Fresh owned observation name required; no retry")
    tool = load(tool_source / "scripts/linux_gate.py", "p7_same_check_bound_tool")
    original = load(INCIDENT_SOURCE / "scripts/linux_gate.py", "p7_same_check_original_incident")
    link = tool.RouterLink.default("test2")
    if link.target.name != "test2" or link.target.host != "root@172.31.0.4":
        raise RuntimeError("Closed P7 test2 target required")
    clocks = {
        "tool": tool.source_clock(tool_source),
        "incident": original.source_clock(INCIDENT_SOURCE),
    }
    OUTPUT.mkdir(exist_ok=False)
    q.receipt.write_json(OUTPUT / "sources-before.json", before)
    times: dict[str, dict[str, str]] = {"tool": {}, "incident": {}}
    held: dict[str, bool | None] = {"tool": None, "incident": None}
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    code = FAILED_EXIT
    try:
        for name, clock in clocks.items():
            times[name]["before_same_check_utc"] = clock.now_utc().isoformat()
        witness = tool.check_target(link, OUTPUT, process_witness=True)
        if type(witness) is not dict:
            raise RuntimeError("Complete actual SAME-check API witness required")  # noqa: TRY301 -- Preserve failed check evidence independently.
        q.receipt.write_json(OUTPUT / "same-check-witness.json", witness)
        for name, clock in clocks.items():
            times[name]["before_public_read_utc"] = clock.now_utc().isoformat()
        program = native_source(witness)
        (OUTPUT / "native-program.py.txt").write_bytes(program)
        encoded = base64.b64encode(zlib.compress(program, 9)).decode("ascii")
        wrapper = (
            "import base64,zlib;exec(zlib.decompress(base64.b64decode(" + repr(encoded) + ")))"
        )
        command = shlex.join(("exec", tool.ROUTER_PYTHON, "-I", "-S", "-B", "-c", wrapper))
        q.receipt.write_json(
            OUTPUT / "command.json",
            {
                "target": "test2",
                "command": command,
                "program_sha256": hashlib.sha256(program).hexdigest(),
                "source_identities": before,
                "check_timeout": "ORIGINAL_QUICK120_UNCHANGED",
                "read_timeout_s": 15,
                "outer_native_read_budget_ns": 2_000_000_000,
                "native_budget_reset": False,
                "ownership_or_effect_or_qualification_grant": False,
            },
        )
        code, raw = link.remote(command, cwd=OUTPUT, timeout_s=15, log=OUTPUT / "native-public.log")
        (OUTPUT / "native-public.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        if code == 0:
            value = json.loads(raw)
            if (
                type(value) is not dict
                or value.get("purpose")
                != "READ_ONLY_SAME_CHECK_PHYSICAL_EVIDENCE_NOT_OWNERSHIP_OR_DISPOSITION"
            ):
                raise RuntimeError("Fixed public bridge reply malformed")  # noqa: TRY301 -- Preserve malformed reply before archival.
            q.receipt.write_json(OUTPUT / "public-evidence.json", value)
    except BaseException as error:  # noqa: BLE001 -- Preserve original API/read failure and independent evidence attempts.
        primary = error
    finally:
        for name, clock in clocks.items():
            try:
                times[name]["finished_utc"] = clock.now_utc().isoformat()
            except BaseException as error:  # noqa: BLE001 -- Independent central Clock evidence.
                secondary.append(error)
        for name, source in (("tool", tool_source), ("incident", INCIDENT_SOURCE)):
            try:
                after = q.receipt.ident(source)
                held[name] = q.receipt.unchanged(before[name], after)
                q.receipt.write_json(OUTPUT / (name + "-source-after.json"), after)
            except BaseException as error:  # noqa: BLE001 -- One source observation cannot suppress the other's recheck.
                secondary.append(error)
        try:
            q.receipt.write_json(
                OUTPUT / "observation-record.json",
                {
                    "purpose": (
                        "READ_ONLY_DUAL_SOURCE_SAME_CHECK_EVIDENCE_NOT_QUALIFYING_OR_DISPOSITION"
                    ),
                    "clock_reads": times,
                    "sources_held": held,
                    "exit": code,
                    "error_type": type(primary).__name__ if primary is not None else None,
                    "check_calls": "AT_MOST_ONE_ORIGINAL_API_CALL",
                    "public_read_calls": "AT_MOST_ONE",
                    "retry_or_kill_or_cleanup_or_case_green": False,
                },
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve independent record failure.
            secondary.append(error)
        try:
            archive, digest = q.archive_logs(OUTPUT, INCIDENT_SOURCE, LABEL)
            q.receipt.write_json(
                A / "OBSERVATION_ARCHIVE.json", {"archive": str(archive), "sha256": digest}
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve independent byte-verified archive failure.
            secondary.append(error)
        if not all(value is True for value in held.values()):
            secondary.append(RuntimeError("Dual source identity unproven; preserve observation"))
    finish_error(primary, secondary)
    return int(code)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(
            json.dumps(
                {
                    "state": "HOLD_BOUND_PREPARED_ONLY",
                    "target": "test2",
                    "tool_source_bound": True,
                    "network_or_observation_executed": False,
                    "requires": "SAME_WORKFLOW_REVIEW_AND_ROOT_EXECUTE_DECISION",
                }
            )
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())

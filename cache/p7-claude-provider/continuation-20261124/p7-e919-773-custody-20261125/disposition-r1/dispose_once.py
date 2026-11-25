"""Fixed held-P7 staging effect preparation; reviewed Tool_SOURCE5327 is bound.

Only Root may authorize --execute after the SAME complete effect-workflow review.
One fresh official SAME check then one guarded staging effect; no automatic retry.
"""

from __future__ import annotations

# ruff: noqa: T201 -- Fixed CACHE public metadata CLI, never a product entry point.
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
INCIDENT_SOURCE = C / ".cache/integration/frozen/DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125"
INCIDENT_HEAD = "e9193b3aa05e3ac92cb2c5996b29f3cded987c67"
INCIDENT_TREE = "c08ab20cdc1a8afe336ac069735cddf2f414b6b2"
TOOL_SOURCE: Path | None = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/READ-P7-SAMECHECK-53273BD-TEST2-20261125"
)
TOOL_HEAD: str | None = "53273bd3d0af12ccabe84f97cc61ba5d7d422948"
TOOL_TREE: str | None = "c56eb8f64f5e40954e3f14e78a85e764bda7795f"
LABEL = "DISPOSE-P7-E919-773-5327-TEST2-20261125"
RUN = "DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125--role-77371db3c3972199d4e9775df026f5a7"
OUTPUT = A / "effect-observation"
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
        + b"raise SystemExit(effect.run(probe,namespace,expected,witness))\n"
    )


def finish_error(primary: BaseException | None, secondary: list[BaseException]) -> None:
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            errors = ([prior] if prior is not None else []) + secondary
            raise primary from BaseExceptionGroup("same-check effect secondary evidence", errors)
        raise primary
    if secondary:
        raise BaseExceptionGroup("same-check effect evidence", secondary)


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One dual-source/one-check/one-read lifetime; independently preserve all evidence failures.
    tool_source, tool_head, tool_tree = TOOL_SOURCE, TOOL_HEAD, TOOL_TREE
    if tool_source is None or tool_head is None or tool_tree is None:
        raise RuntimeError("SAME-reviewed delivered Tool_SOURCE successor remains UNBOUND")
    q = load(C / "_wf/claude-85437152/qualify.py", "p7_same_check_effect_original_qualify")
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
        "dispose_once.py",
        "native_disposition.py",
        "actual-current773-public-facts.json",
        "NATIVE_PREFIX.py.txt",
    ):
        if hashlib.sha256((A / name).read_bytes()).hexdigest() != manifest["files"][name]:
            raise RuntimeError("Reviewed bridge preparation bytes changed")
    for dependency in manifest["immutable_dependencies"]:
        if (
            hashlib.sha256(Path(dependency["path"]).read_bytes()).hexdigest()
            != dependency["sha256"]
        ):
            raise RuntimeError("Reviewed immutable read/namespace mechanics changed")
    if (
        hashlib.sha256((A / "NATIVE_PREFIX.py.txt").read_bytes()).hexdigest()
        != manifest["native_template_sha256"]
    ):
        raise RuntimeError("Reviewed fixed effect template changed")
    incident_path = C / ".cache/integration/receipts/DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125.json"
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
            "DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125",
        ]
    ):
        raise RuntimeError("Fixed original incident receipt differs")
    creation_path = (
        C / ".cache/linux-gate/DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125/run-0001/creation.json"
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
    tool = load(tool_source / "scripts/linux_gate.py", "p7_same_check_effect_bound_tool")
    original = load(
        INCIDENT_SOURCE / "scripts/linux_gate.py", "p7_same_check_effect_original_incident"
    )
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
    program_hash: str | None = None
    phase = "CHECK_TARGET_API"
    try:
        for name, clock in clocks.items():
            times[name]["before_same_check_utc"] = clock.now_utc().isoformat()
        witness = tool.check_target(link, OUTPUT, process_witness=True)
        if type(witness) is not dict:
            raise RuntimeError("Complete actual SAME-check API witness required")  # noqa: TRY301 -- Preserve failed check evidence independently.
        q.receipt.write_json(OUTPUT / "same-check-witness.json", witness)
        for name, clock in clocks.items():
            times[name]["before_effect_utc"] = clock.now_utc().isoformat()
        phase = "CONSTRUCT_PROGRAM"
        program = native_source(witness)
        program_hash = hashlib.sha256(program).hexdigest()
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
                "program_sha256": program_hash,
                "source_identities": before,
                "check_timeout": "ORIGINAL_QUICK120_UNCHANGED",
                "effect_timeout_s": 35,
                "native_resource_budget_ns": 30_000_000_000,
                "native_final_namespace_budget_ns": 2_000_000_000,
                "association_new_timer_or_budget_extension": False,
                "ownership_or_effect_or_qualification_grant": False,
            },
        )
        phase = "REMOTE_EFFECT"
        code, raw = link.remote(command, cwd=OUTPUT, timeout_s=35, log=OUTPUT / "native-effect.log")
        (OUTPUT / "native-effect.stdout.txt").write_text(raw, encoding="utf-8", newline="\n")
        # Raw effect reply is evidence only, never a case census or case GREEN.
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
                OUTPUT / "effect-record.json",
                {
                    "purpose": (
                        "OWN_CURRENT_SAME_CHECK_FIXED_DISPOSITION_NOT_RUN_RECEIPTED_OR_CASE_GREEN"
                    ),
                    "clock_reads": times,
                    "sources_held": held,
                    "exit": code,
                    "error_type": type(primary).__name__ if primary is not None else None,
                    "program_sha256": program_hash,
                    "failed_or_last_phase": phase,
                    "check_calls": "AT_MOST_ONE_ORIGINAL_API_CALL",
                    "effect_calls": "AT_MOST_ONE",
                    "automatic_retry_or_kill_or_case_green": False,
                },
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve independent record failure.
            secondary.append(error)
        try:
            archive, digest = q.archive_logs(OUTPUT, INCIDENT_SOURCE, LABEL)
            q.receipt.write_json(
                A / "EFFECT_ARCHIVE.json", {"archive": str(archive), "sha256": digest}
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
                    "requires": "SAME_COMPLETE_EFFECT_REVIEW_AND_ROOT_ONE_EFFECT_DECISION",
                }
            )
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
